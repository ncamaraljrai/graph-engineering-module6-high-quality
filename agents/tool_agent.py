"""Hand-written Anthropic tool-use loop required by Lab 3.1.

Key protocol invariants:
- full assistant response.content is appended;
- every requested tool receives exactly one tool_result;
- all tool_result blocks for a turn are appended in one user message;
- errors are returned with is_error=true;
- pause_turn is resumable;
- max_steps is a hard bound;
- every tool call is logged.
"""
from __future__ import annotations
import json, time, uuid
from pathlib import Path
from typing import Any
import os
MODEL = os.environ.get("EVAL_MODEL", "claude-opus-5")
from agents.tools import TOOL_DEFINITIONS, execute_tool, ToolError
from agents.confirm import confirm

SYSTEM="""You are a grounded Python code-review agent. Use tools when they can verify a suspected defect. Do not call a tool when the needed evidence is already present. Never invent a tool result. When you have enough evidence, return only the requested final JSON review."""

def _serialize_block(b: Any) -> dict:
    if isinstance(b,dict): return b
    d={"type":getattr(b,"type",None)}
    for k in ("id","name","input","text"):
        if hasattr(b,k): d[k]=getattr(b,k)
    return d

class ToolAgent:
    def __init__(self, client=None, *, log_dir: str="runs/tools", max_steps: int=8):
        if client is None:
            try:
                import anthropic
            except ImportError as exc:
                raise RuntimeError("Live ToolAgent requires anthropic>=0.60") from exc
            client = anthropic.Anthropic()
        self.client=client; self.log_dir=Path(log_dir); self.max_steps=max_steps

    def _log(self, run_id: str, event: dict) -> None:
        self.log_dir.mkdir(parents=True,exist_ok=True)
        with (self.log_dir/f"{run_id}.jsonl").open("a",encoding="utf-8") as f: f.write(json.dumps(event,ensure_ascii=False,default=str)+"\n")

    def run(self, task: str, *, item_id: str="item", effort: str="low") -> dict:
        run_id=f"{item_id}-{uuid.uuid4().hex[:8]}"; messages=[{"role":"user","content":task}]
        calls=[]; total_in=total_out=0; cap_hit=False; pauses=0
        for step in range(1,self.max_steps+1):
            started=time.perf_counter()
            response=self.client.messages.create(model=MODEL,max_tokens=1600,system=SYSTEM,messages=messages,tools=TOOL_DEFINITIONS,output_config={"effort":effort})
            model_ms=(time.perf_counter()-started)*1000
            usage=getattr(response,"usage",None); total_in+=int(getattr(usage,"input_tokens",0) or 0); total_out+=int(getattr(usage,"output_tokens",0) or 0)
            stop=getattr(response,"stop_reason",None)
            self._log(run_id,{"event":"model_turn","step":step,"stop_reason":stop,"latency_ms":model_ms,"content":[_serialize_block(x) for x in response.content]})
            if stop=="pause_turn":
                pauses+=1; messages.append({"role":"assistant","content":response.content}); continue
            if stop=="tool_use":
                messages.append({"role":"assistant","content":response.content})  # FULL content, not text only
                results=[]
                for block in response.content:
                    if getattr(block,"type",None)!="tool_use": continue
                    name=getattr(block,"name",""); args=dict(getattr(block,"input",{}) or {}); tid=getattr(block,"id","")
                    evt={"event":"tool_call","step":step,"name":name,"arguments":args,"tool_use_id":tid}
                    try:
                        ex=execute_tool(name,args); conf=confirm(name,ex.result)
                        evt.update({"result_summary":str(ex.result)[:800],"confirmation":conf.to_dict(),"tool_latency_ms":ex.latency_ms})
                        if conf.accepted:
                            content=json.dumps(ex.result,ensure_ascii=False); block_result={"type":"tool_result","tool_use_id":tid,"content":content}
                        else:
                            block_result={"type":"tool_result","tool_use_id":tid,"content":f"Result rejected: {conf.reason}","is_error":True}
                    except ToolError as e:
                        evt.update({"error":{"message":str(e),"code":e.code,"retryable":e.retryable},"confirmation":{"accepted":False,"verdict":"tool_error","reason":str(e)}})
                        block_result={"type":"tool_result","tool_use_id":tid,"content":f"{e.code}: {e}","is_error":True}
                    calls.append(evt); self._log(run_id,evt); results.append(block_result)
                messages.append({"role":"user","content":results})  # ALL results in ONE user message
                continue
            if stop=="end_turn":
                text="\n".join(getattr(b,"text","") for b in response.content if getattr(b,"type",None)=="text").strip()
                return {"run_id":run_id,"item_id":item_id,"text":text,"tool_calls":calls,"steps":step,"cap_hit":False,"pause_turns":pauses,"input_tokens":total_in,"output_tokens":total_out,"messages":messages}
            # refusal/max_tokens/unknown are explicit non-success states.
            text="\n".join(getattr(b,"text","") for b in response.content if getattr(b,"type",None)=="text").strip()
            return {"run_id":run_id,"item_id":item_id,"text":text,"tool_calls":calls,"steps":step,"cap_hit":False,"pause_turns":pauses,"input_tokens":total_in,"output_tokens":total_out,"stop_reason":stop,"messages":messages}
        cap_hit=True
        # The course asks to synthesize from available evidence. We make a final no-tool call.
        response=self.client.messages.create(model=MODEL,max_tokens=1200,system=SYSTEM+"\nThe tool step cap was reached. Synthesize only from evidence already present and explicitly note unresolved uncertainty.",messages=messages,output_config={"effort":"low"})
        text="\n".join(getattr(b,"text","") for b in response.content if getattr(b,"type",None)=="text").strip()
        return {"run_id":run_id,"item_id":item_id,"text":text,"tool_calls":calls,"steps":self.max_steps,"cap_hit":True,"pause_turns":pauses,"input_tokens":total_in,"output_tokens":total_out,"messages":messages}
