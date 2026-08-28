"""Read/write permission boundary with confirmation gate, dry-run, and audit."""
from __future__ import annotations
import json, time, uuid
from pathlib import Path
from dataclasses import dataclass
from agents.tools import REPO_ROOT, _safe_rel_path, ToolError

SEVERITIES={"low","medium","high","critical"}

class ReadOnlyRepo:
    """Capability object intentionally has no write method."""
    def read(self, rel: str) -> str:
        p=_safe_rel_path(rel)
        if not p.exists(): raise ToolError(f"file not found: {rel}",code="not_found")
        return p.read_text(encoding="utf-8")

class CommentStore:
    def __init__(self,path: Path): self.path=path; self.path.parent.mkdir(parents=True,exist_ok=True)
    def append(self,record: dict):
        with self.path.open('a',encoding='utf-8') as f: f.write(json.dumps(record,ensure_ascii=False)+"\n")

@dataclass
class GateDecision:
    approved: bool; mode: str; reason: str

def confirmation_gate(mode: str, args: dict) -> GateDecision:
    if mode=="auto_approve": return GateDecision(True,mode,"approved by configured gate")
    if mode=="auto_deny": return GateDecision(False,mode,"user declined the write")
    if mode=="interactive":
        answer=input(f"Approve post_review_comment {args}? [y/N] ").strip().lower()
        return GateDecision(answer in {'y','yes'},mode,"interactive approval" if answer in {'y','yes'} else "interactive denial")
    raise ValueError(f"unknown gate mode {mode}")

class ReviewWriter:
    def __init__(self, store: CommentStore, audit_path: Path): self.store=store; self.audit_path=audit_path; self.audit_path.parent.mkdir(parents=True,exist_ok=True)
    def _audit(self, event: dict):
        with self.audit_path.open('a',encoding='utf-8') as f: f.write(json.dumps(event,ensure_ascii=False)+"\n")
    def post_review_comment(self, *, file: str, line: int, severity: str, body: str, run_id: str, item_id: str, gate_mode: str, dry_run: bool=False) -> dict:
        args={"file":file,"line":line,"severity":severity,"body":body}; ts=time.time(); validation="pending"; outcome="not_executed"; gate=None
        try:
            # Executor validation is independent from tool schema.
            p=_safe_rel_path(file)
            if not p.exists() or not p.is_file(): raise ToolError("target file does not exist",code="not_found")
            n_lines=len(p.read_text(encoding='utf-8').splitlines())
            if not isinstance(line,int) or not (1<=line<=max(1,n_lines)): raise ToolError(f"line must be within 1..{n_lines}",code="invalid_arguments")
            if severity not in SEVERITIES: raise ToolError(f"severity must be one of {sorted(SEVERITIES)}",code="invalid_arguments")
            if not isinstance(body,str) or not (1<=len(body)<=1000): raise ToolError("body length must be 1..1000 characters",code="invalid_arguments")
            validation="passed"
            gate=confirmation_gate(gate_mode,args)
            if not gate.approved:
                outcome="denied"; result={"ok":False,"is_error":True,"message":"Write declined by user; no side effect occurred."}
            elif dry_run:
                outcome="dry_run"; result={"ok":True,"dry_run":True,"would_write":args}
            else:
                record={"comment_id":uuid.uuid4().hex[:10],**args,"run_id":run_id,"item_id":item_id,"ts":ts}; self.store.append(record); outcome="written"; result={"ok":True,"comment_id":record['comment_id']}
        except ToolError as e:
            validation=f"failed:{e.code}"; result={"ok":False,"is_error":True,"message":str(e),"code":e.code}; outcome="validation_failed"
        self._audit({"timestamp":ts,"run_id":run_id,"item_id":item_id,"tool":"post_review_comment","arguments":args,"gate_decision":None if gate is None else gate.__dict__,"executor_validation":validation,"dry_run":dry_run,"outcome":outcome})
        return result
