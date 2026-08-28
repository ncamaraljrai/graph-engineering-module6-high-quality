"""Read-only tool surface for Module 3 Track A (code review).

The schema guides the model; every executor validates again. The executors are
intentionally narrow. `run_tests` is suitable for controlled educational
snippets, not arbitrary production code.
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = (PROJECT_ROOT / "data" / "repo").resolve()

class ToolError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool=False, code: str="tool_error"):
        super().__init__(message); self.retryable=retryable; self.code=code

@dataclass
class ToolExecution:
    name: str
    arguments: dict
    result: Any
    latency_ms: float


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }

TOOL_DEFINITIONS = [
    _tool(
        "run_tests",
        "Execute a controlled Python snippet against supplied tests. Call this when a suspected defect can be verified by execution. Do not call it for external facts, repository browsing, or destructive actions.",
        {
            "code": {"type":"string","description":"Python source code under review. Controlled educational snippets only."},
            "tests": {"type":"string","description":"Python assertions that exercise the supplied source code."},
            "timeout_seconds": {"type":"integer","enum":[1,2,5],"description":"Hard execution timeout in seconds; choose the smallest sufficient value."},
        },
        ["code","tests","timeout_seconds"],
    ),
    _tool(
        "run_linter",
        "Run a deterministic static analyzer over Python source. Call this for code-quality, security, reliability, and API-misuse evidence that can be found without executing the program. Do not call it to answer runtime-only behavior or external-data questions.",
        {
            "code": {"type":"string","description":"Python source code to inspect."},
            "profile": {"type":"string","enum":["basic","security","all"],"description":"Analysis profile. Use all unless a narrower profile is sufficient."},
        },
        ["code","profile"],
    ),
    _tool(
        "read_file",
        "Read a UTF-8 file from the repository-under-review. Call this only when the current task requires source from another repository file. Do not call it for arbitrary filesystem paths or when the needed content is already in context.",
        {
            "path": {"type":"string","description":"Repository-relative path such as sample.py. Absolute paths and traversal are forbidden."},
            "encoding": {"type":"string","enum":["utf-8"],"description":"Text encoding; only utf-8 is supported."},
        },
        ["path","encoding"],
    ),
]

FORBIDDEN_RUNTIME = re.compile(r"\b(os|subprocess|socket|requests|urllib|pathlib|shutil)\b|\b(open|eval|exec|compile|__import__)\s*\(")


def _validate_no_extra(args: dict, allowed: set[str], required: set[str]) -> None:
    extra=set(args)-allowed; missing=required-set(args)
    if extra: raise ToolError(f"unexpected argument(s): {sorted(extra)}", code="invalid_arguments")
    if missing: raise ToolError(f"missing required argument(s): {sorted(missing)}", code="invalid_arguments")


def _safe_rel_path(raw: str) -> Path:
    if not isinstance(raw,str) or not raw.strip(): raise ToolError("path must be a non-empty string", code="invalid_arguments")
    candidate=Path(raw)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ToolError("path must be repository-relative and may not contain '..'", code="path_violation")
    resolved=(REPO_ROOT/candidate).resolve()
    try: resolved.relative_to(REPO_ROOT)
    except ValueError: raise ToolError("canonical path escapes repository root", code="path_violation")
    # Refuse symlink escapes and symlinks generally for the lab boundary.
    current=REPO_ROOT
    for part in candidate.parts:
        current=current/part
        if current.exists() and current.is_symlink():
            raise ToolError("symlink paths are not allowed", code="path_violation")
    return resolved


def read_file(path: str, encoding: str) -> dict:
    _validate_no_extra({"path":path,"encoding":encoding},{"path","encoding"},{"path","encoding"})
    if encoding != "utf-8": raise ToolError("encoding must be utf-8", code="invalid_arguments")
    p=_safe_rel_path(path)
    if not p.exists() or not p.is_file(): raise ToolError(f"file not found: {path}", code="not_found")
    text=p.read_text(encoding="utf-8")
    return {"path":path,"content":text,"chars":len(text),"truncated":False}


def _finding(line:int, category:str, severity:str, message:str) -> dict:
    return {"line":line,"category":category,"severity":severity,"message":message}


def run_linter(code: str, profile: str) -> dict:
    _validate_no_extra({"code":code,"profile":profile},{"code","profile"},{"code","profile"})
    if profile not in {"basic","security","all"}: raise ToolError("profile must be basic, security, or all", code="invalid_arguments")
    if not isinstance(code,str) or not code.strip(): raise ToolError("code must be non-empty", code="invalid_arguments")
    try: ast.parse(code)
    except SyntaxError as e: return {"findings":[],"parse_error":f"line {e.lineno}: {e.msg}"}
    lines=code.splitlines(); findings=[]
    def add(rx, cat, sev, msg, flags=0):
        for i,line in enumerate(lines,1):
            if re.search(rx,line,flags): findings.append(_finding(i,cat,sev,msg)); return
    # Deliberately transparent heuristics matched to common defect classes.
    add(r"range\([^\n]*\+\s*1\)","index_error","high","loop bound can index one past the intended range")
    add(r"def\s+\w+\([^\)]*=\s*\[\]", "mutable_default","medium","mutable default argument persists across calls")
    if re.search(r"def\s+\w+\(",code) and "return" not in code and "print(" in code: findings.append(_finding(1,"missing_return","medium","function computes/prints a value but returns None"))
    add(r"/\s*total\b|/\s*b\b", "division_by_zero","high","division has no zero-denominator guard")
    add(r"SELECT .*\{.*\}|f[\"']SELECT", "sql_injection","critical","SQL query interpolates input",re.I)
    add(r"^\s*except\s*:","swallowed_exception","medium","bare except hides unexpected failures")
    add(r"(?:TOKEN|SECRET|PASSWORD)\s*=\s*[\"'][^\"']+[\"']", "hardcoded_secret","critical","credential-like value embedded in source",re.I)
    if re.search(r"\bopen\(",code) and "with open" not in code: add(r"\bopen\(","resource_leak","medium","opened file is not deterministically closed")
    if "global counter" in code and re.search(r"counter\s*=",code): add(r"counter\s*=", "race_condition","high","shared read-modify-write is unsynchronized")
    if "BASE / name" in code or "Path(path)" in code and "resolve" not in code: add(r"BASE\s*/\s*name|Path\(path\)","path_traversal","critical","untrusted path may escape intended root")
    add(r"datetime\.now\(\)","timezone_naive","medium","naive local datetime creates ambiguous time semantics")
    add(r"float\(.*price|float\(unit_price", "float_money","high","binary floating-point arithmetic used for money")
    if "while True" in code and "except" in code: add(r"while\s+True", "unbounded_retry","high","retry loop has no bound/backoff")
    if "current_user" in code and "return doc" in code and not re.search(r"owner|authoriz|tenant",code,re.I): add(r"return\s+doc", "authz_bypass","critical","record is returned without authorization check")
    if re.search(r"for .*customer",code) and re.search(r"query_orders\(",code): add(r"query_orders\(","n_plus_one","medium","query executed inside loop")
    if "async def" in code and "time.sleep" in code: add(r"time\.sleep", "blocking_async","high","blocking sleep stalls async event loop")
    if re.search(r"for .* in .*\.items\(\)",code) and re.search(r"del\s+\w+\[",code): add(r"del\s+", "mutation_during_iteration","high","dictionary mutated during iteration")
    if "tenant_id" in code and re.search(r"key\s*=\s*user_id",code): add(r"key\s*=\s*user_id", "cache_key_scope","critical","tenant id omitted from cache key")
    add(r"verify\s*=\s*False", "tls_verification_disabled","high","TLS verification disabled")
    if ".exists()" in code and ("write_text" in code or "open(" in code): add(r"\.exists\(\)", "toctou","high","check and use are separate operations")
    if "with a.lock" in code and "with b.lock" in code and code.find("with b.lock") < code.rfind("with a.lock"): add(r"with\s+b\.lock", "deadlock","critical","lock acquisition order is inconsistent")
    if re.search(r"requests\.get\(url",code): add(r"requests\.get\(url", "ssrf","critical","server fetches arbitrary supplied URL")
    add(r"pickle\.loads", "unsafe_deserialization","critical","pickle deserialization can execute code")
    if "if key in seen" in code and "seen.add" in code: add(r"if\s+key\s+in\s+seen", "non_atomic_check_set","high","check-then-set is not atomic")
    if "len(batch) < api.page_size" in code and code.find("break") < code.find("rows.extend(batch)"): add(r"if\s+len\(batch\)", "pagination_loss","high","final short page is discarded before append")
    # Profile filtering.
    security={"sql_injection","hardcoded_secret","path_traversal","authz_bypass","cache_key_scope","tls_verification_disabled","ssrf","unsafe_deserialization"}
    if profile=="security": findings=[f for f in findings if f["category"] in security]
    elif profile=="basic": findings=[f for f in findings if f["category"] not in security]
    # dedupe preserving order
    seen=set(); out=[]
    for f in findings:
        k=(f['line'],f['category'])
        if k not in seen: seen.add(k); out.append(f)
    return {"findings":out,"parse_error":None}


def run_tests(code: str, tests: str, timeout_seconds: int) -> dict:
    _validate_no_extra({"code":code,"tests":tests,"timeout_seconds":timeout_seconds},{"code","tests","timeout_seconds"},{"code","tests","timeout_seconds"})
    if timeout_seconds not in {1,2,5}: raise ToolError("timeout_seconds must be 1, 2, or 5", code="invalid_arguments")
    if not code.strip() or not tests.strip(): raise ToolError("code and tests must be non-empty", code="invalid_arguments")
    combined=code+"\n\n"+tests+"\n"
    if FORBIDDEN_RUNTIME.search(combined): raise ToolError("controlled runner rejected unsafe runtime capability", code="sandbox_reject")
    try: ast.parse(combined)
    except SyntaxError as e: return {"exit_code":2,"stdout":"","stderr":f"SyntaxError line {e.lineno}: {e.msg}"}
    with tempfile.TemporaryDirectory(prefix="m3-run-") as td:
        p=Path(td)/"case.py"; p.write_text(combined,encoding="utf-8")
        try:
            cp=subprocess.run([sys.executable,"-I","-S",str(p)],cwd=td,capture_output=True,text=True,timeout=timeout_seconds,env={"PYTHONIOENCODING":"utf-8"})
            return {"exit_code":cp.returncode,"stdout":cp.stdout[-6000:],"stderr":cp.stderr[-6000:]}
        except subprocess.TimeoutExpired:
            raise ToolError(f"test execution timed out after {timeout_seconds}s", retryable=True, code="timeout")

EXECUTORS: dict[str, Callable[...,dict]]={"run_tests":run_tests,"run_linter":run_linter,"read_file":read_file}


def execute_tool(name: str, arguments: dict) -> ToolExecution:
    if name not in EXECUTORS: raise ToolError(f"unknown tool: {name}", code="unknown_tool")
    start=time.perf_counter(); result=EXECUTORS[name](**arguments); ms=(time.perf_counter()-start)*1000
    return ToolExecution(name=name,arguments=arguments,result=result,latency_ms=ms)
