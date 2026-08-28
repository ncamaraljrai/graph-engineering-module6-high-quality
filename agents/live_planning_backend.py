"""Live Anthropic planning backend for Module 4.

The model gets a model-visible task budget in every prompt. `max_tokens` remains
the hard per-response backstop. Stable prefixes use prompt caching when enabled.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from agents.llm import call, call_json, call_json_cached
from agents.plan_schema import Plan, StepArtifact, StepAssessment, PlanningSynthesis
from agents.tool_agent import ToolAgent
from agents.tools import TOOL_DEFINITIONS


@dataclass
class LiveUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    tool_latency_ms: float = 0.0
    side_effect_increment: int = 0


def _wrap_usage(u: Any) -> LiveUsage:
    return LiveUsage(
        input_tokens=int(getattr(u, "input_tokens", 0) or 0),
        output_tokens=int(getattr(u, "output_tokens", 0) or 0),
        cache_creation_input_tokens=int(
            getattr(u, "cache_creation_input_tokens", 0) or 0
        ),
        cache_read_input_tokens=int(
            getattr(u, "cache_read_input_tokens", 0) or 0
        ),
        cost_usd=float(getattr(u, "cost_usd", 0.0) or 0.0),
        latency_ms=float(getattr(u, "latency_ms", 0) or 0),
    )


class LivePlanningBackend:
    def __init__(self, *, use_cache: bool = True, tool_log_dir="runs/planning-tools"):
        self.use_cache = use_cache
        self.tool_agent = ToolAgent(log_dir=tool_log_dir, max_steps=5)

    def _plan_call(self, stable: str, volatile: str):
        if self.use_cache:
            plan, usage = call_json_cached(
                stable_prefix=stable, volatile_suffix=volatile,
                schema=Plan, effort="medium", max_tokens=1800,
            )
        else:
            plan, usage = call_json(
                stable + "\n\n" + volatile, Plan,
                effort="medium", max_tokens=1800,
            )
        return plan, _wrap_usage(usage)

    def _stable(self, objective: str) -> str:
        return f"""You are a constrained planning agent.

OBJECTIVE:
{objective}

AVAILABLE TOOLS:
{json.dumps(TOOL_DEFINITIONS, ensure_ascii=False)}

PLAN CONTRACT:
- At most 6 steps.
- Preserve the course fields id, description, tool, depends_on, produces,
  success_criterion. The optional `requires` list names data dependencies.
- Use only registered tools or null.
- Every step must have an objectively checkable success criterion.
- The completion criterion must be checkable.
- Prefer the smallest plan that can satisfy the objective.
"""

    def create_plan(self, *, case, objective, remaining_budget):
        volatile = f"""MODEL-VISIBLE TASK BUDGET REMAINING: {remaining_budget} tokens.
Initial inputs available: objective, code, file_name.

FILE: {case['input']['file_name']}
CODE:
```python
{case['input']['code']}
```

Create the plan. Do not execute it."""
        return self._plan_call(self._stable(objective), volatile)

    def revise_invalid_plan(
        self, *, case, objective, plan, violations, remaining_budget
    ):
        volatile = f"""MODEL-VISIBLE TASK BUDGET REMAINING: {remaining_budget}.
The previous structured plan was rejected BEFORE execution.

SPECIFIC VALIDATION VIOLATIONS:
{json.dumps(violations, indent=2)}

PREVIOUS PLAN:
{plan.model_dump_json(indent=2)}

Revise only what is needed to eliminate every violation. Do not silently
discard valid steps."""
        return self._plan_call(self._stable(objective), volatile)

    def execute_step(
        self, *, case, objective, plan, step, artifacts, attempt, remaining_budget
    ):
        task = f"""Execute exactly one step of a validated plan.

OBJECTIVE:
{objective}

MODEL-VISIBLE TASK BUDGET REMAINING: {remaining_budget}

STEP:
{step.model_dump_json(indent=2)}

AVAILABLE SUCCESSFUL ARTIFACTS:
{json.dumps([a.model_dump() for a in artifacts if a.status == 'success'], indent=2)}

