"""Four fixed transformations for the Track A gated chain.

No stage name contains "and"; each stage owns one transformation.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Iterable

from agents.evidence_refiner import refine_findings
from agents.tools import execute_tool
from agents.workflow.schemas import (
    CandidateFinding, ParseInput, ParsedSource, RankedReview,
    ReviewArtifact, RiskArea, RiskAreas, SourceLine,
)

SECURITY_CUES = [
    r"SELECT", r"TOKEN\s*=", r"BASE\s*/", r"current_user",
    r"tenant_id", r"verify\s*=\s*False", r"requests\.get", r"pickle\.loads",
]
ROBUSTNESS_CUES = [
    r"global counter", r"while True", r"time\.sleep", r"\.exists\(",
    r"with [ab]\.lock", r"if key in seen", r"len\(batch\)",
]
CORRECTNESS_CUES = [
    r"range\(", r"=\s*\[\]", r"print\(", r"/\s*[a-zA-Z_]",
    r"except\s*:", r"datetime\.now", r"float\(", r"query_orders\(",
    r"del\s+",
]

# Deliberately reserved for the more expensive route. A fixed four-stage
# chain is not allowed to pretend it performs dynamic decomposition.
COMPLEX_ONLY_CATEGORIES = {
    "deadlock", "non_atomic_check_set", "pagination_loss"
}

# Controlled risk-stage faults used only in the ungated-vs-gated experiment.
CONTROLLED_RISK_OMISSIONS = {
    "item-005": "security",
    "item-013": "robustness",
    "item-022": "security",
    "item-024": "robustness",
}


def parse_source(inp: ParseInput) -> ParsedSource:
    lines = inp.code.splitlines()
    return ParsedSource(
        file_name=inp.file_name,
        line_count=len(lines),
        lines=[SourceLine(number=i, text=line) for i, line in enumerate(lines, 1)],
        source_sha256=hashlib.sha256(inp.code.encode("utf-8")).hexdigest(),
    )


def _cue_lines(code: str, patterns: Iterable[str]) -> list[int]:
    out: list[int] = []
    for i, line in enumerate(code.splitlines(), 1):
        if any(re.search(rx, line, re.I) for rx in patterns):
            out.append(i)
    return sorted(set(out))


def identify_risk_areas(
    parsed: ParsedSource, *, case_id: str | None = None,
    inject_controlled_faults: bool = False,
) -> RiskAreas:
    code = "\n".join(x.text for x in parsed.lines)
    areas: list[RiskArea] = []

    checks = [
        ("correctness", CORRECTNESS_CUES),
        ("security", SECURITY_CUES),
        ("robustness", ROBUSTNESS_CUES),
    ]
    for kind, patterns in checks:
        lines = _cue_lines(code, patterns)
        if lines:
            areas.append(RiskArea(
                id=f"area-{kind}",
                kind=kind,
                cue_lines=lines,
                rationale=f"Static cues indicate {kind} review is relevant.",
            ))

    # If no specialized cue fires, correctness is the conservative default.
    if not areas:
        areas.append(RiskArea(
            id="area-correctness",
            kind="correctness",
            cue_lines=[1],
            rationale="No specialist cue fired; use the correctness path.",
        ))

    if inject_controlled_faults and case_id in CONTROLLED_RISK_OMISSIONS:
        omitted = CONTROLLED_RISK_OMISSIONS[case_id]
        areas = [a for a in areas if a.kind != omitted]
        if not areas:
            # The artifact remains well-formed and plausible-looking: exactly the
            # silent-late condition the semantic gate must catch.
            areas = [RiskArea(
                id="area-correctness",
                kind="correctness",
                cue_lines=[1],
                rationale="Controlled plausible-but-incomplete risk classification.",
            )]

    return RiskAreas(source_sha256=parsed.source_sha256, areas=areas)


def review_areas(parsed: ParsedSource, risks: RiskAreas) -> ReviewArtifact:
    code = "\n".join(x.text for x in parsed.lines)
    findings: list[dict] = []
    reviewed: list[str] = []

    kinds = {a.kind for a in risks.areas}
    for area in risks.areas:
        reviewed.append(area.id)

    if "broad" in kinds:
        ex = execute_tool("run_linter", {"code": code, "profile": "all"})
        findings.extend(refine_findings(code, ex.result.get("findings", [])))
    else:
        if "security" in kinds:
            ex = execute_tool("run_linter", {"code": code, "profile": "security"})
            findings.extend(refine_findings(code, ex.result.get("findings", [])))
        if kinds & {"correctness", "robustness"}:
            ex = execute_tool("run_linter", {"code": code, "profile": "basic"})
            findings.extend(refine_findings(code, ex.result.get("findings", [])))

    # Keep this standard chain intentionally simpler than the Module 4 planner /
    # Module 5 panel. These multi-step categories belong to the complex route.
    findings = [
        f for f in findings if f.get("category") not in COMPLEX_ONLY_CATEGORIES
    ]

    # Deterministic dedupe.
    dedup: dict[tuple[int, str], dict] = {}
    for f in findings:
        dedup[(int(f["line"]), str(f["category"]))] = f

    typed = [
        CandidateFinding(
            line=int(f["line"]),
            category=str(f["category"]),
            severity=str(f["severity"]),
            rationale=str(f.get("message", "verified deterministic evidence")),
            source_area=(
                "security" if f["category"] in {
                    "sql_injection","hardcoded_secret","path_traversal","authz_bypass",
                    "cache_key_scope","tls_verification_disabled","ssrf",
                    "unsafe_deserialization"
                } else "robustness"
            ),
        )
        for f in dedup.values()
    ]
    return ReviewArtifact(
        source_sha256=parsed.source_sha256,
        reviewed_area_ids=reviewed,
        findings=typed,
        status="complete",
        note="Standard fixed chain; complex decomposition categories route elsewhere.",
    )


def rank_findings(review: ReviewArtifact, *, missing: list[str] | None = None) -> RankedReview:
    rank = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    ordered = sorted(
        review.findings,
        key=lambda f: (-rank.get(f.severity, 0), f.line, f.category),
    )
    out = [
        {
            "line": f.line,
            "category": f.category,
            "severity": f.severity,
            "rationale": f.rationale,
        }
        for f in ordered
    ]
    gaps = list(missing or [])
    return RankedReview(
        findings=out,
        status="partial" if gaps else "complete",
        confidence_label="degraded" if gaps else "high",
        missing=gaps,
    )
