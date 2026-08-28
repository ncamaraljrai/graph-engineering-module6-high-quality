from __future__ import annotations
import json, tempfile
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

def main():
    responses=[
        Resp('tool_use',[
            Block('tool_use',id='call_lint_001',name='run_linter',input={'code':'def f(x):\n    return 1/x\n','profile':'all'}),
            Block('tool_use',id='call_file_002',name='read_file',input={'path':'sample.py','encoding':'utf-8'}),
        ]),
        Resp('pause_turn',[Block('text',text='server-side work paused; resume')]),
        Resp('end_turn',[Block('text',text='{"findings":[]}')]),
    ]
    client=Client(responses)
    out=ToolAgent(client,log_dir='runs/tools-demo/protocol-log').run('Protocol demonstration',item_id='protocol-demo')
    second_request=client.messages.requests[1]
    msgs=second_request['messages']
    tool_result_message=next(m for m in msgs if m.get('role')=='user' and isinstance(m.get('content'),list) and m['content'] and isinstance(m['content'][0],dict) and m['content'][0].get('type')=='tool_result')
    assistant_tool_message=next(m for m in msgs if m.get('role')=='assistant' and isinstance(m.get('content'),list) and m['content'] and getattr(m['content'][0],'type',None)=='tool_use')
    artifact={
        'measurement_status':'OFFLINE_PROTOCOL_DEMO',
        'full_assistant_content_preserved': assistant_tool_message['role']=='assistant' and len(assistant_tool_message['content'])==2,
        'tool_results_single_user_message': tool_result_message['role']=='user' and len(tool_result_message['content'])==2,
        'tool_result_ids':[x['tool_use_id'] for x in tool_result_message['content']],
        'pause_turns':out['pause_turns'],
        'final_text':out['text'],
        'steps':out['steps'],
        'tool_calls':out['tool_calls'],
    }
    Path('runs/tools-demo/protocol-trace.json').write_text(json.dumps(artifact,indent=2),encoding='utf-8')
    print(json.dumps(artifact,indent=2))
    return 0
if __name__=='__main__': raise SystemExit(main())
