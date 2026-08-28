"""Lab 4.1 offline execution proof.

The quality numbers are from actual deterministic tool execution, but the plan
generation itself is controlled/deterministic. Therefore all planner/model
health metrics are labelled OFFLINE_PLANNING_DEMO, not Anthropic measurements.
"""

from __future__ import annotations

import json
import statistics
import time
from collections import Counter
from pathlib import Path

from agents.demo_planning_backend import DemoPlanningBackend
from agents.planner import PlanningAgent, PlannerConfig
from evals.score import score_item

OBJECTIVE = (
    "Review the supplied Python code and return only real correctness, security, "
    "authorization, data-integrity, concurrency, resource, or reliability defects "
    "as structured JSON findings with line, category, severity, and rationale."
)


def load_jsonl(path):
    return [
        json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]


def percentile95(values):
    if not values:
        return 0.0
    vals = sorted(values)
    return vals[max(0, math.ceil(0.95 * len(vals)) - 1)]


def main() -> int:
    import math
    cases = load_jsonl("evals/dataset.jsonl")
    candidates = json.loads(
        Path("evals/planning_candidates.json").read_text(encoding="utf-8")
    )
    candidate_ids = {x["id"] for x in candidates["planning_candidates"]}

    # Module 3 offline tool score is a valid same-dataset deterministic comparison.
    tool_summary_path = Path("runs/tools-demo/summary.json")
    if not tool_summary_path.exists():
        raise SystemExit("Run Module 3 offline tools demo first.")
    tools_summary = json.loads(tool_summary_path.read_text(encoding="utf-8"))
    tools_by_item = {
        p.stem: json.loads(p.read_text(encoding="utf-8"))["score"]
        for p in Path("runs/tools-demo").glob("item-*.json")
    }

    root = Path("runs/planning-demo")
    for p in root.iterdir():
        if p.is_dir():
            import shutil
            shutil.rmtree(p)

    backend = DemoPlanningBackend(inject_invalid_initial=True)
    agent = PlanningAgent(
        backend,
        config=PlannerConfig(
            max_steps_per_plan=6, max_total_steps=10, max_replans=2,
            max_invalid_plan_revisions=2, failure_threshold=2,
            task_budget_tokens=24000, replan_strategy="preserving",
        ),
        out_root=root,
    )

    results = []
    scores = []
    latencies = []
    started_all = time.perf_counter()
    for case in cases:
        started = time.perf_counter()
        result = agent.run(case, OBJECTIVE)
        wall_ms = (time.perf_counter() - started) * 1000
        score = score_item(case["expected"], result["output"])["score"]
        result["score"] = score
        result["wall_clock_ms"] = wall_ms
        (root / case["id"] / "score.json").write_text(
            json.dumps({"score": score}, indent=2), encoding="utf-8"
        )
        scores.append(score)
        latencies.append(wall_ms)
        results.append(result)

    candidate_scores = [
        r["score"] for r in results if r["case_id"] in candidate_ids
    ]
    candidate_tools = [
        tools_by_item[r["case_id"]] for r in results if r["case_id"] in candidate_ids
    ]
    first_valid = [r["metrics"]["initial_plan_valid"] for r in results]
    violations = Counter()
    for r in results:
        for v in r["metrics"]["validation_violations"]:
            violations[v.split(":", 1)[0]] += 1

    step_counts = [r["metrics"]["steps_executed"] for r in results]
    successes = sum(r["metrics"]["successful_steps"] for r in results)
    executed = sum(r["metrics"]["steps_executed"] for r in results)
    caught = sum(r["metrics"]["criterion_caught_failures"] for r in results)
    replans = sum(r["metrics"]["replans"] for r in results)
    escalations = sum(r["metrics"]["escalations"] for r in results)
    abandoned = [r["case_id"] for r in results if r["metrics"]["abandoned_planning"]]

    summary = {
        "measurement_status": "OFFLINE_PLANNING_DEMO",
        "methodology_warning": (
            "Plan generation is deterministic in this offline proof. Quality is "
            "from real deterministic tool/refinement execution. Do not report "
            "plan-validity, cache, token, cost, or planner lift as Anthropic metrics."
        ),
        "dataset_n": len(cases),
        "planning_candidate_n": len(candidate_ids),
        "planning_candidate_fraction": len(candidate_ids) / len(cases),
        "candidate_subset_ids": sorted(candidate_ids),

        "quality": {
            "planning_full_mean": statistics.mean(scores),
            "planning_candidate_mean": statistics.mean(candidate_scores),
            "tools_full_mean": tools_summary["mean_score"],
            "tools_candidate_mean": statistics.mean(candidate_tools),
            "delta_vs_tools_full": statistics.mean(scores) - tools_summary["mean_score"],
            "delta_vs_tools_candidate": (
                statistics.mean(candidate_scores) - statistics.mean(candidate_tools)
            ),
            "baseline_mean": None,
            "reflection_mean": None,
            "noise_floor": None,
            "live_lift_demonstrated": None,
        },

        "plan_health": {
            "first_attempt_plan_validity_rate": sum(first_valid) / len(first_valid),
            "validation_violation_distribution": dict(violations),
            "mean_steps_executed": statistics.mean(step_counts),
            "step_count_distribution": dict(Counter(step_counts)),
            "step_success_rate": successes / executed if executed else 0.0,
            "successes_caught_as_actual_failures_by_criterion": caught,
            "replan_rate": replans / len(results),
            "escalation_rate": escalations / len(results),
            "planning_abandoned_items": abandoned,
        },

        "cost": {
            "anthropic_input_tokens": None,
            "anthropic_output_tokens": None,
            "anthropic_cached_tokens": None,
            "anthropic_total_cost_usd": None,
            "cost_multiple_vs_direct": None,
            "cost_per_point_vs_reflection": None,
            "cost_per_point_vs_tools": None,
            "cache_read_verified_nonzero": False,
            "cache_ablation_5_items": None,
            "offline_estimated_context_tokens": sum(
                r["metrics"]["estimated_context_tokens"] for r in results
            ),
            "note": (
                "Actual token/cost/cache figures require the authenticated live run. "
                "Offline estimated_context_tokens are character-based context units."
            ),
        },

        "latency": {
            "mean_wall_clock_ms": statistics.mean(latencies),
            "p95_wall_clock_ms": sorted(latencies)[math.ceil(.95*len(latencies))-1],
            "measurement_scope": "local deterministic execution only",
        },

        "verdict": {
            "ship_globally": False,
            "recommendation": (
                "Do not ship autonomous planning globally for this single-snippet "
                "code-review task. Only 20% of items are plausible candidates. Route "
                "simple items to the cheaper tool pipeline; for hard items first test "
                "whether a fixed candidate-generation -> evidence-confirmation chain "
                "captures the same lift at lower cost. Promote to planning only if a "
                "live planning delta exceeds the Module 1 noise floor and justifies "
                "the measured cost multiple."
            ),
        },
        "wall_clock_seconds_all": time.perf_counter() - started_all,
    }

    (root / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
