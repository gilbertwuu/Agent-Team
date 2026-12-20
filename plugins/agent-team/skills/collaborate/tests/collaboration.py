"""Offline regression suite for onboarding, delegation and revocation; no remote calls."""
from pathlib import Path
import tempfile, sys, subprocess, unittest, time, contextlib, io
from unittest.mock import patch
S=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(S))
from registry import *
import dispatch, receiver

def setup_role(root,name,skill,dept='样例组',accept=None):
    layout=S.parents[1]/'new-agent/scripts/layout.py'
    subprocess.run([sys.executable,'-B',str(layout),'--root',str(root),'add','--department',dept,'--role',name],
                   stdout=subprocess.DEVNULL,check=True)
    p=root/'departments'/dept/name
    card=read(p/CARD)
    require(card['runtime']==ENGINE and not card['until'] and not card['accept'],'unexpected grants')
    card.update(scope='testing',until=int(time.time()+1200),skills=[skill] if skill else [],
                accept=(accept if accept is not None else ['@scope']) if skill else [])
    (p/CARD).write_text(dump(card))
    (p/'工作规范.md').write_text('仅处理隔离练习。')
    (p/'考核/样例.md').write_text('仅限模拟机构的测试证据')
    activate(root,dept,name,'考核/样例.md')
    return card['id']

def delegate(cap,q='先确认当前安排'):
    return dict(理由='还缺一份证据',委托=[dict(能力=cap,问题=q,验收要求='给出来源')],答复='')
FINAL=dict(理由='已验收',委托=[],答复='核对完毕')
def plans(*items):
    it=iter(items)
    def plan(*args):
        result=next(it)
        return result,([dict(tool='collaborate',ok=True)] if result['委托'] else [])
    return plan

def transport(team,who,num,seconds):
    receiver.receive(team,who,num,seconds,lambda *_:dict(evidence='合成证据',limits='测试范围'))

class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name).resolve()
        cls.a=setup_role(cls.root,'主办','')
        cls.b=setup_role(cls.root,'甲','核查')
        cls.c=setup_role(cls.root,'乙','查询')
        cls.d=setup_role(cls.root,'丙','受限',accept=['其他人'])
    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
    def setUp(self):
        self.team=Team(self.root,self.a)
    def task(self,*steps,send=transport):
        return dispatch.run(self.team,self._testMethodName,'检查',plans(*steps),send)
    def tearDown(self):
        self.assertFalse(any(r['state']=='reserved' for r in pool.records(self.team.home).values()))
    def test_solo(self):
        self.assertEqual(self.task(FINAL)['rounds'],[])
    def test_one(self):
        self.assertEqual(self.task(delegate('查询'),FINAL)['rounds'],[[self.c]])
    def test_parallel(self):
        req=delegate('查询')
        req['委托']+=delegate('核查')['委托']
        self.assertEqual(set(self.task(req,FINAL)['rounds'][0]),{self.b,self.c})
    def test_next(self):
        result=self.task(delegate('核查'),delegate('查询','查回信中出现的新编号'),FINAL)
        self.assertEqual(result['rounds'],[[self.b],[self.c]])
    def test_follow_up(self):
        self.assertEqual(len(self.task(delegate('核查'),delegate('核查','再确认新编号的适用日期'),FINAL)['rounds']),2)
    def test_repeated_question(self):
        self.assertEqual(len(self.task(delegate('核查'),delegate('核查'),FINAL)['rounds']),1)
    def test_duplicate(self):
        self.task(FINAL)
        with self.assertRaises(FileExistsError): self.task(FINAL)
    def test_forbidden(self):
        with self.assertRaises(ValueError):self.task(delegate('受限'))
    def test_missing(self):
        with self.assertRaises(ValueError):self.task(delegate('未登记'))
    def test_timeout(self):
        def fail(*a):raise TimeoutError()
        with self.assertRaises(TimeoutError):self.task(delegate('查询'),send=fail)
    def test_block(self):
        def fail(*a):raise ValueError()
        def send(*args):receiver.receive(*args,worker=fail)
        with self.assertRaises(ValueError):self.task(delegate('核查'),send=send)
    def test_no_skill(self):
        with self.assertRaises(ValueError):
            dispatch.run(self.team,'none','检查',lambda *a:(delegate('查询'),[]),transport)
    def test_revoked(self):
        path=role_path(self.root,self.team.members()[self.b])/CARD
        old=path.read_bytes()
        try:
            path.write_bytes(old+b' ')
            self.assertNotIn(self.b,self.team.members())
        finally:path.write_bytes(old)
    def test_no_copy(self):
        self.assertNotEqual(self.a,self.b)
        self.assertFalse(self.team.pin['skills'])
        self.assertNotIn(self.d,self.team.members())
    def test_limits(self):
        self.assertTrue(dispatch.limit(self.team.card,[],[{}]*3))
        self.assertTrue(dispatch.limit(self.team.card,delegate('查询','其他')['委托'],[delegate('查询')]*2))
    def test_read_scope(self):
        path=role_path(self.root,self.team.pin)
        with self.assertRaises(ValueError):
            documents(path,dict(materials=['../工作规范.md'],max_age_hours=5))

if __name__=='__main__':unittest.main()
