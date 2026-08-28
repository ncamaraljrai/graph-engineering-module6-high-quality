"""Production-shaped reflection loop for Track A code review.

The evaluator receives exactly:
  1. immutable task statement,
  2. immutable rubric,
  3. current draft.

No conversation history and no generator reasoning are included in control
mode. Every accepted draft is scored, every revision is re-gated, and the best
draft is returned rather than blindly returning the last one.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from agents.critique_schema import Critique
from agents.gates import check, regression_check
from evals.score import score_item

@dataclass
class CallUsage:
    label: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0

    @classmethod
    def from_usage(cls, label: str, usage: Any) -> "CallUsage":
        return cls(
            label=label,
            input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
            cache_creation_input_tokens=int(
                getattr(usage, "cache_creation_input_tokens", 0) or 0
            ),
            cache_read_input_tokens=int(
                getattr(usage, "cache_read_input_tokens", 0) or 0
            ),
            cost_usd=float(getattr(usage, "cost_usd", 0.0) or 0.0),
            latency_ms=float(getattr(usage, "latency_ms", 0.0) or 0.0),
        )

class Backend(Protocol):
    def generate(self, task_statement: str, task_input: str) -> tuple[str, Any]: ...
    def mechanical_retry(
        self, task_statement: str, task_input: str, draft: str, errors: list[str]
    ) -> tuple[str, Any]: ...
    def evaluate(
        self,
        task_statement: str,
        rubric: str,
        draft: str,
        *,
        mode: str = "control",
        generator_restatement: str | None = None,
        generator_approach: str | None = None,
    ) -> tuple[Critique, Any]: ...
    def revise(
        self,
        task_statement: str,
        draft: str,
        critique: Critique,
        *,
        change_nothing_else: bool = True,
        mode: str = "control",
    ) -> tuple[str, Any]: ...

@dataclass
class ReflectionResult:
    case_id: str
    best_draft: str
    best_score: float
    best_iteration: int
    returned_iteration: int
    final_draft: str
    final_score: float
    termination_reason: str
    reflection_iterations: int
    mechanical_retries: int
    gate_checks: int
    gate_failures: int
    non_monotonic: bool
    per_iteration_scores: list[float]
    usages: list[CallUsage] = field(default_factory=list)

    @property
    def total_cost_usd(self) -> float:
        return sum(x.cost_usd for x in self.usages)

    @property
    def input_tokens(self) -> int:
        return sum(x.input_tokens for x in self.usages)

    @property
    def output_tokens(self) -> int:
        return sum(x.output_tokens for x in self.usages)

    @property
    def cached_tokens(self) -> int:
        return sum(
            x.cache_creation_input_tokens + x.cache_read_input_tokens
            for x in self.usages
        )

def _score(expected: dict, draft: str) -> float:
    return float(score_item(expected, draft)["score"])

def _write_artifact(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

def reflect(
    *,
    case: dict,
    task_statement: str,
    rubric: str,
    backend: Backend,
    out_dir: Path,
    max_iterations: int = 3,
    mechanical_retry_cap: int = 2,
    mode: str = "control",
    return_best: bool = True,
    change_nothing_else: bool = True,
    adversarial_critic: bool = False,
) -> ReflectionResult:
    case_id = case["id"]
    task_input = case["input"]["code"]
    expected = case["expected"]
    usages: list[CallUsage] = []
    gate_failures = 0
    gate_checks = 0
    mechanical_retries = 0

    draft, usage = backend.generate(task_statement, task_input)
    usages.append(CallUsage.from_usage("generate", usage))

    # Mechanical retries are separate from the reflection iteration budget.
    while True:
        gate_checks += 1
        gate_errors = check(task_input, draft)
        if not gate_errors:
            break
        gate_failures += 1
        if mechanical_retries >= mechanical_retry_cap:
            break
        mechanical_retries += 1
        draft, usage = backend.mechanical_retry(
            task_statement, task_input, draft, gate_errors
        )
        usages.append(CallUsage.from_usage("mechanical_retry", usage))

    current_score = _score(expected, draft)
    best_draft = draft
    best_score = current_score
    best_iteration = 0
    scores = [current_score]
    previous_gate = list(gate_errors)
    termination_reason = "cap"
    final_iteration = 0

    # Demo/injection backends may expose a generator restatement/approach.
    generator_restatement = getattr(backend, "generator_restatement", None)
    generator_approach = getattr(backend, "generator_approach", None)

    for iteration in range(1, max_iterations + 1):
        final_iteration = iteration
        critique, usage = backend.evaluate(
            task_statement,
            rubric,
            draft,
            mode=("all-controls" if adversarial_critic else mode),
            generator_restatement=generator_restatement,
            generator_approach=generator_approach,
        )
        usages.append(CallUsage.from_usage("evaluate", usage))

        stop = "continue"
        if critique.satisfactory:
            termination_reason = f"satisfaction-at-{iteration}"
            stop = termination_reason

        artifact = {
            "case_id": case_id,
            "iteration": iteration,
            "draft": draft,
            "gate_result": {
                "passed": not gate_errors,
                "violations": gate_errors,
                "new_regressions_vs_previous": regression_check(previous_gate, gate_errors),
            },
            "critique": critique.model_dump(),
            "score": current_score,
            "stopping_decision": stop,
            "usage_so_far": [asdict(x) for x in usages],
        }
        _write_artifact(out_dir / case_id / f"iter-{iteration}.json", artifact)

        if critique.satisfactory:
            break

        if iteration == max_iterations:
            termination_reason = "cap"
            break

        revised, usage = backend.revise(
            task_statement,
            draft,
            critique,
            change_nothing_else=change_nothing_else,
            mode=mode,
        )
        usages.append(CallUsage.from_usage("revise", usage))

        # Every revision is re-gated. This is the regression control.
        gate_checks += 1
        new_gate = check(task_input, revised)
        if new_gate:
            gate_failures += 1
            if mechanical_retries < mechanical_retry_cap:
                mechanical_retries += 1
                revised, retry_usage = backend.mechanical_retry(
                    task_statement, task_input, revised, new_gate
                )
                usages.append(CallUsage.from_usage("mechanical_retry", retry_usage))
                gate_checks += 1
                new_gate = check(task_input, revised)
                if new_gate:
                    gate_failures += 1

        previous_gate = list(gate_errors)
        gate_errors = list(new_gate)
        draft = revised
        current_score = _score(expected, draft)
        scores.append(current_score)

        if current_score > best_score:
            best_score = current_score
            best_draft = draft
            best_iteration = iteration

    final_draft = draft
    final_score = current_score
    non_monotonic = any(
        scores[i] < max(scores[:i]) for i in range(1, len(scores))
    )

    if return_best:
        returned = best_draft
        returned_iteration = best_iteration
    else:
        returned = final_draft
        returned_iteration = final_iteration

    result = ReflectionResult(
        case_id=case_id,
        best_draft=best_draft,
        best_score=best_score,
        best_iteration=best_iteration,
        returned_iteration=returned_iteration,
        final_draft=final_draft,
        final_score=final_score,
        termination_reason=termination_reason,
        reflection_iterations=final_iteration,
        mechanical_retries=mechanical_retries,
        gate_checks=gate_checks,
        gate_failures=gate_failures,
        non_monotonic=non_monotonic,
        per_iteration_scores=scores,
        usages=usages,
    )
    _write_artifact(
        out_dir / case_id / "result.json",
        {
            **asdict(result),
            "total_cost_usd": result.total_cost_usd,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cached_tokens": result.cached_tokens,
        },
    )
    return result
