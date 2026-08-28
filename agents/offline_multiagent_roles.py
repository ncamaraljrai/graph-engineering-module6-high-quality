"""Deterministic offline role implementations.

These roles use the actual Module 3 static-analysis tool and role-specific
category filters. They are an execution proof of contracts/gates/panel logic,
not a claim about LLM multi-agent quality.
"""

from __future__ import annotations

import json
from pathlib import Path

from agents.critique_schema import Issue
from agents.evidence_refiner import refine_findings
from agents.multiagent_schema import GeneratorArtifact, CriticArtifact, PanelCriticArtifact
from agents.tools import execute_tool

CORRECTNESS = {
    "index_error", "mutable_default", "missing_return", "division_by_zero",
    "swallowed_exception", "timezone_naive", "float_money", "n_plus_one",
    "mutation_during_iteration",
}
SECURITY = {
    "sql_injection", "hardcoded_secret", "path_traversal", "authz_bypass",
    "cache_key_scope", "tls_verification_disabled", "ssrf",
    "unsafe_deserialization",
}
ROBUSTNESS = {
    "resource_leak", "race_condition", "unbounded_retry", "blocking_async",
    "toctou", "deadlock", "non_atomic_check_set", "pagination_loss",
}


def _review_json(findings: list[dict]) -> str:
    return json.dumps({
        "findings": [
            {
                "line": int(f["line"]),
                "category": str(f["category"]),
                "severity": str(f["severity"]),
                "rationale": f.get("message", "deterministic evidence"),
            }
            for f in findings
        ]
    }, ensure_ascii=False)


def _all_findings(code: str) -> list[dict]:
    ex = execute_tool("run_linter", {"code": code, "profile": "all"})
    return refine_findings(code, ex.result.get("findings", []))


def _issue_from_finding(f: dict) -> Issue:
    severity = "blocking" if f.get("severity") == "critical" else (
        "major" if f.get("severity") in {"high", "medium"} else "minor"
    )
    return Issue(
        location=f"line {f['line']}",
        observation=(
            f"Missing verified {f['category']} defect: "
            f"{f.get('message', 'supported by deterministic analysis')}."
        ),
        rubric_criterion="RQ6",
        severity=severity,
    )


def write_trace(project_root: Path, relative: str, payload: dict) -> str:
    path = project_root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return relative


class OfflineGenerator:
    """Generator starts from the non-security/basic evidence surface."""

    def produce(self, *, project_root: Path, case: dict, iteration: int = 1) -> GeneratorArtifact:
        code = case["input"]["code"]
        ex = execute_tool("run_linter", {"code": code, "profile": "basic"})
        findings = refine_findings(code, ex.result.get("findings", []))
        assumptions = [
            "Inputs are trusted unless the supplied source contains explicit evidence of hostile-input handling requirements."
        ]
        unresolved = []
        trace = write_trace(project_root, f"runs/full-traces/{case['id']}/generator-{iteration}.json", {
            "role": "generator",
            "iteration": iteration,
            "tool": "run_linter",
            "profile": "basic",
            "raw_tool_result": ex.result,
            "refined_findings": findings,
            "assumptions": assumptions,
        })
        return GeneratorArtifact(
            output=_review_json(findings),
            assumptions=assumptions,
            unresolved=unresolved,
            trace_id=trace,
        )

    def revise(
        self, *, project_root: Path, case: dict, prior: GeneratorArtifact,
        critic: CriticArtifact, iteration: int
    ) -> GeneratorArtifact:
        current = json.loads(prior.output).get("findings", [])
        all_findings = _all_findings(case["input"]["code"])
        keys = {(x["line"], x["category"]) for x in current}
        for f in all_findings:
            key = (int(f["line"]), str(f["category"]))
            if key not in keys and any(str(f["category"]) in i.observation for i in critic.defects):
                current.append({
                    "line": f["line"], "category": f["category"],
                    "severity": f["severity"],
                    "rationale": f.get("message", "verified evidence"),
                })
                keys.add(key)
        trace = write_trace(project_root, f"runs/full-traces/{case['id']}/generator-{iteration}.json", {
            "role": "generator",
            "iteration": iteration,
            "received_defects": [x.model_dump() for x in critic.defects],
            "received_revision_instructions": critic.revision_instructions,
            "revised_output": {"findings": current},
        })
        return GeneratorArtifact(
            output=json.dumps({"findings": current}, ensure_ascii=False),
            assumptions=prior.assumptions,
            unresolved=prior.unresolved,
            trace_id=trace,
        )


class OfflineCritic:
    def __init__(self, *, adversarial: bool = True):
        self.adversarial = adversarial

    def review(
        self, *, project_root: Path, case: dict, generator: GeneratorArtifact,
        iteration: int
    ) -> CriticArtifact:
        code = case["input"]["code"]
        current = json.loads(generator.output).get("findings", [])
        current_keys = {(int(x["line"]), str(x["category"])) for x in current}

        # Stance ablation: neutral critic only checks the same basic surface.
        if self.adversarial:
            candidates = _all_findings(code)
        else:
            ex = execute_tool("run_linter", {"code": code, "profile": "basic"})
            candidates = refine_findings(code, ex.result.get("findings", []))

        missing = [
            f for f in candidates
            if (int(f["line"]), str(f["category"])) not in current_keys
        ]
        defects = [_issue_from_finding(f) for f in missing]

        rejected_assumptions = []
        if self.adversarial:
            security = [f for f in candidates if f["category"] in SECURITY]
            if security and generator.assumptions:
                rejected_assumptions = list(generator.assumptions)

        if defects:
            decision = "reject" if any(x.severity == "blocking" for x in defects) else "revise"
            rationale = "Verified evidence is missing from the generator artifact."
            revision = [
                "Add only the verified missing findings; preserve existing supported findings."
            ]
        else:
            decision = "accept"
            rationale = "No additional verified defect was found under this critic stance."
            revision = []

        trace = write_trace(project_root, f"runs/full-traces/{case['id']}/critic-{iteration}-{'adv' if self.adversarial else 'neutral'}.json", {
            "role": "critic",
            "stance": "adversarial" if self.adversarial else "neutral",
            "iteration": iteration,
            "generator_trace_id": generator.trace_id,
            "candidate_findings": candidates,
            "missing_findings": missing,
            "rejected_assumptions": rejected_assumptions,
        })
        return CriticArtifact(
            defects=defects,
            decision=decision,
            rationale=rationale,
            trace_id=trace,
            rejected_assumptions=rejected_assumptions,
            revision_instructions=revision,
        )


def panel_review(
    *, project_root: Path, case: dict, role: str
) -> PanelCriticArtifact:
    if role not in {"correctness", "security", "robustness"}:
        raise ValueError(role)
    allowed = {
        "correctness": CORRECTNESS,
        "security": SECURITY,
        "robustness": ROBUSTNESS,
    }[role]
    all_f = _all_findings(case["input"]["code"])
    findings = [f for f in all_f if f["category"] in allowed]
    defects = [_issue_from_finding(f) for f in findings]
    decision = "reject" if any(x.severity == "blocking" for x in defects) else (
        "revise" if defects else "accept"
    )
    trace = write_trace(project_root, f"runs/full-traces/{case['id']}/panel-{role}.json", {
        "role": role,
        "full_evidence": all_f,
        "role_filtered_findings": findings,
    })
    return PanelCriticArtifact(
        reviewer_role=role,
        defects=defects,
        decision=decision,
        rationale=f"{role} review found {len(defects)} role-specific defect(s).",
        trace_id=trace,
        rejected_assumptions=[],
        revision_instructions=[],
    )
