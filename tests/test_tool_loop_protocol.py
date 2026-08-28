import unittest, tempfile
from pathlib import Path
from types import SimpleNamespace
from agents.tool_agent import ToolAgent

class Block:
    def __init__(self,type,**kw): self.type=type; self.__dict__.update(kw)
class Resp:
    def __init__(self,stop,content): self.stop_reason=stop; self.content=content; self.usage=SimpleNamespace(input_tokens=10,output_tokens=5)
class Messages:
    def __init__(self,responses): self.responses=list(responses); self.requests=[]
    def create(self,**kw): self.requests.append(kw); return self.responses.pop(0)
class Client:
    def __init__(self,responses): self.messages=Messages(responses)

class LoopTests(unittest.TestCase):
    def test_parallel_tool_results_are_one_user_message(self):
        r1=Resp('tool_use',[Block('tool_use',id='a',name='run_linter',input={'code':'def f():\n    return 1\n','profile':'all'}),Block('tool_use',id='b',name='read_file',input={'path':'sample.py','encoding':'utf-8'})])
        r2=Resp('end_turn',[Block('text',text='{}')]); c=Client([r1,r2])
        with tempfile.TemporaryDirectory() as td:
            out=ToolAgent(c,log_dir=td).run('x')
        req2=c.messages.requests[1]['messages']; last=req2[-1]
        self.assertEqual(last['role'],'user'); self.assertEqual(len(last['content']),2)
        self.assertEqual({x['tool_use_id'] for x in last['content']},{'a','b'})
    def test_pause_turn_is_resumed(self):
        c=Client([Resp('pause_turn',[Block('text',text='paused')]),Resp('end_turn',[Block('text',text='done')])])
        with tempfile.TemporaryDirectory() as td: out=ToolAgent(c,log_dir=td).run('x')
        self.assertEqual(out['pause_turns'],1); self.assertEqual(out['text'],'done')
if __name__=='__main__': unittest.main()
