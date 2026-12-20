"""No live applications or model calls. Exercise rules before optional directory lookup."""
import sys, tempfile, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
from collaboration import setup_role, Team, read, role_path
from registry import handbook, pool, CARD, SKILL
import network, decide

class EmployeeRules(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.a=setup_role(self.root,'甲','创意')
        self.b=setup_role(self.root,'乙','分析')
        self.file=self.root/handbook.NAME
        self.team=Team(self.root,self.a)

    def test_uses_one_company_file(self):
        self.assertEqual(len(list(self.root.rglob(handbook.NAME))),1)
        for uid in (self.a,self.b):
            t=Team(self.root,uid)
            folder=role_path(self.root,t.pin)
            self.assertIn(handbook.NAME,(folder/'协作入口.md').read_text())
            self.assertEqual((folder/'工作规范.md').read_text(),'仅处理隔离练习。')
            self.assertEqual(t.pin['basics_digest'],handbook.digest(self.root))
            self.assertEqual(t.rules(t.pin).count(self.file.read_text()),1)

    def test_no_call_needed_before_decision(self):
        with patch.object(decide,'model',return_value=({'委托':[],'答复':'完成'},[])) as model:
            network.choose(self.team,{'允许委托':True},110,'none')
            rules=model.call_args.args[0]
            self.assertEqual(rules.count('employee.collaborate'),1)
            self.assertIn(self.file.read_text(),rules)
            self.assertNotIn((SKILL/'SKILL.md').read_text(),rules)
            self.assertIn('仅处理隔离练习。',rules)
            network.choose(self.team,{'允许委托':False},110,'none')
            self.assertIsNone(model.call_args.args[4])

    def test_changed_or_absent(self):
        text=self.file.read_bytes()
        self.file.write_bytes(text+b' altered')
        self.assertFalse(pool.working(self.team.home))
        with self.assertRaises(ValueError):self.team.rules(self.team.pin)
        with self.assertRaises(ValueError):handbook.draft(self.root)
        self.assertEqual(self.file.read_bytes(),text+b' altered')
        self.file.unlink()
        self.assertFalse(pool.working(self.team.home))
        self.file.write_bytes(text)
        self.assertEqual(len(pool.working(self.team.home)),2)

    def test_fresh_role(self):
        cmd=[sys.executable,'-B',str(SKILL.parent/'new-agent/scripts/layout.py'),'--root',str(self.root),'add','--department','样例组','--role','丙']
        for _ in range(2):subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
        p=self.root/'departments/样例组/丙'
        self.assertFalse(read(p/CARD)['until'])
        self.assertFalse(read(p/CARD)['accept'])
        self.assertIn(handbook.NAME,(p/'交接卡.md').read_text())
        self.assertEqual(len(pool.working(self.team.home)),2)

if __name__=='__main__':unittest.main()
