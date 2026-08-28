"""Gated/ungated fixed chain runner with full gate traces."""

from __future__ import annotations

import json
import time
from pathlib import Path

from agents.workflow.gates import (
    gate_parse_to_risk, gate_risk_to_review, gate_review_to_rank
)
from agents.workflow.schemas import ParseInput, RiskArea, RiskAreas
from agents.workflow.stages import (
    identify_risk_areas, parse_source, rank_findings, review_areas
)


class GatedChain:
    def __init__(self, *, mode: str, out_root: str | Path):
        if mode not in {"gated", "ungated"}:
            raise ValueError("mode must be gated or ungated")
        self.mode = mode
        self.out_root = Path(out_root)

    def run(self, case: dict, *, inject_controlled_faults: bool = False) -> dict:
        item = self.out_root / self.mode / case["id"]
        item.mkdir(parents=True, exist_ok=True)
        code = case["input"]["code"]
        trace: list[dict] = []
        fallbacks = 0
        explicit_failed = False

        t0 = time.perf_counter()
        parsed = parse_source(ParseInput(
            file_name=case["input"]["file_name"], code=code
        ))
        v1 = gate_parse_to_risk(code, parsed)
        trace.append({"stage": "parse_source", "output": parsed.model_dump(),
                      "gate": v1.__dict__})
        if self.mode == "gated" and not v1.passed:
            # Fallback strategy 1: one deterministic retry after specific complaint.
            parsed = parse_source(ParseInput(
                file_name=case["input"]["file_name"], code=code
            ))
            fallbacks += 1
            v1b = gate_parse_to_risk(code, parsed)
            trace.append({"fallback": "retry_parse_with_specific_complaint",
                          "complaint": v1.violations, "gate_after_retry": v1b.__dict__})
            if not v1b.passed:
                explicit_failed = True

        risks = identify_risk_areas(
            parsed, case_id=case["id"],
            inject_controlled_faults=inject_controlled_faults,
        )
        v2 = gate_risk_to_review(code, parsed, risks)
        trace.append({"stage": "identify_risk_areas", "output": risks.model_dump(),
                      "gate": v2.__dict__})

        if self.mode == "gated" and not v2.passed:
            # Fallback strategy 2: escalate only this item to the broad-capability
            # evidence stage, rather than retrying the same classification.
            risks = RiskAreas(
                source_sha256=parsed.source_sha256,
                areas=[RiskArea(
                    id="area-broad",
                    kind="broad",
                    cue_lines=list(range(1, min(parsed.line_count, 30) + 1)),
                    rationale="Gate escalation: broad evidence scan.",
                )],
            )
            fallbacks += 1
            trace.append({
                "fallback": "escalate_to_broad_all_profile",
                "complaint": v2.violations,
                "replacement_risks": risks.model_dump(),
            })

        if explicit_failed:
            output = json.dumps({
                "findings": [], "status": "failed",
                "missing": ["parse stage remained invalid after retry"]
            })
            result = {
                "case_id": case["id"], "mode": self.mode, "output": output,
                "gate_would_fire": True, "fallbacks": fallbacks,
                "explicit_failed": True, "latency_ms": (time.perf_counter()-t0)*1000,
                "trace": trace,
            }
            (item / "trace.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            return result

        review = review_areas(parsed, risks)
        v3 = gate_review_to_rank(parsed, review)
        trace.append({"stage": "review_areas", "output": review.model_dump(),
                      "gate": v3.__dict__})

        missing: list[str] = []
        if self.mode == "gated" and not v3.passed:
            fallbacks += 1
            missing.extend(v3.violations)

        ranked = rank_findings(review, missing=missing)
        output = json.dumps({"findings": ranked.findings}, ensure_ascii=False)
        gate_would_fire = any(not x.get("gate", {}).get("passed", True)
                              for x in trace if "gate" in x)
        result = {
            "case_id": case["id"],
            "mode": self.mode,
            "output": output,
            "ranked": ranked.model_dump(),
            "gate_would_fire": gate_would_fire,
            "fallbacks": fallbacks,
            "explicit_failed": False,
            "confident_output": ranked.confidence_label == "high",
            "latency_ms": (time.perf_counter()-t0)*1000,
            "trace": trace,
        }
        (item / "trace.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return result
