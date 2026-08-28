"""Programmatic gates for the fixed chain.

Gates are deterministic code, never model calls.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from agents.workflow.schemas import ParsedSource, RiskAreas, ReviewArtifact
from agents.workflow.stages import (
    CORRECTNESS_CUES, ROBUSTNESS_CUES, SECURITY_CUES, _cue_lines
)


@dataclass
class GateVerdict:
    gate: str
    passed: bool
    violations: list[str]
    fallback: str


def gate_parse_to_risk(code: str, parsed: ParsedSource) -> GateVerdict:
    errors: list[str] = []
    actual_lines = code.splitlines()

    # 1 schema is already enforced by Pydantic.
    # 2 required fields non-empty.
    if not parsed.file_name.strip() or not parsed.lines:
        errors.append("required_fields: file_name/lines must be non-empty")

    # 3 referential integrity.
    if [x.number for x in parsed.lines] != list(range(1, len(parsed.lines) + 1)):
        errors.append("referential_integrity: line numbers are not contiguous")

    # 4 range.
    if parsed.line_count < 1:
        errors.append("range: line_count must be positive")

    # 5 size.
    if parsed.line_count > 5000:
        errors.append("size_bound: source exceeds 5000-line chain limit")

    # 6 cross-field invariant.
    if parsed.line_count != len(parsed.lines):
        errors.append("cross_field: line_count != len(lines)")

    # 7 semantic plausibility.
    reconstructed = "\n".join(x.text for x in parsed.lines)
    if reconstructed != code:
        errors.append("semantic: parsed lines do not reconstruct original source")
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
    if parsed.source_sha256 != digest:
        errors.append("semantic: source hash does not match original code")

    return GateVerdict(
        gate="parse_to_risk",
        passed=not errors,
        violations=errors,
        fallback="retry_parse_with_specific_complaint",
    )


def gate_risk_to_review(code: str, parsed: ParsedSource, risks: RiskAreas) -> GateVerdict:
    errors: list[str] = []

    if not risks.areas:
        errors.append("required_fields: at least one risk area is required")
    if risks.source_sha256 != parsed.source_sha256:
        errors.append("cross_field: risk source hash differs from parsed source")
    valid_lines = set(range(1, parsed.line_count + 1))
    for area in risks.areas:
        if not set(area.cue_lines).issubset(valid_lines):
            errors.append(f"referential_integrity: {area.id} has invalid cue line")
        if len(area.cue_lines) > 200:
            errors.append(f"size_bound: {area.id} has too many cue lines")

    # Semantic plausibility: if unmistakable cues exist, a matching area must exist.
    present = {a.kind for a in risks.areas}
    cue_requirements = [
        ("security", _cue_lines(code, SECURITY_CUES)),
        ("robustness", _cue_lines(code, ROBUSTNESS_CUES)),
        ("correctness", _cue_lines(code, CORRECTNESS_CUES)),
    ]
    for kind, lines in cue_requirements:
        if lines and kind not in present and "broad" not in present:
            errors.append(
                f"semantic: source has {kind} cues at lines {lines} but route omitted {kind}"
            )

    return GateVerdict(
        gate="risk_to_review",
        passed=not errors,
        violations=errors,
        fallback="escalate_to_broad_all_profile",
    )


def gate_review_to_rank(parsed: ParsedSource, review: ReviewArtifact) -> GateVerdict:
    errors: list[str] = []
    if review.source_sha256 != parsed.source_sha256:
        errors.append("cross_field: review source hash mismatch")
    if not review.reviewed_area_ids:
        errors.append("required_fields: reviewed_area_ids is empty")
    if len(review.findings) > 50:
        errors.append("size_bound: more than 50 findings")
    for f in review.findings:
        if not 1 <= f.line <= parsed.line_count:
            errors.append(
                f"referential_integrity: finding {f.category} references line {f.line}"
            )
        if f.severity not in {"low", "medium", "high", "critical"}:
            errors.append(f"enum: unsupported severity {f.severity}")
        # Semantic plausibility: rationale must describe evidence, not be blank/style-only.
        if len(f.rationale.strip()) < 12:
            errors.append(f"semantic: rationale too weak for {f.category}")

    return GateVerdict(
        gate="review_to_rank",
        passed=not errors,
        violations=errors,
        fallback="degrade_explicitly_or_fail",
    )
