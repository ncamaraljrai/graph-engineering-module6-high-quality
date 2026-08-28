"""Dependency-graph validation for Module 4.

Every violation is specific enough to feed directly back to the planner.
Nothing is silently repaired.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable

from agents.plan_schema import Plan

REGISTERED_TOOL_OUTPUTS = {
    "run_linter": {"lint_findings"},
    "run_tests": {"test_evidence"},
    "read_file": {"file_content"},
}

DEFAULT_INITIAL_INPUTS = {"objective", "code", "file_name"}


@dataclass(frozen=True)
class ValidationConfig:
    max_steps_per_plan: int = 6
    registered_tools: frozenset[str] = frozenset(REGISTERED_TOOL_OUTPUTS)
    initial_inputs: frozenset[str] = frozenset(DEFAULT_INITIAL_INPUTS)


def validate_plan(plan: Plan, config: ValidationConfig | None = None) -> list[str]:
    """Return specific violations. Empty means the plan is executable."""
    cfg = config or ValidationConfig()
    violations: list[str] = []
    steps = plan.steps
    ids = [s.id for s in steps]
    id_set = set(ids)
    index = {sid: i for i, sid in enumerate(ids)}

    if len(ids) != len(id_set):
        seen: set[str] = set()
        dupes = sorted({x for x in ids if x in seen or seen.add(x)})
        violations.append(f"duplicate_step_id: duplicate ids {dupes}")

    # 1) every dependency exists.
    for s in steps:
        for dep in s.depends_on:
            if dep not in id_set:
                violations.append(
                    f"dangling_dependency: step {s.id} depends on undefined step {dep}"
                )

    # 2) acyclic dependency graph.
    graph = {s.id: [d for d in s.depends_on if d in id_set] for s in steps}
    state: dict[str, int] = {sid: 0 for sid in id_set}  # 0 unseen, 1 active, 2 done

    def visit(node: str, stack: list[str]) -> None:
        if state[node] == 1:
            try:
                start = stack.index(node)
                cycle = stack[start:] + [node]
            except ValueError:
                cycle = stack + [node]
            violations.append("cycle: " + " -> ".join(cycle))
            return
        if state[node] == 2:
            return
        state[node] = 1
        for dep in graph[node]:
            visit(dep, stack + [node])
        state[node] = 2

    for sid in ids:
        if state.get(sid, 0) == 0:
            visit(sid, [])

    # 3) no step depends on one that appears later in declared execution order.
    for s in steps:
        for dep in s.depends_on:
            if dep in index and index[dep] > index[s.id]:
                violations.append(
                    f"forward_dependency: step {s.id} depends on {dep}, "
                    f"which appears later at position {index[dep] + 1}"
                )

    # 4) every non-null tool exists.
    for s in steps:
        if s.tool is not None and s.tool not in cfg.registered_tools:
            violations.append(
                f"unknown_tool: step {s.id} requests {s.tool!r}; "
                f"registered tools are {sorted(cfg.registered_tools)}"
            )

    # 5) required inputs must be available initially, from a prior step, or
    #    from the named tool's declared output capability.
    available = set(cfg.initial_inputs)
    for s in steps:
        tool_outputs = REGISTERED_TOOL_OUTPUTS.get(s.tool or "", set())
        for req in s.requires:
            if req not in available and req not in tool_outputs:
                violations.append(
                    f"unsatisfied_input: step {s.id} requires {req!r}, but no "
                    "initial input, prior step, or selected tool provides it"
                )
        available.add(s.produces)
        available.update(tool_outputs)

    # 6) configured bound.
    if len(steps) > cfg.max_steps_per_plan:
        violations.append(
            f"step_bound: plan has {len(steps)} steps; maximum is "
            f"{cfg.max_steps_per_plan}"
        )

    # 7) non-empty/checkable completion criterion.
    criterion = (plan.completion_criterion or "").strip()
    if not criterion:
        violations.append("completion_criterion: criterion is empty")
    elif len(criterion) < 12 or criterion.lower() in {
        "done", "complete", "task complete", "finish"
    }:
        violations.append(
            "completion_criterion: criterion is too vague to check objectively"
        )

    return violations


def topological_order(plan: Plan) -> list[str]:
    """Return a stable topological order or raise ValueError on invalid DAG."""
    ids = [s.id for s in plan.steps]
    indegree = {sid: 0 for sid in ids}
    children = {sid: [] for sid in ids}
    for s in plan.steps:
        for dep in s.depends_on:
            if dep not in indegree:
                raise ValueError(f"undefined dependency: {dep}")
            indegree[s.id] += 1
            children[dep].append(s.id)

    queue = deque([sid for sid in ids if indegree[sid] == 0])
    out: list[str] = []
    while queue:
        sid = queue.popleft()
        out.append(sid)
        for child in children[sid]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if len(out) != len(ids):
        raise ValueError("dependency graph contains a cycle")
    return out


def dependent_closure(plan: Plan, failed_step_id: str) -> set[str]:
    """All transitive dependents that must be dropped after escalation."""
    children: dict[str, list[str]] = {s.id: [] for s in plan.steps}
    for s in plan.steps:
        for dep in s.depends_on:
            children.setdefault(dep, []).append(s.id)
    blocked: set[str] = set()
    stack = list(children.get(failed_step_id, []))
    while stack:
        sid = stack.pop()
        if sid in blocked:
            continue
        blocked.add(sid)
        stack.extend(children.get(sid, []))
    return blocked
