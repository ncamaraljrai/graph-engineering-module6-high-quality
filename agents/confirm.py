"""Result confirmation: validate before a tool result is incorporated."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any

@dataclass
class Confirmation:
    accepted: bool
    verdict: str
    reason: str
    def to_dict(self): return asdict(self)

def confirm(name: str, result: Any, *, query: str|None=None) -> Confirmation:
    if not isinstance(result, dict): return Confirmation(False,"reject_type","result is not an object")
    if name=="run_tests":
        if not isinstance(result.get("exit_code"),int) or not isinstance(result.get("stdout"),str) or not isinstance(result.get("stderr"),str):
            return Confirmation(False,"reject_schema","run_tests result has wrong field types")
        stderr=result["stderr"].strip()
        if result["exit_code"]==0 and stderr and any(x in stderr.lower() for x in ["traceback","exception","error"]):
            return Confirmation(False,"reject_stderr","stderr indicates a hidden failure despite exit code 0")
        return Confirmation(True,"accept","execution result is structurally valid; stderr inspected")
    if name=="run_linter":
        findings=result.get("findings")
        if not isinstance(findings,list): return Confirmation(False,"reject_schema","findings must be a list")
        if result.get("parse_error"): return Confirmation(False,"reject_parse_error",str(result['parse_error']))
        if not findings: return Confirmation(True,"accept_empty","linter produced zero findings; empty was explicitly checked")
        if any(not isinstance(x,dict) or not {"line","category","severity","message"} <= set(x) for x in findings):
            return Confirmation(False,"reject_schema","one or more linter findings are malformed")
        return Confirmation(True,"accept","non-empty linter findings validated")
    if name=="read_file":
        content=result.get("content")
        if not isinstance(content,str): return Confirmation(False,"reject_schema","file content must be text")
        if result.get("truncated"): return Confirmation(False,"reject_truncated","file result is truncated")
        if not content.strip(): return Confirmation(False,"reject_empty","file is empty")
        return Confirmation(True,"accept","file exists, is non-empty, and is not truncated")
    return Confirmation(False,"reject_unknown_tool",f"no confirmation policy for {name}")
