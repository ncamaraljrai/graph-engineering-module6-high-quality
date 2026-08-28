"""Offline route definitions and router instrumentation."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

from agents.evidence_refiner import refine_findings
from agents.offline_multiagent_roles import panel_review
from agents.review_panel import merge_panel
from agents.tools import execute_tool
from agents.workflow.chain import GatedChain
from agents.workflow.schemas import RouteDecision
from agents.workflow.stages import COMPLEX_ONLY_CATEGORIES

SECURITY_RX = re.compile(
    r"SELECT|TOKEN\s*=|BASE\s*/|current_user|tenant_id|verify\s*=\s*False|"
    r"requests\.get|pickle\.loads", re.I
)
COMPLEX_RX = re.compile(
    r"with\s+[ab]\.lock|if\s+key\s+in\s+seen|len\(batch\)\s*<\s*api\.page_size",
    re.I,
)


def _as_output(findings: list[dict]) -> str:
    return json.dumps({
        "findings": [
            {
                "line": int(f["line"]),
                "category": str(f["category"]),
                "severity": str(f["severity"]),
                "rationale": str(f.get("message", f.get("rationale", "evidence"))),
            }
            for f in findings
        ]
    }, ensure_ascii=False)


def simple_route(case: dict) -> tuple[str, float]:
    """1×: one narrow deterministic call, no security specialist."""
    t0 = time.perf_counter()
    code = case["input"]["code"]
    ex = execute_tool("run_linter", {"code": code, "profile": "basic"})
    findings = refine_findings(code, ex.result.get("findings", []))
    findings = [f for f in findings if f["category"] not in COMPLEX_ONLY_CATEGORIES]
    return _as_output(findings), (time.perf_counter() - t0) * 1000


def standard_route(case: dict, out_root="runs/router/standard-chain") -> tuple[str, float]:
    """3×: the gated fixed chain."""
    chain = GatedChain(mode="gated", out_root=out_root)
    result = chain.run(case, inject_controlled_faults=False)
    return result["output"], result["latency_ms"]


def _panel_output(case: dict, project_root: Path) -> str:
    artifacts = [
        panel_review(project_root=project_root, case=case, role=r)
        for r in ["correctness", "security", "robustness"]
    ]
    findings = []
    for a in artifacts:
        for issue in a.defects:
            marker = "Missing verified "
            category = issue.observation.split(marker,1)[1].split(" defect",1)[0]
            line = int(issue.location.split("line ",1)[1].split()[0].strip(",:"))
            severity = (
                "critical" if issue.severity == "blocking"
                else "high" if issue.severity == "major"
                else "low"
            )
            findings.append({
                "line": line, "category": category, "severity": severity,
                "rationale": issue.observation,
            })
    return _as_output(findings)


def complex_route(case: dict, project_root: Path) -> tuple[str, float]:
    """10×: three-rubric panel."""
    t0 = time.perf_counter()
    out = _panel_output(case, project_root)
    return out, (time.perf_counter() - t0) * 1000


def other_route(case: dict, project_root: Path) -> tuple[str, float]:
    """12× proxy: most capable path plus explicit fallback overhead."""
    out, ms = complex_route(case, project_root)
    return out, ms


RELATIVE_COST = {"simple": 1.0, "standard": 3.0, "complex": 10.0, "other": 12.0}
GLOBAL_THRESHOLD = 0.80
PER_ROUTE_THRESHOLD = {
    # False-simple is dangerous because it can silently omit security/complex work.
    "simple": 0.85,
    # Under-routing a cross-step concurrency defect is more costly than a false
    # positive complex escalation, so entering complex is intentionally generous.
    "complex": 0.72,
    "standard": 0.80,
    "other": 0.0,
}


class OfflineRouter:
    def decide(self, case: dict) -> RouteDecision:
        code = case["input"]["code"]
        lines = len(code.splitlines())

        if COMPLEX_RX.search(code):
            return RouteDecision(
                route="complex", confidence=0.94,
                rationale="Cross-step concurrency/control-flow cue needs the panel."
            )
        if SECURITY_RX.search(code):
            return RouteDecision(
                route="standard", confidence=0.91,
                rationale="Security cue requires the gated standard path."
            )

        # Very small snippets with no specialist cue are cheap-path candidates.
        if lines <= 4:
            return RouteDecision(
                route="simple", confidence=0.90,
                rationale="Small local defect surface with no specialist cue."
            )

        # Ambiguous medium-sized cases deliberately expose calibration/fallback.
        return RouteDecision(
            route="standard", confidence=0.76,
            rationale="General defect signal is present but route confidence is low."
        )

    def apply_threshold(self, d: RouteDecision) -> RouteDecision:
        threshold = max(GLOBAL_THRESHOLD, PER_ROUTE_THRESHOLD.get(d.route, GLOBAL_THRESHOLD))
        # complex uses its asymmetric lower threshold, overriding global.
        if d.route == "complex":
            threshold = PER_ROUTE_THRESHOLD["complex"]
        if d.confidence < threshold:
            return RouteDecision(
                route="other",
                confidence=d.confidence,
                rationale=(
                    f"{d.rationale} Confidence {d.confidence:.2f} is below "
                    f"the {threshold:.2f} threshold; use explicit fallback."
                ),
            )
        return d


def execute_route(route: str, case: dict, project_root: Path):
    if route == "simple":
        return simple_route(case)
    if route == "standard":
        return standard_route(case)
    if route == "complex":
        return complex_route(case, project_root)
    if route == "other":
        return other_route(case, project_root)
    raise ValueError(route)