SOURCE:
```python
{case['input']['code']}
```

Use tools only if required to verify this step. Return a concise result that can
be checked against the success criterion. Do not execute later plan steps."""
        result = self.tool_agent.run(task, item_id=f"{case['id']}-{step.id}")
        tool_latency = sum(
            float(x.get("tool_latency_ms", 0) or 0)
            for x in result.get("tool_calls", [])
        )

        stable = f"""Judge one planning step as an external verifier.

OBJECTIVE:
{objective}

VALIDATED PLAN:
{plan.model_dump_json()}

STEP:
{step.model_dump_json()}

You must decide whether the observed step output satisfies the step's explicit
success_criterion. A tool returning successfully is not sufficient by itself.
Return a bounded result suitable for a StepArtifact.
"""
        volatile = f"""OBSERVED STEP OUTPUT:
{result.get('text', '')}

TOOL CALL EVIDENCE:
{json.dumps(result.get('tool_calls', []), ensure_ascii=False)}

Task budget remaining: {remaining_budget}.
"""
        if self.use_cache:
            assessed, u = call_json_cached(
                stable_prefix=stable, volatile_suffix=volatile,
                schema=StepAssessment, effort="low", max_tokens=700,
            )
        else:
            assessed, u = call_json(
                stable + "\n" + volatile, StepAssessment,
                effort="low", max_tokens=700,
            )
        usage = _wrap_usage(u)
        usage.input_tokens += int(result.get("input_tokens", 0) or 0)
        usage.output_tokens += int(result.get("output_tokens", 0) or 0)
        usage.tool_latency_ms = tool_latency

        art = StepArtifact(
            step_id=step.id,
            status="success" if assessed.criterion_met else "failed",
            produced_name=step.produces,
            produced_value=assessed.produced_value,
            summary=assessed.summary,
            success_criterion=step.success_criterion,
            criterion_met=assessed.criterion_met,
            tool_name=step.tool,
            attempt=attempt,
        )
        return art, usage

    def replan(
        self, *, case, objective, plan, artifacts, failed_step,
        remaining_budget, strategy
    ):
        preserved = artifacts if strategy == "preserving" else []
        volatile = f"""MODEL-VISIBLE TASK BUDGET REMAINING: {remaining_budget}.

A step failed. Produce an UPDATED plan, not a fresh narrative.
Keep ids and definitions of completed steps unchanged so the executor can skip
them. Restructure only the remaining work.

FAILED STEP ARTIFACT:
{failed_step.model_dump_json(indent=2)}

SUCCESSFUL WORK TO PRESERVE:
{json.dumps([a.model_dump() for a in preserved], indent=2)}

CURRENT PLAN:
{plan.model_dump_json(indent=2)}

SOURCE:
```python
{case['input']['code']}
```
"""
        return self._plan_call(self._stable(objective), volatile)

    def synthesize(
        self, *, case, objective, plan, artifacts, missing, remaining_budget
    ):
        prompt = f"""Synthesize the final code review from bounded step artifacts.

OBJECTIVE:
{objective}

SUCCESSFUL ARTIFACTS:
{json.dumps([a.model_dump() for a in artifacts], indent=2)}

MISSING / ESCALATED WORK:
{json.dumps(missing, indent=2)}

Return a JSON object with `findings`. If anything is missing, also set
`incomplete=true`, include `missing`, and give a concrete `next_action`.
Never assert a finding that depended on missing evidence.

Task budget remaining: {remaining_budget}.
"""
        obj, u = call_json(
            prompt, PlanningSynthesis, effort="low", max_tokens=1200
        )
        return obj.model_dump_json(), _wrap_usage(u)

    def fallback(self, *, case, objective):
        task = f"""{objective}

Use the Lab 3.1 tool-agent path without autonomous planning.

```python
{case['input']['code']}
```"""
        r = self.tool_agent.run(task, item_id=f"{case['id']}-fallback")
        return r.get("text", ""), LiveUsage(
            input_tokens=int(r.get("input_tokens", 0) or 0),
            output_tokens=int(r.get("output_tokens", 0) or 0),
        )
