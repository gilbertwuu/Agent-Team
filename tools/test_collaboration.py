"""Offline tests on synthetic data. Never load a business workspace."""
import json, tempfile, sys, unittest, subprocess, sqlite3, concurrent.futures
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parents[1]
if not (P/'skills').is_dir(): P=P/'plugins/agent-team'
MODULE=P/'skills/collaborate/scripts'
sys.path.insert(0,str(MODULE))
import box

class Collaboration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cfg=dict(mode='local-read-only',enabled=True,roles={
            k:dict(qualified=True,capabilities=[k],address='local:'+k) for k in 'abc'},
            verified_links=[['a','b','b']])
        self.save()
        box.init(self.root)
        self.body=dict(to='b',cap='b',goal='choose',input='batch 12',expect='source',ttl=60)
        self.result=dict(gen=1,evidence='demo 42',limits='one sample')
        self.final=dict(decision='test',reason='one example')
    def save(self):
        (self.root/'.agent-team-session').write_text(json.dumps(self.cfg))
    def call(self,a,op,arg=None,key='case-01'):
        return box.execute(self.root,a,op,key,arg)
    def deny(self,*args):
        with self.assertRaises(ValueError):
            self.call(*args)
    def ask(self):
        return self.call('a','ask',self.body)
    def take(self):
        self.ask()
        return self.call('b','claim')
    def test_default_closed(self):
        del self.cfg['enabled']
        self.save()
        self.deny('a','ask',self.body)
        (self.root/'.agent-team-session').unlink()
        self.deny('a','directory')
    def test_discovery(self):
        self.assertEqual([r['role'] for r in self.call('a','directory')],['b'])
        self.assertEqual(self.call('b','directory'),[])
    def test_wrong_scope(self):
        self.deny('a','ask',dict(self.body,cap='publish'))
        self.deny('a','ask',dict(self.body,to='a'))
        self.deny('b','ask',dict(self.body,to='a',cap='a'))
        self.deny('a','ask',dict(self.body,expect=''))
    def test_disqualified(self):
        self.cfg['roles']['b']['qualified']=False
        self.save()
        self.deny('a','ask',self.body)
    def test_wrong_actor(self):
        self.take()
        self.deny('c','get')
        self.deny('a','reply',self.result)
        self.deny('c','claim')
        self.call('b','reply',self.result)
        self.deny('b','finish',self.final)
    def test_revoke(self):
        self.take()
        self.cfg['verified_links'].clear()
        self.save()
        self.deny('b','reply',self.result)
        self.deny('a','get')
    def test_off_after_reply(self):
        self.take()
        self.call('b','reply',self.result)
        self.cfg['enabled']=False
        self.save()
        self.deny('a','finish',self.final)
    def test_deadline(self):
        self.take()
        with patch.object(box.time,'time',return_value=10**11):
            self.deny('b','reply',self.result)
            self.assertTrue(self.call('a','get')['expired'])
    def test_no_evidence(self):
        self.take()
        self.deny('b','reply',dict(self.result,evidence=' '))
        self.call('b','block',dict(gen=1,reason='no data'))
        self.deny('a','finish',self.final)
        self.assertEqual(self.call('a','get')['state'],'blocked')
    def test_duplicate(self):
        self.assertFalse(self.ask()['duplicate'])
        self.assertTrue(self.ask()['duplicate'])
        self.assertEqual(self.call('a','ask',self.body,'other-id')['id'],'case-01')
        self.deny('a','ask',dict(self.body,input='changed'))
        self.assertEqual(self.call('b','get')['request']['input'],'batch 12')
    def test_same_task_new_deadline(self):
        self.ask()
        self.assertEqual(self.call('a','ask',dict(self.body,ttl=61),'retry-02')['id'],'case-01')
    def test_deadline_not_extended(self):
        self.ask()
        due=self.call('a','get')['due']
        self.assertTrue(self.call('a','ask',dict(self.body,ttl=120))['duplicate'])
        self.assertEqual(self.call('a','get')['due'],due)
    def test_next_period_still_accepted(self):
        self.ask()
        self.assertFalse(self.call('a','ask',dict(self.body,input='batch 13'),'case-02')['duplicate'])
    def test_concurrent_redelivery(self):
        def submit(n):
            return self.call('a','ask',dict(self.body,ttl=60+n),f'retry-{n}')
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            replies=list(pool.map(submit,range(8)))
        self.assertEqual(len(set(r['id'] for r in replies)),1)
        self.assertEqual(sum(r['duplicate'] for r in replies),7)
    def test_concurrent_claim(self):
        self.ask()
        def attempt(n):
            try: return self.call('b','claim')['gen']
            except ValueError: return 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sorted(pool.map(attempt,range(8))),[0]*7+[1])
    def test_restart_read_only(self):
        self.ask()
        command=[sys.executable,'-B',str(MODULE/'box.py'),str(self.root),'b','claim','case-01']
        self.assertEqual(json.loads(subprocess.check_output(command))['gen'],1)
        self.deny('a','recover',{'confirmed_exit':False})
        self.call('a','recover',{'confirmed_exit':True})
        self.assertEqual(self.call('b','claim')['gen'],2)
        self.deny('b','reply',self.result)
        self.deny('a','recover',{'confirmed_exit':True})
        self.call('b','reply',dict(self.result,gen=2))
        self.assertEqual(self.call('a','finish',self.final)['state'],'done')
    def test_no_repeated_final(self):
        self.take()
        self.deny('a','finish',self.final)
        self.call('b','reply',self.result)
        self.deny('b','reply',self.result)
        self.call('a','finish',self.final)
        self.deny('a','finish',self.final)
        self.assertTrue(self.ask()['duplicate'])
        self.assertEqual(self.call('a','get')['final'],self.final)
    def test_separate_projects(self):
        self.ask()
        other=self.root/'other'
        other.mkdir()
        (other/'.agent-team-session').write_text(json.dumps(self.cfg))
        box.init(other)
        with self.assertRaises(ValueError):
            box.execute(other,'b','get','case-01')
if __name__=='__main__':
    unittest.main()
