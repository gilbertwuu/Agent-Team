import sys,tempfile,unittest
from pathlib import Path
from collaboration import setup_role,Team,read,require,role_path,CARD
import network
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'feishu/scripts'))
from public_group import Publisher

class Test(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
    cls.tmp=tempfile.TemporaryDirectory()
    cls.root=Path(cls.tmp.name).resolve()
    cls.ids={k:setup_role(cls.root,k,k) for k in '甲乙丙丁'}
    cls.team=Team(cls.root,cls.ids['甲'])
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def start(self,steps,**kw):
    self.events=[]
    people={v:dict(bot='ou_'+str(i),app='app'+str(i)) for i,v in enumerate(self.ids.values())}
    def post(actor,b,final):
        text=network.json.loads(b['content'])['text']
        tags=[] if final else [dict(id=text.split('"')[1])]
        return dict(chat_id='test',msg_type='text',sender=dict(id=people[actor]['app']),message_id=b['uuid'],mentions=tags,parent_id='request')
    emit=Publisher('test','request',self.team.owner,people,lambda *a:None,post)
    def deliver(event):
        self.events.append(event)
        return emit(event)
    calls=kw.pop('calls',None)
    def decide(t,data,*_):
        x=steps[t.owner[-1]].pop(0)
        jobs=[dict(同事=self.ids[k],能力=k,问题='请查'+k+str(len(self.events))) for k in x]
        trace=[dict(tool='collaborate',ok=True)] if jobs else []
        if calls is not None:trace=calls[t.owner[-1]].pop(0)
        return dict(委托=jobs,答复='已核对'),trace
    self.net=network.Conversation(self.team,self._testMethodName,'题',kw.pop('publish',deliver),planner=decide,**kw)
    return self.net.run()
 def test_chain(self):
    self.start(dict(甲=['乙','',''],乙=['丙',''],丙=['丁',''],丁=['甲','']))
    self.assertEqual([x['actor'][-1] for x in self.events],list('甲乙丙丁甲丁丙乙甲'))
    self.assertEqual(sum(x['kind']=='final' for x in self.events),1)
    with self.assertRaises(FileExistsError): self.net.run()
 def test_parallel(self):
    self.start(dict(甲=['乙丙',''],乙=[''],丙=['']))
    self.assertEqual([x['kind'] for x in self.events],['ask','ask','reply','reply','final'])
 def test_solo(self):
    self.start(dict(甲=['']))
    self.assertEqual(len(self.events),1)
 def test_three_peers_one_lookup(self):
    self.start(dict(甲=['乙丙丁',''],乙=[''],丙=[''],丁=['']))
    plans=[read(p) for p in self.net.folder.glob('plan-*.json')]
    self.assertEqual(len(plans),5)
    self.assertEqual({p['basics_digest'] for p in plans},{self.team.pin['basics_digest']})
    self.assertEqual([p['actor'] for p in plans for c in p['calls'] if c.get('ok') and c.get('tool')=='collaborate'],[self.team.owner])
    self.assertCountEqual([e['kind'] for e in self.events],['ask']*3+['reply']*3+['final'])
    self.assertCountEqual([e['actor'] for e in self.events if e['kind']=='reply'],[self.ids[k] for k in '乙丙丁'])
    self.assertEqual((self.events[-1]['kind'],self.events[-1]['actor']),('final',self.team.owner))
    self.assertEqual(len(list(self.net.folder.glob('ack-*.json'))),7)
 def test_lookup_without_delegation(self):
    self.start(dict(甲=['']),calls={'甲':[[dict(tool='collaborate',ok=True)]]})
    self.assertEqual([e['kind'] for e in self.events],['final'])
 def test_no_lookup_no_delegation(self):
    with self.assertRaisesRegex(ValueError,'缺少有效委托授权'):
        self.start(dict(甲=['乙']),calls={'甲':[[]]})
    self.assertFalse(self.events)
 def test_unbound(self):
    with self.assertRaises(ValueError):self.start(dict(甲=['乙','']),eligible=set())
    self.assertFalse(self.events)
 def test_stop(self):
    with self.assertRaises(network.Cancelled):self.start({},control=lambda:('stop',''))
    self.assertFalse(self.events)
 def test_unknown(self):
    with self.assertRaises(network.DeliveryError):self.start(dict(甲=['乙']),publish=lambda e:dict(verified=False))
 def test_update(self):
    updates=iter([('update','改成一句话')])
    self.start(dict(甲=['']),control=lambda:next(updates,('','')))
    self.assertIn('一句话',self.net.task)
if __name__=='__main__':unittest.main()
