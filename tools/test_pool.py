"""No real users, credentials, network or scheduling."""
import json
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
plugin = root if (root/'skills').exists() else root/'plugins/agent-team'
for name in ('collaborate','new-agent'):
    sys.path.insert(0,str(plugin/'skills'/name/'scripts'))
import box, kit, pool, route, wake


class PoolTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name).resolve()
        self.home = self.ws/pool.HOME
        self.home.mkdir()
        self.policy = self.home/'policy.json'
        self.people = {}
        for dept, names in [('desk', ['lead']), ('lab', ['general','calc','check'])]:
            base = self.ws/'departments'/dept
            base.mkdir(parents=True)
            kit.put(base/'部门名册.json', {'岗位':names if dept=='lab' else {'editor':'lead'}})
            for name in names:
                (base/name).mkdir()
                for f in ('工作规范.md','pass.md'):
                    (base/name/f).write_text('fixture')
                self.people[name] = dict(id=name, proof=kit.existing_proof(base,name,'pass.md'),
                    enabled=True, verified=True, available=True, request=name=='lead',
                    scopes=['sample-v1'], skills={'lead':[], 'general':['math','search','audit'],
                    'calc':['math'], 'check':['audit']}[name], address='test-'+name,
                    until=int(time.time())+3600, **{'from':['lead']})
        self.save()
        self.req = dict(issue='task', owner='lead', scope='sample-v1', goal='compare',
                        needs=['math','search'], review='audit', ttl=600)
    def save(self):
        self.policy.write_text(json.dumps(dict(members=list(self.people.values()))))
    def call(self, op='plan', **kw):
        return pool.run(op, dict(self.req,**kw),self.ws)
    def test_roster_is_not_a_grant(self):
        self.policy.unlink()
        self.assertEqual(len(self.call('list')),4)
        self.assertEqual(self.call()['state'],'blocked')
        self.assertFalse(list(self.home.iterdir()))
    def test_minimum_helpers_and_separation(self):
        self.assertEqual(self.call()['jobs'],{'general':['math','search'],'check':['audit']})
        self.assertEqual(self.call(review=None)['jobs'],{'general':['math','search']})
        self.assertEqual(self.call(needs=[],review=None)['state'],'solo')
        self.assertFalse((self.home/'leases.db').exists())
        self.people['general']['skills']=['search']
        self.save()
        self.assertEqual(self.call()['jobs'],{'calc':['math'],'general':['search'],'check':['audit']})
    def test_no_implicit_expansion(self):
        self.assertEqual(self.call('reserve',needs=['unknown'])['missing'],['unknown'])
        self.people['check']['enabled']=False
        self.save()
        self.assertEqual(self.call()['state'],'blocked')
        self.assertEqual(len(self.call('list')),4)
    def test_wait_alternative_and_hold(self):
        self.people['general']['available']=False
        self.save()
        self.assertEqual(self.call()['state'],'wait')
        self.assertEqual(self.call(needs=['math'])['jobs'],{'calc':['math'],'check':['audit']})
    def test_actor_scope_and_address(self):
        self.assertEqual(self.call(scope='secret')['state'],'blocked')
        self.assertEqual(self.call(owner='calc')['state'],'blocked')
        self.people['check']['address']='test-lead'
        self.save()
        with self.assertRaises(ValueError):self.call()
    def test_no_repeat_and_release(self):
        self.call('reserve')
        self.assertTrue(self.call('reserve')['duplicate'])
        with self.assertRaises(ValueError):self.call('reserve',goal='different')
        self.assertEqual(self.call(issue='later')['state'],'wait')
        pool.run('release',{'issue':'task'},self.ws)
        self.assertEqual(self.call('reserve')['state'],'released')
        self.assertEqual(self.call(issue='later')['state'],'ready')
    def test_concurrency(self):
        with ThreadPoolExecutor(2) as workers:
            self.assertEqual(sorted(workers.map(lambda k:self.call('reserve',issue=k)['state'],
                                                 ['one','two'])),['reserved','wait'])
    def test_lease_expiry(self):
        self.call('reserve')
        with patch('pool.time.time',return_value=time.time()+601):
            self.assertEqual(self.call('reserve')['state'],'blocked')
            self.assertEqual(self.call(issue='later')['state'],'ready')
    def test_evidence_change(self):
        self.call('reserve')
        (self.ws/'departments/lab/general/工作规范.md').write_text('new')
        with self.assertRaises(ValueError):self.call('open')
    def test_revocation_closes_bound_mailboxes(self):
        self.call('reserve')
        path=self.call('open')['links'][0]['inbox']
        self.people['general']['verified']=False
        self.save()
        with self.assertRaises(ValueError):box.execute(path,'owner','directory')
    def test_events_and_exactly_one_result(self):
        self.call('reserve')
        links=self.call('open')['links']
        self.assertEqual(links,self.call('open')['links'])
        self.assertEqual(links[-1]['peer'],'check')
        final=dict(issue='task',decision='Recommend a pilot with one product. The sample size is too small to generalize.')
        with self.assertRaises((ValueError,KeyError)):pool.run('finish',final,self.ws)
        for link in links:
            path, key=Path(link['inbox']),link['issue']
            ping=key+'-ping'
            req=dict(to='peer',cap=link['cap'],goal='compare',input='sample-v1\nfixture',
                     expect='evidence',ttl=180)
            draft=dict(decision=final['decision'],reason='sample')
            ans=dict(evidence='3/10',limits='fixture')
            box.execute(path,'owner','ask',ping,dict(req,input='ping'))
            box.execute(path,'peer','claim',ping)
            box.execute(path,'peer','reply',ping,dict(ans,gen=1))
            box.execute(path,'owner','finish',ping,draft)
            events=[]
            emit=lambda a,e:events.append((a,e)) is None
            with self.assertRaises(ValueError):wake.begin(path,dict(req,input='wrong'),emit)
            wake.begin(path,req,emit)
            for result in (ans,draft,{'pass':True,'reason':'agreed'}):
                actor,event=events.pop()
                wake.take(path,actor,event)
                wake.submit(path,actor,event,result,emit)
        with self.assertRaises(ValueError):pool.run('finish',dict(final,decision=final['decision']+'!'),self.ws)
        self.assertEqual(pool.run('finish',final,self.ws)['state'],'done')
        self.assertTrue(pool.run('finish',final,self.ws)['duplicate'])
        self.assertEqual(self.call(issue='later')['state'],'ready')
        with self.assertRaises(ValueError):box.execute(path,'owner','directory')
    def test_route(self):
        self.assertEqual(route.advise('delegate')['action'],'inspect')
        self.assertEqual(route.advise('delegate',paused=True)['action'],'paused')
        self.assertEqual(route.advise('new')['skill'],'sharpen')
        self.assertEqual(route.advise('resume',passed=['sharpen'],confirmed=True)['skill'],'equip')
