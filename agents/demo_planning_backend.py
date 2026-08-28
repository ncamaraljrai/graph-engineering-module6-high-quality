"""Offline deterministic planning backend.

It executes the real Module 3 linter and a deterministic evidence-confirmation
stage. It is not a language-model planning benchmark. Controlled plan defects
and tool failures are injected only to exercise the harness and produce
inspectable artifacts.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from agents.confirm import confirm
from agents.evidence_refiner import refine_findings
from agents.plan_schema import Plan, Step, StepArtifact
from agents.tools import execute_tool, ToolError


@dataclass
class DemoUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    tool_latency_ms: float = 0.0
    side_effect_increment: int = 0


def _correct_plan(objective: str) -> Plan:
    return Plan(
        objective=objective,
        steps=[
            Step(
                id="s0",
                description="Identify the code's risk surface before selecting evidence.",
                tool=None,
                depends_on=[],
                requires=["code"],
                produces="risk_scope",
                success_criterion="risk_scope names at least one concrete review focus",
            ),
            Step(
                id="s1",
                description="Run deterministic static analysis for candidate defects.",
                tool="run_linter",
                depends_on=["s0"],
                requires=["code", "risk_scope"],
                produces="lint_findings",
                success_criterion="linter result is confirmed and has a findings array",
            ),
            Step(
                id="s2",
                description="Validate relevance, line location, and duplicate evidence.",
                tool=None,
                depends_on=["s1"],
                requires=["code", "lint_findings"],
                produces="verified_findings",
                success_criterion="all retained findings cite valid lines and pass relevance checks",
            ),
            Step(
                id="s3",
                description="Produce the final machine-readable code review.",
                tool=None,
                depends_on=["s2"],
                requires=["verified_findings"],
                produces="review_json",
                success_criterion="output parses as JSON with a findings array",
            ),
        ],
        completion_criterion=(
            "review_json parses as JSON and contains only verified defects "
            "supported by the supplied code"
        ),
    )


class DemoPlanningBackend:
    """`failure_policy` maps case ids to none/transient/persistent/first-only."""

    def __init__(self, *, inject_invalid_initial: bool = True, failure_policy=None):
        self.inject_invalid_initial = inject_invalid_initial
        self.failure_policy = dict(failure_policy or {})
        self.tool_attempts: dict[str, int] = {}

    def create_plan(self, *, case, objective, remaining_budget):
        p = _correct_plan(objective)
        if not self.inject_invalid_initial:
            return p, DemoUsage()

        # Five deterministic invalid first attempts => 80% first-attempt validity.
        suffix = int(case["id"].split("-")[-1])
        if suffix == 5:
            p.steps[1].tool = "query_magic_database"
        elif suffix == 10:
            p.steps[2].depends_on = ["missing-step"]
        elif suffix == 15:
            # Exceeds bound with three redundant no-op steps.
            for j in range(4, 7):
                p.steps.append(Step(
                    id=f"s{j}", description="Redundant planning step", tool=None,
                    depends_on=["s3"], requires=["review_json"],
                    produces=f"redundant_{j}",
                    success_criterion="redundant artifact exists",
                ))
        elif suffix == 20:
            p.steps[0].depends_on = ["s2"]  # cycle + forward dependency
        elif suffix == 25:
            p.steps[1].depends_on = ["s2"]  # forward dependency + cycle
        return p, DemoUsage()

    def revise_invalid_plan(
        self, *, case, objective, plan, violations, remaining_budget
    ):
        # The specific violations were supplied; return a corrected plan.
        return _correct_plan(objective), DemoUsage()

    def _risk_scope(self, code: str) -> str:
        focuses = []
        checks = [
            ("concurrency", r"lock|global |seen|counter"),
            ("security", r"requests|pickle|verify=False|BASE\s*/"),
            ("control-flow", r"while True|break|except|range\("),
            ("data-integrity", r"float|cache|tenant|write_text"),
        ]
        for label, rx in checks:
            if re.search(rx, code):
                focuses.append(label)
        return ", ".join(focuses or ["correctness"])

    def _should_fail_linter(self, case_id: str, attempt: int) -> bool:
        mode = self.failure_policy.get(case_id, "none")
        if mode in {"first-only", "transient"}:
            return attempt == 1
        if mode == "persistent":
            return True
        return False

    def execute_step(
        self, *, case, objective, plan, step, artifacts, attempt, remaining_budget
    ):
        code = case["input"]["code"]
        cid = case["id"]

        if step.id == "s0":
            value = self._risk_scope(code)
            art = StepArtifact(
                step_id="s0", status="success", produced_name="risk_scope",
                produced_value=value, summary=f"Risk scope: {value}",
                success_criterion=step.success_criterion, criterion_met=bool(value),
                tool_name=None, attempt=attempt,
            )
            # Counter models a dry-run side effect so duplicate work is visible.
            return art, DemoUsage(side_effect_increment=1)

        if step.id == "s1":
            tool_attempt = self.tool_attempts.get(cid, 0) + 1
            self.tool_attempts[cid] = tool_attempt
            if self._should_fail_linter(cid, tool_attempt):
                art = StepArtifact(
                    step_id="s1", status="failed", produced_name="lint_findings",
                    produced_value=json.dumps({
                        "error": "rate_limit",
                        "message": "controlled failure injection"
                    }),
                    summary="Static-analysis tool was unavailable.",
                    success_criterion=step.success_criterion, criterion_met=False,
                    tool_name="run_linter", attempt=tool_attempt,
                )
                return art, DemoUsage()

            ex = execute_tool("run_linter", {"code": code, "profile": "all"})
            c = confirm("run_linter", ex.result)
            met = bool(c.accepted and isinstance(ex.result.get("findings"), list))
            art = StepArtifact(
                step_id="s1",
                status="success" if met else "failed",
                produced_name="lint_findings",
                produced_value=json.dumps(ex.result, ensure_ascii=False),
                summary=(
                    f"Static analysis returned {len(ex.result.get('findings', []))} "
                    "candidate finding(s)."
                ),
                success_criterion=step.success_criterion,
                criterion_met=met,
                tool_name="run_linter",
                attempt=tool_attempt,
            )
            return art, DemoUsage(tool_latency_ms=ex.latency_ms)

        if step.id == "s2":
            source = next(
                (a for a in reversed(artifacts)
                 if a.step_id == "s1" and a.status == "success"), None
            )
            if source is None:
                art = StepArtifact(
                    step_id="s2", status="failed",
                    produced_name="verified_findings", produced_value="[]",
                    summary="No confirmed linter artifact was available.",
                    success_criterion=step.success_criterion,
                    criterion_met=False, attempt=attempt,
                )
                return art, DemoUsage()
            raw = json.loads(source.produced_value)
            refined = refine_findings(code, raw.get("findings", []))
            valid_lines = all(
                1 <= int(x.get("line", 0)) <= len(code.splitlines()) for x in refined
            )
            art = StepArtifact(
                step_id="s2", status="success" if valid_lines else "failed",
                produced_name="verified_findings",
                produced_value=json.dumps(refined, ensure_ascii=False),
                summary=f"Confirmed {len(refined)} finding(s) after evidence checks.",
                success_criterion=step.success_criterion,
                criterion_met=valid_lines,
                attempt=attempt,
            )
            return art, DemoUsage()

        if step.id == "s3":
            verified = next(
                (a for a in reversed(artifacts)
                 if a.step_id == "s2" and a.status == "success"), None
            )
            if verified is None:
                art = StepArtifact(
                    step_id="s3", status="failed", produced_name="review_json",
                    produced_value='{"findings":[]}', summary="No verified findings.",
                    success_criterion=step.success_criterion,
                    criterion_met=False, attempt=attempt,
                )
                return art, DemoUsage()
            findings = json.loads(verified.produced_value)
            review = {
                "findings": [
                    {
                        "line": f["line"],
                        "category": f["category"],
                        "severity": f["severity"],
                        "rationale": f.get("message", "Verified deterministic evidence."),
                    }
                    for f in findings
                ]
            }
            value = json.dumps(review, ensure_ascii=False)
            try:
                met = isinstance(json.loads(value).get("findings"), list)
            except Exception:
                met = False
            art = StepArtifact(
                step_id="s3", status="success" if met else "failed",
                produced_name="review_json", produced_value=value,
                summary="Built final structured review.",
                success_criterion=step.success_criterion,
                criterion_met=met, attempt=attempt,
            )
            return art, DemoUsage()

        return StepArtifact(
            step_id=step.id, status="failed", produced_name=step.produces,
            produced_value="", summary="Unknown demo step.",
            success_criterion=step.success_criterion, criterion_met=False,
            attempt=attempt,
        ), DemoUsage()

    def replan(
        self, *, case, objective, plan, artifacts, failed_step,
        remaining_budget, strategy
    ):
        # Both plans have the same shape; the decisive difference is whether the
        # harness preserved successful artifacts and therefore skips completed work.
        return _correct_plan(objective), DemoUsage()

    def synthesize(
        self, *, case, objective, plan, artifacts, missing, remaining_budget
    ):
        review = next(
            (a for a in reversed(artifacts)
             if a.step_id == "s3" and a.status == "success"), None
        )
        if review and not missing:
            return review.produced_value, DemoUsage()

        # Escalation must be visible and must not assert anything that depended
        # on the failed step.
        partial = {
            "findings": [],
            "incomplete": True,
            "missing": missing or ["review could not be completed"],
            "next_action": (
                "Restore the failed evidence step or send this item for human review."
            ),
        }
        return json.dumps(partial, ensure_ascii=False), DemoUsage()

    def fallback(self, *, case, objective):
        # Lab 3.1 tool-pipeline fallback: real linter + evidence refinement.
        ex = execute_tool("run_linter", {
            "code": case["input"]["code"], "profile": "all"
        })
        findings = refine_findings(
            case["input"]["code"], ex.result.get("findings", [])
        )
        review = {
            "findings": [
                {
                    "line": f["line"], "category": f["category"],
                    "severity": f["severity"],
                    "rationale": f.get("message", "confirmed evidence"),
                }
                for f in findings
            ]
        }
        return json.dumps(review), DemoUsage(tool_latency_ms=ex.latency_ms)
