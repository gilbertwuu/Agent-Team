"""Independent regression tests in temporary directories. No business samples."""
from pathlib import Path
import os,sys,tempfile,json,unittest,contextlib,io
P=Path(__file__).resolve().parents[1]
if not (P/'skills').is_dir(): P=P/'plugins/agent-team'
sys.path[:0]=[str(P/'skills/collaborate/scripts'),str(P/'skills/new-agent/scripts')]
import kit,box
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False))
class Gates(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory()
  self.addCleanup(tmp.cleanup)
  self.addCleanup(os.chdir,Path.cwd())
  os.chdir(tmp.name)
  self.dept=Path('departments/编辑部')
  self.roles=['撰稿','数分']
  self.open=('open','编辑部','Q1',*self.roles,'统计','test:peer')
  self.deliver=('deliver','编辑部','Q1')
  self.out=Path('收件箱/Q1.md')
  self.lab=self.dept/'汇总与质检/协作-Q1'
  self.a=self.dept/'撰稿/考核'
  (self.dept/'汇总与质检').mkdir(parents=True)
  dump(self.dept/'部门名册.json',{'岗位':self.roles})
  for role in self.roles:
   f=self.dept/role
   a=f/'考核'
   a.mkdir(parents=True)
   for name in ['工作规范','交接卡','考核/样稿','考核/正反例','考核/新稿']:
    (f/(name+'.md')).write_text(name)
   dump(a/'试题库.json',[[f'测试{i}',i%2] for i in range(10)])
   kit.run('paper','编辑部',role)
   dump(a/'答卷.json',[[k,'单元测试'] for k in kit.read(a/'答案.json')])
   kit.run('grade','编辑部',role)
 def complete(self,key,decision):
  msg=dict(to='peer',cap='统计',goal=key,input='synthetic',expect='count',ttl=60)
  box.execute(self.lab,'owner','ask',key,msg)
  box.execute(self.lab,'peer','claim',key)
  box.execute(self.lab,'peer','reply',key,dict(gen=1,evidence='check',limits='test'))
  box.execute(self.lab,'owner','finish',key,dict(decision=decision,reason='test'))
 def ready(self):
  kit.run(*self.open)
  self.complete('Q1-ping','verified')
  self.complete('Q1','abc'*30)
 def test_bad_marks(self):
  (self.a/'成绩.json').unlink()
  a=kit.read(self.a/'答卷.json')
  for i in [1,3]:a[i][0]=1-a[i][0]
  dump(self.a/'答卷.json',a)
  with self.assertRaises(ValueError):kit.run('grade','编辑部','撰稿')
  with self.assertRaises(ValueError):kit.run(*self.open)
  self.assertFalse(self.lab.exists())
 def test_missing_new_work(self):
  (self.a/'新稿.md').unlink()
  with self.assertRaises(ValueError):kit.run(*self.open)
 def test_same_output(self):
  (self.a/'新稿.md').write_text('考核/样稿')
  with self.assertRaises(ValueError):kit.run(*self.open)
 def test_no_ping(self):
  kit.run(*self.open)
  with self.assertRaises(ValueError):self.complete('Q1','abc'*30)
  with self.assertRaises(ValueError):kit.run(*self.deliver)
  self.assertFalse(self.out.exists())
 def test_no_response(self):
  kit.run(*self.open)
  self.complete('Q1-ping','yes')
  with self.assertRaises(ValueError):kit.run(*self.deliver)
  self.assertFalse(self.out.exists())
 def test_changed_training(self):
  self.ready()
  (self.a/'正反例.md').write_text('changed')
  with self.assertRaises(ValueError):kit.run(*self.deliver)
 def test_same_role(self):
  with self.assertRaises(ValueError):kit.run('open','编辑部','Q1','撰稿','撰稿','统计','test:peer')
 def test_old_file(self):
  self.ready()
  self.out.parent.mkdir()
  self.out.write_text('existing')
  with self.assertRaises(ValueError):kit.run(*self.deliver)
  self.assertEqual(self.out.read_text(),'existing')
 def test_double_delivery(self):
  self.ready()
  r=kit.run(*self.deliver)
  self.assertTrue(kit.run(*self.deliver)['duplicate'])
  self.assertEqual(r['sha256'],kit.digest(self.out))
  self.assertEqual(list(self.out.parent.iterdir()),[self.out])
  self.assertFalse(kit.read(self.lab/'.agent-team-session')['enabled'])
  with self.assertRaises(ValueError):kit.run(*self.open)
 def test_receipt_mismatch(self):
  self.ready()
  kit.run(*self.deliver)
  self.out.write_text('changed')
  with self.assertRaises(ValueError):kit.run(*self.deliver)
 def test_missing_actor(self):
  dump(self.dept/'部门名册.json',{'岗位':['撰稿']})
  with self.assertRaises(ValueError):kit.run(*self.open)
 def test_bad_issue(self):
  with self.assertRaises(ValueError):kit.run('deliver','编辑部','../other')
 def setup_existing(self):
  target=Path('departments/运营部')
  self.proof=target/'分析师/考核/通过.md'
  self.proof.parent.mkdir(parents=True)
  self.proof.write_text('verified')
  (target/'分析师/工作规范.md').write_text('read only')
  dump(target/'部门名册.json',{'岗位':['分析师']})
  dump(self.dept/'部门名册.json',{'岗位':{'editor':'撰稿'}})
  return ['connect','编辑部','Q1','撰稿','考核/成绩.json','运营部','分析师','考核/通过.md','统计','test:peer']
 def test_existing(self):
  req=self.setup_existing()
  reply=kit.run(*req)
  self.assertEqual(reply['directory'][0]['address'],'test:peer')
  self.complete('Q1-ping','ok')
  self.complete('Q1','abc'*30)
  kit.run(*self.deliver)
  self.assertEqual(self.out.read_text(),'abc'*30)
  self.assertTrue(kit.run(*self.deliver)['duplicate'])
  with self.assertRaises(ValueError):kit.run(*req)
 def test_stale_evidence(self):
  kit.run(*self.setup_existing())
  self.complete('Q1-ping','ok')
  self.complete('Q1','abc'*30)
  self.proof.write_text('changed')
  with self.assertRaises(ValueError):kit.run(*self.deliver)
  self.assertFalse(self.out.exists())
 def test_wrong_period(self):
  kit.run(*self.setup_existing())
  with self.assertRaises(ValueError):self.complete('Q2','abc'*30)
 def test_no_evidence(self):
  req=self.setup_existing()
  self.proof.unlink()
  with self.assertRaises(ValueError):kit.run(*req)
  self.assertFalse(self.lab.exists())
 def test_path_escape(self):
  req=self.setup_existing()
  req[7]='../部门名册.json'
  with self.assertRaises(ValueError):kit.run(*req)
 def test_paper_integrity(self):
  paper=self.a/'题面.json'
  changed=kit.read(paper)
  changed[0]='unseen'
  dump(paper,changed)
  with self.assertRaises(ValueError):kit.run(*self.open)
if __name__=='__main__':unittest.main(verbosity=2)
