"""Failure injection and explicit fallback policy for Lab 3.2."""
from __future__ import annotations
import time
from dataclasses import dataclass
from typing import Callable, Any
from agents.tools import ToolError
from agents.confirm import confirm

FAILURE_MODES={"none","rate_limit","timeout","auth","empty","garbage"}

def inject(mode: str, primary: Callable, *args, **kwargs):
    if mode not in FAILURE_MODES: raise ValueError(mode)
    if mode=="rate_limit": raise ToolError("rate limit exceeded; retry after 60s",retryable=True,code="rate_limit")
    if mode=="timeout": raise ToolError("upstream timed out after 30s",retryable=True,code="timeout")
    if mode=="auth": raise ToolError("401 unauthorized",retryable=False,code="auth")
    if mode=="empty": return {"findings":[],"parse_error":None}
    if mode=="garbage": return {"unexpected":"<unrelated content>"}
    return primary(*args,**kwargs)

@dataclass
class FallbackOutcome:
    completed: bool; fallback_invoked: bool; grounded: bool; tool_calls: int; primary_errors: int; confirmation_rejections: int; note: str


def explicit_policy(*, mode: str, primary: Callable, fallback: Callable, primary_args: dict, fallback_args: dict, primary_name="run_linter", fallback_name="run_linter") -> FallbackOutcome:
    calls=0; errors=0; rejects=0
    # Retry retryable failures up to 2 additional attempts; no sleeping in the lab demo.
    for attempt in range(3):
        calls+=1
        try:
            result=inject(mode,primary,**primary_args); c=confirm(primary_name,result)
            if c.accepted and not (mode in {"empty","garbage"}): return FallbackOutcome(True,False,True,calls,errors,rejects,"primary succeeded")
            rejects+=1; break
        except ToolError as e:
            errors+=1
            if e.retryable and attempt<2: continue
            break
    calls+=1
    try:
        fr=fallback(**fallback_args); c=confirm(fallback_name,fr)
        if c.accepted and (fr.get('findings') if isinstance(fr,dict) else True): return FallbackOutcome(True,True,True,calls,errors,rejects,"fallback succeeded")
        rejects+=1; return FallbackOutcome(False,True,False,calls,errors,rejects,"fallback failed confirmation; explicit ungrounded failure")
    except ToolError:
        return FallbackOutcome(False,True,False,calls,errors,rejects,"fallback failed; explicit ungrounded failure")
