"""Batch smoke test in a disposable local company. Does not start business services."""
from pathlib import Path
import sys, tempfile, unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from migrate import *
import catalog

class Batch(unittest.TestCase):
    def test_migration(self):
        with tempfile.TemporaryDirectory() as test:
            root=Path(test).resolve()
            dept=root/'departments'/'内部'
            dept.mkdir(parents=True)
            names=['甲','乙']
            save(dept/'部门名册.json',{'岗位':names})
            items=[]
            for uid,other in zip(names,names[::-1]):
                path=dept/uid
                (path/'考核').mkdir(parents=True)
                (path/'运行记录').mkdir()
                (path/'工作规范.md').write_text('仅限内部练习')
                (path/'考核/证明.md').write_text('测试通过')
                card=read(SKILL/'templates/employee.json')
                card.update(department=dept.name,role=uid,id=uid,scope='练习',skills=[uid+'核实'],
                            accept=[other],until=int(time.time()+1800))
                items.append(dict(card=card,evidence='考核/证明.md',reviewed=True))
            def preview():
                with tempfile.TemporaryDirectory() as tmp:
                    return prepare(root,items,Path(tmp).resolve())
            with patch('migrate.check_live',side_effect=ValueError):
                with self.assertRaises(ValueError):
                    commit(root,preview())
            self.assertFalse((root/POLICY).exists())
            self.assertFalse((dept/'甲'/CARD).exists())
            batch=commit(root,preview())
            self.assertEqual((root/handbook.NAME).read_bytes(),handbook.TEMPLATE.read_bytes())
            self.assertTrue(all(x['basics'] for x in inventory(root)))
            team=Team(root,'甲')
            self.assertIn('乙核实',catalog.load(team))
            tx=preview()
            self.assertEqual(commit(root,tx),'unchanged')
            req=dict(owner='甲',scope=team.scope,issue='exercise',goal='test',needs=['乙核实'],review=None,ttl=60)
            self.assertEqual(pool.run('reserve',req,root)['state'],'reserved')
            self.assertIn('"可用":false',catalog.load(team))
            with self.assertRaises(ValueError):rollback(root,batch)
            pool.run('release',{'issue':'exercise'},root)
            card=dept/'乙'/CARD
            data=card.read_bytes()
            card.write_bytes(data+b' ')
            with self.assertRaises(ValueError):rollback(root,batch)
            card.write_bytes(data)
            self.assertEqual(rollback(root,batch),'restored')
            self.assertFalse(card.exists())
            self.assertFalse((root/handbook.NAME).exists())
            self.assertFalse((root/POLICY).exists())
            self.assertEqual((dept/'乙/工作规范.md').read_text(),'仅限内部练习')
if __name__=='__main__':unittest.main()
