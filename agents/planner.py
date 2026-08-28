"""Module 4 planning engine.

Controls implemented:
- structured plans and dependency validation before execution;
- at most two invalid-plan revisions before abandoning planning;
- per-step success criteria;
- bounded typed artifacts instead of raw-output accumulation;
- successful artifacts preserved across replans;
- total-step and replan bounds across the whole run;
- configurable two-strikes escalation;
- dependent-step dropping and explicit partial synthesis.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from agents.plan_schema import Plan, Step, StepArtifact
from agents.plan_validator import (
    ValidationConfig, dependent_closure, topological_order, validate_plan
)


@dataclass
class PlannerConfig:
    max_steps_per_plan: int = 6
    max_total_steps: int = 10
    max_replans: int = 2
    max_invalid_plan_revisions: int = 2
    failure_threshold: int = 2
    task_budget_tokens: int = 24000
    replan_strategy: Literal["preserving", "naive"] = "preserving"


@dataclass
class PlannerMetrics:
    initial_plan_valid: bool = False
    plan_validation_attempts: int = 0
    validation_violations: list[str] = field(default_factory=list)
    steps_executed: int = 0
    successful_steps: int = 0
    criterion_caught_failures: int = 0
    replans: int = 0
    escalations: int = 0
    abandoned_planning: bool = False
    duplicated_step_executions: int = 0
    side_effect_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cost_usd: float = 0.0
    model_latency_ms: float = 0.0
    tool_latency_ms: float = 0.0
    estimated_context_tokens: int = 0

    @property
    def cached_tokens(self) -> int:
        return self.cache_creation_input_tokens + self.cache_read_input_tokens


class PlanningBackend(Protocol):
    def create_plan(self, *, case: dict, objective: str, remaining_budget: int) -> tuple[Plan, Any]: ...
    def revise_invalid_plan(
        self, *, case: dict, objective: str, plan: Plan, violations: list[str],
        remaining_budget: int
    ) -> tuple[Plan, Any]: ...
    def execute_step(
        self, *, case: dict, objective: str, plan: Plan, step: Step,
        artifacts: list[StepArtifact], attempt: int, remaining_budget: int
    ) -> tuple[StepArtifact, Any]: ...
    def replan(
        self, *, case: dict, objective: str, plan: Plan,
        artifacts: list[StepArtifact], failed_step: StepArtifact,
        remaining_budget: int, strategy: str
    ) -> tuple[Plan, Any]: ...
    def synthesize(
        self, *, case: dict, objective: str, plan: Plan,
        artifacts: list[StepArtifact], missing: list[str], remaining_budget: int
    ) -> tuple[str, Any]: ...
    def fallback(self, *, case: dict, objective: str) -> tuple[str, Any]: ...


def _usage(metrics: PlannerMetrics, usage: Any) -> None:
    if usage is None:
        return
    for key in (
        "input_tokens", "output_tokens", "cache_creation_input_tokens",
        "cache_read_input_tokens", "cost_usd"
    ):
        value = getattr(usage, key, 0) or 0
        setattr(metrics, key, getattr(metrics, key) + value)
    metrics.model_latency_ms += float(getattr(usage, "latency_ms", 0) or 0)


def _estimate_tokens(value: Any) -> int:
    # Explicitly an offline estimate, never reported as Anthropic usage.
    return max(1, (len(json.dumps(value, ensure_ascii=False, default=str)) + 3) // 4)


class PlanningAgent:
    def __init__(
        self, backend: PlanningBackend, *,
        config: PlannerConfig | None = None,
        out_root: str | Path = "runs/planning"
    ) -> None:
        self.backend = backend
        self.config = config or PlannerConfig()
        self.out_root = Path(out_root)

    def _event(self, case_id: str, seq: int, name: str, payload: dict) -> int:
        folder = self.out_root / case_id
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{seq:02d}-{name}.json"
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
        return seq + 1

    def _remaining(self, metrics: PlannerMetrics) -> int:
        spent = (
            metrics.input_tokens + metrics.output_tokens +
            metrics.cache_creation_input_tokens + metrics.cache_read_input_tokens
        )
        # In offline mode these are zero; estimated units remain separate.
        return max(0, self.config.task_budget_tokens - int(spent))

    def run(self, case: dict, objective: str) -> dict:
        case_id = case["id"]
        cfg = self.config
        metrics = PlannerMetrics()
        seq = 1
        execution_history: list[str] = []
        ever_successful_steps: set[str] = set()
        failure_counts: dict[str, int] = {}
        artifacts: list[StepArtifact] = []
        missing: list[str] = []
        blocked: set[str] = set()

        # ---- plan + pre-execution validation ----
        plan, usage = self.backend.create_plan(
            case=case, objective=objective, remaining_budget=self._remaining(metrics)
        )
        _usage(metrics, usage)
        metrics.estimated_context_tokens += _estimate_tokens(plan.model_dump())
        seq = self._event(case_id, seq, "initial-plan", {
            "plan": plan.model_dump(),
            "remaining_task_budget": self._remaining(metrics),
        })

        vcfg = ValidationConfig(max_steps_per_plan=cfg.max_steps_per_plan)
        violations = validate_plan(plan, vcfg)
        metrics.initial_plan_valid = not violations
        metrics.plan_validation_attempts = 1
        metrics.validation_violations.extend(violations)
        seq = self._event(case_id, seq, "validation-1", {
            "valid": not violations, "violations": violations
        })

        revision = 0
        while violations and revision < cfg.max_invalid_plan_revisions:
            revision += 1
            plan, usage = self.backend.revise_invalid_plan(
                case=case, objective=objective, plan=plan,
                violations=violations,
                remaining_budget=self._remaining(metrics),
            )
            _usage(metrics, usage)
            metrics.estimated_context_tokens += _estimate_tokens({
                "plan": plan.model_dump(), "violations": violations
            })
            metrics.plan_validation_attempts += 1
            violations = validate_plan(plan, vcfg)
            metrics.validation_violations.extend(violations)
            seq = self._event(case_id, seq, f"plan-revision-{revision}", {
                "plan": plan.model_dump(),
                "valid": not violations,
                "violations": violations,
                "specific_feedback_was_returned": True,
            })

        if violations:
            metrics.abandoned_planning = True
            text, usage = self.backend.fallback(case=case, objective=objective)
            _usage(metrics, usage)
            seq = self._event(case_id, seq, "planning-abandoned", {
                "reason": "plan_invalid_after_two_revisions",
                "violations": violations,
                "fallback": "Lab 3.1 tool pipeline",
                "output": text,
            })
            return self._finish(
                case_id, seq, plan, artifacts, text, missing, blocked,
                failure_counts, execution_history, metrics
            )

        # ---- execution / replan loop ----
        while True:
            order = topological_order(plan)
            step_map = {s.id: s for s in plan.steps}
            successful_ids = {a.step_id for a in artifacts if a.status == "success"}
            restart_after_replan = False

            for step_id in order:
                if step_id in blocked or step_id in successful_ids:
                    continue
                step = step_map[step_id]

                if cfg.max_total_steps <= metrics.steps_executed:
                    missing.append(
                        f"Total-step budget {cfg.max_total_steps} exhausted before {step_id}"
                    )
                    blocked.add(step_id)
                    blocked |= dependent_closure(plan, step_id)
                    metrics.escalations += 1
                    break

                attempt = failure_counts.get(step_id, 0) + 1
                artifact, usage = self.backend.execute_step(
                    case=case, objective=objective, plan=plan, step=step,
                    artifacts=list(artifacts), attempt=attempt,
                    remaining_budget=self._remaining(metrics),
                )
                _usage(metrics, usage)
                metrics.steps_executed += 1
                metrics.estimated_context_tokens += _estimate_tokens({
                    "objective": objective,
                    "plan": plan.model_dump(),
                    "prior_artifacts": [a.model_dump() for a in artifacts],
                    "current_step": step.model_dump(),
                })
                if artifact.tool_name:
                    metrics.tool_latency_ms += float(
                        getattr(usage, "tool_latency_ms", 0) or 0
                    )

                # Count only re-execution of work that had ALREADY SUCCEEDED.
                # Retrying a failed step is a retry, not duplicated successful work.
                if step_id in ever_successful_steps:
                    metrics.duplicated_step_executions += 1
                execution_history.append(step_id)

                if getattr(usage, "side_effect_increment", 0):
                    metrics.side_effect_count += int(usage.side_effect_increment)

                if artifact.status == "success" and artifact.criterion_met:
                    metrics.successful_steps += 1
                    ever_successful_steps.add(step_id)
                    # Replace an older failed artifact for same step with latest success.
                    artifacts = [
                        a for a in artifacts
                        if not (a.step_id == artifact.step_id and a.status == "failed")
                    ]
                    artifacts.append(artifact)
                    seq = self._event(case_id, seq, f"step-{step_id}-attempt-{attempt}", {
                        "step": step.model_dump(),
                        "artifact": artifact.model_dump(),
                        "success_criterion_checked": True,
                        "remaining_task_budget": self._remaining(metrics),
                    })
                    successful_ids.add(step_id)
                    continue

                # A transport/tool-level success can still fail the criterion.
                if artifact.status != "failed" and not artifact.criterion_met:
                    metrics.criterion_caught_failures += 1
                    artifact.status = "failed"

                artifacts.append(artifact)
                failure_counts[step_id] = failure_counts.get(step_id, 0) + 1
                seq = self._event(case_id, seq, f"step-{step_id}-attempt-{attempt}", {
                    "step": step.model_dump(),
                    "artifact": artifact.model_dump(),
                    "success_criterion_checked": True,
                    "failure_count_for_step": failure_counts[step_id],
                })

                # Threshold is configurable for Lab 4.2 sweep; default=2.
                if failure_counts[step_id] >= cfg.failure_threshold:
                    metrics.escalations += 1
                    blocked.add(step_id)
                    blocked |= dependent_closure(plan, step_id)
                    gap = (
                        f"{step_id} failed {failure_counts[step_id]} time(s); "
                        f"dependent steps dropped: {sorted(dependent_closure(plan, step_id))}"
                    )
                    missing.append(gap)
                    seq = self._event(case_id, seq, f"escalation-{step_id}", {
                        "failed_step": step_id,
                        "failure_count": failure_counts[step_id],
                        "blocked_steps": sorted(dependent_closure(plan, step_id)),
                        "policy": f"escalate_after_{cfg.failure_threshold}",
                        "visibility_requirement": "final synthesis must state the gap",
                    })
                    break

                if metrics.replans >= cfg.max_replans:
                    metrics.escalations += 1
                    blocked.add(step_id)
                    blocked |= dependent_closure(plan, step_id)
                    missing.append(
                        f"{step_id} failed and replan cap {cfg.max_replans} was exhausted"
                    )
                    break

                # Central principle: successful work is passed unless this is the
                # intentionally naive ablation.
                if cfg.replan_strategy == "preserving":
                    replan_artifacts = [a for a in artifacts if a.status == "success"]
                else:
                    replan_artifacts = []
                    # The naive variant starts over, which deliberately creates
                    # duplicate execution and side-effect risk.
                    artifacts = [a for a in artifacts if a.status == "failed"]

                metrics.replans += 1
                replan, usage = self.backend.replan(
                    case=case, objective=objective, plan=plan,
                    artifacts=replan_artifacts, failed_step=artifact,
                    remaining_budget=self._remaining(metrics),
                    strategy=cfg.replan_strategy,
                )
                _usage(metrics, usage)
                metrics.estimated_context_tokens += _estimate_tokens({
                    "objective": objective,
                    "preserved_results": [a.model_dump() for a in replan_artifacts],
                    "failed_step": artifact.model_dump(),
                    "replan": replan.model_dump(),
                })

                replan_violations = validate_plan(replan, vcfg)
                metrics.validation_violations.extend(replan_violations)
                seq = self._event(case_id, seq, f"replan-{metrics.replans}", {
                    "strategy": cfg.replan_strategy,
                    "received_successful_results": [
                        a.model_dump() for a in replan_artifacts
                    ],
                    "failed_step": artifact.model_dump(),
                    "plan": replan.model_dump(),
                    "validation": {
                        "valid": not replan_violations,
                        "violations": replan_violations,
                    },
                })
                if replan_violations:
                    metrics.escalations += 1
                    missing.append(
                        f"Replan invalid after execution failure: {replan_violations}"
                    )
                    blocked.add(step_id)
                    blocked |= dependent_closure(plan, step_id)
                    break

                plan = replan
                restart_after_replan = True
                break

            if restart_after_replan:
                continue
            break

        # ---- explicit partial or complete synthesis ----
        text, usage = self.backend.synthesize(
            case=case, objective=objective, plan=plan,
            artifacts=[a for a in artifacts if a.status == "success"],
            missing=missing,
            remaining_budget=self._remaining(metrics),
        )
        _usage(metrics, usage)
        metrics.estimated_context_tokens += _estimate_tokens({
            "artifacts": [a.model_dump() for a in artifacts if a.status == "success"],
            "missing": missing,
        })
        seq = self._event(case_id, seq, "synthesis", {
            "output": text,
            "missing": missing,
            "explicitly_partial": bool(missing),
            "remaining_task_budget": self._remaining(metrics),
        })

        return self._finish(
            case_id, seq, plan, artifacts, text, missing, blocked,
            failure_counts, execution_history, metrics
        )

    def _finish(
        self, case_id: str, seq: int, plan: Plan, artifacts: list[StepArtifact],
        text: str, missing: list[str], blocked: set[str],
        failure_counts: dict[str, int], execution_history: list[str],
        metrics: PlannerMetrics
    ) -> dict:
        result = {
            "case_id": case_id,
            "output": text,
            "plan": plan.model_dump(),
            "artifacts": [a.model_dump() for a in artifacts],
            "missing": list(missing),
            "blocked_steps": sorted(blocked),
            "failure_counts": failure_counts,
            "execution_history": execution_history,
            "metrics": {
                **metrics.__dict__,
                "cached_tokens": metrics.cached_tokens,
            },
        }
        self._event(case_id, seq, "result", result)
        return result
