"""Synthetic peer events in separate processes. No network, account or model."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

root = Path(__file__).resolve().parents[1]
plugin = root if (root/'skills').exists() else root/'plugins/agent-team'
sys.path.insert(0,str(plugin/'skills/collaborate/scripts'))
import box, kit, wake

REQ = dict(to='peer',cap='compare',goal='choose a variant',input='snapshot-1',
           expect='show comparison and limits',ttl=1800)
ANS = dict(evidence='A 3/10, B 4/10', limits='Synthetic data, ten trials each')
DRAFT = dict(decision='Test B with a larger sample. The observed difference is only one user and may not persist.',reason='Too few observations')
PASS = {'pass':True,'reason':'Figures and limitations match the synthetic input.'}

def worker():
    actor,event=json.load(sys.stdin)
    data=wake.take(Path('departments/research/汇总与质检/协作-demo'),actor,event)
    stage=event['stage']
    if stage=='response':
        assert data['response']==ANS
    if stage=='draft':
        assert data['draft']==DRAFT
    events=[]
    outcome=wake.submit(Path('departments/research/汇总与质检/协作-demo'),actor,event,
                        {'request':ANS,'response':DRAFT,'draft':PASS}[stage],
                        lambda role,msg: events.append([role,msg]) is None)
    print(json.dumps([os.getpid(),events,outcome]))

class EventTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,os.getcwd())
        os.chdir(tmp.name)
        for dept,name in [('research','editor'),('analytics','analyst')]:
            role=Path('departments')/dept/name
            role.mkdir(parents=True)
            (role.parent/'部门名册.json').write_text(json.dumps({'岗位':[name]}))
            for f in ['工作规范.md','exam.md']:
                (role/f).write_text('synthetic proof')
        self.root=Path(kit.run('connect','research','demo','editor','exam.md','analytics',
                               'analyst','exam.md','compare','fixture')['inbox'])
        self.events=[]
        self.emit=lambda a,e:self.events.append((a,e)) is None
    def ping(self):
        def call(a,op,b=None):return box.execute(self.root,a,op,'demo-ping',b)
        call('owner','ask',dict(REQ,input='ping'))
        call('peer','claim')
        call('peer','reply',dict(ANS,gen=1))
        call('owner','finish',DRAFT)
    def start(self):
        self.ping()
        wake.begin(self.root,REQ,self.emit)
        return self.events[0][1]
    def test_three_wakes_and_one_output(self):
        self.start()
        processes=set()
        for actor,stage in [('peer','request'),('owner','response'),('peer','draft')]:
            who,event=self.events.pop()
            self.assertEqual((who,event['stage']),(actor,stage))
            self.assertEqual(set(event),{'stage','ticket'})
            pid,added,out=json.loads(subprocess.check_output(
                [sys.executable,'-B',str(Path(__file__).resolve()),'worker'],
                input=json.dumps([actor,event]).encode()))
            processes.add(pid)
            self.events.extend(added)
        self.assertEqual(len(processes),3)
        self.assertEqual(out['state'],'done')
        self.assertFalse(self.events)
        self.assertTrue(all(r['opened'] and r['finished'] for r in wake.audit(self.root)))
        kit.run('deliver','research','demo')
        self.assertTrue(kit.run('deliver','research','demo')['duplicate'])
        self.assertEqual(Path('收件箱/demo.md').read_text(),DRAFT['decision'])
    def test_delivery_gate(self):
        self.start()
        for result in (ANS,DRAFT,PASS):
            actor,event=self.events.pop()
            wake.take(self.root,actor,event)
            wake.submit(self.root,actor,event,result,self.emit)
        kit.run('deliver','research','demo')
        calls=[]
        def send(*args):
            calls.append(args)
            raise TimeoutError
        def run(target='inbox',found=False,**kw):
            return wake.deliver_once(self.root,target,send,lambda *a:found,**kw)
        self.assertEqual(run()['state'],'preview')
        with self.assertRaises(ValueError):run(preview=False)
        self.assertFalse(calls)
        live=dict(authorized=True,preview=False)
        self.assertEqual(run(**live)['state'],'unknown')
        with self.assertRaises(ValueError):run('another',**live)
        self.assertEqual(run(found=True,**live)['state'],'verified')
        self.assertTrue(run(**live)['duplicate'])
        self.assertEqual(len(calls),1)
        Path('收件箱/demo.md').write_text('unexpected')
        with self.assertRaises(ValueError):run(**live)
    def test_no_handshake(self):
        with self.assertRaises(ValueError):wake.begin(self.root,REQ,self.emit)
    def test_redelivery_and_concurrency(self):
        event=self.start()
        self.assertTrue(wake.begin(self.root,REQ,self.emit)['duplicate'])
        def read(i):
            try:return bool(wake.take(self.root,'peer',event))
            except ValueError:return False
        with ThreadPoolExecutor(4) as pool:self.assertEqual(sum(pool.map(read,range(6))),1)
        self.assertEqual(len(self.events),1)
    def test_scope(self):
        event=self.start()
        for actor,e in [('owner',event),('peer',dict(event,ticket='bad'))]:
            with self.assertRaises(ValueError):wake.take(self.root,actor,e)
        with self.assertRaises(ValueError):wake.submit(self.root,'peer',event,ANS,self.emit)
        with self.assertRaises(ValueError):box.execute(self.root,'peer','claim','demo')
    def test_expiry(self):
        event=self.start()
        with patch('time.time',return_value=10**11),self.assertRaises(ValueError):
            wake.take(self.root,'peer',event)
    def test_revoke(self):
        event=self.start()
        cfg=box.config(self.root)
        cfg['enabled']=False
        (self.root/'.agent-team-session').write_text(json.dumps(cfg))
        with self.assertRaises(ValueError):wake.take(self.root,'peer',event)
    def test_reject(self):
        self.start()
        for result in [ANS,DRAFT,{'pass':False,'reason':'source missing'}]:
            who,event=self.events.pop()
            wake.take(self.root,who,event)
            out=wake.submit(self.root,who,event,result,self.emit)
        self.assertEqual(out['state'],'blocked')
        with self.assertRaises(ValueError):kit.run('deliver','research','demo')
    def test_unknown_ack(self):
        self.ping()
        def fail(*a):raise TimeoutError
        self.assertEqual(wake.begin(self.root,REQ,fail)['notification'],'unknown')
        self.assertEqual(wake.dispatch(self.root,self.emit),'unknown')
        self.assertFalse(self.events)
    def test_restart_before_notify(self):
        self.ping()
        box.execute(self.root,'owner','ask_event','demo',REQ)
        self.assertEqual(wake.dispatch(self.root,self.emit),'accepted')
        wake.dispatch(self.root,self.emit)
        self.assertEqual(len(self.events),1)
    def test_stale_response(self):
        e=self.start()
        wake.take(self.root,'peer',e)
        wake.submit(self.root,'peer',e,ANS,self.emit)
        with self.assertRaises(ValueError):wake.submit(self.root,'peer',e,ANS,self.emit)

if __name__=='__main__':
    if sys.argv[1:]==['worker']:worker()
    else:unittest.main()
