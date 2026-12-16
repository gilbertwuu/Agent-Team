import unittest, json, subprocess
from unittest.mock import patch
import model
payload={'报告':{'A1':['反馈','6 份'],'B1':['交付','3 项']},'问题':'请把刚才两条整理成选题，每项给一个待核实问题','本轮前文':[{'引用':['A1','B1']}]}
class Offline(unittest.TestCase):
    def test_cli(self):
        result=json.dumps({'kind':'brief','text':'反馈样本如何选择？交付哪些项目？','refs':['A1','B1']})
        events=[{'type':'item.completed','item':{'type':'agent_message','text':result}},{'type':'turn.completed'}]
        replies=[subprocess.CompletedProcess([],0,'Logged in using ChatGPT',''),
                 subprocess.CompletedProcess([],0,'\n'.join(map(json.dumps,events)),'')]
        with patch.object(model,'CODEX','mock'),patch.object(subprocess,'run',side_effect=replies) as run:
            r,meta=model.respond(payload,delay=lambda n:None)
            self.assertEqual(meta['mode'],'model')
            self.assertEqual(r['refs'],['A1','B1'])
            args=run.call_args.args[0]
            self.assertIn('web_search="disabled"',args)
            self.assertIn('read-only',args)
            self.assertNotIn('OPENAI_API_KEY',run.call_args.kwargs['env'])
    def test_fallback(self):
        def limited(*args,**kw):raise RuntimeError('429')
        waits=[]
        r,meta=model.respond(payload,run=limited,delay=waits.append)
        self.assertEqual(waits,[10])
        self.assertEqual(meta['mode'],'snapshot')
        self.assertEqual(r['refs'],['A1','B1'])
        self.assertIn('限流',r['text'])
    def test_tool_rejected(self):
        r,meta=model.respond(payload,run=lambda *a,**kw:('',{'tools':['unexpected']}))
        self.assertEqual(meta['mode'],'notice')
        self.assertEqual(r['refs'],[])
if __name__=='__main__':unittest.main()
