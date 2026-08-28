"""Authenticated Lab 4.1 run. No demo substitutions."""

from __future__ import annotations
import argparse, json, math, statistics, time
from collections import Counter
from pathlib import Path

from agents.live_planning_backend import LivePlanningBackend
from agents.planner import PlanningAgent, PlannerConfig
from evals.score import score_item
from evals.run_planning_demo import OBJECTIVE, load_jsonl


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--disable-cache", action="store_true")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--out-root", default="runs/planning")
    args = p.parse_args()

    cases = load_jsonl("evals/dataset.jsonl")
    if args.limit:
        cases = cases[:args.limit]
    candidate_cfg = json.loads(
        Path("evals/planning_candidates.json").read_text(encoding="utf-8")
    )
    candidate_ids = {x["id"] for x in candidate_cfg["planning_candidates"]}

    backend = LivePlanningBackend(use_cache=not args.disable_cache)
    agent = PlanningAgent(
        backend,
        config=PlannerConfig(),
        out_root=args.out_root,
    )
    results, lat = [], []
    for case in cases:
        start = time.perf_counter()
        r = agent.run(case, OBJECTIVE)
        r["score"] = score_item(case["expected"], r["output"])["score"]
        lat.append((time.perf_counter() - start) * 1000)
        results.append(r)

    scores = [r["score"] for r in results]
    c_scores = [r["score"] for r in results if r["case_id"] in candidate_ids]
    total_in = sum(r["metrics"]["input_tokens"] for r in results)
    total_out = sum(r["metrics"]["output_tokens"] for r in results)
    cache_read = sum(r["metrics"]["cache_read_input_tokens"] for r in results)
    cache_create = sum(r["metrics"]["cache_creation_input_tokens"] for r in results)
    total_cost = sum(r["metrics"]["cost_usd"] for r in results)
    first_valid = sum(r["metrics"]["initial_plan_valid"] for r in results) / len(results)

    violations = Counter()
    for r in results:
        for v in r["metrics"]["validation_violations"]:
            violations[v.split(":",1)[0]] += 1

    summary = {
        "measurement_status": "LIVE_ANTHROPIC_PLANNING",
        "cache_enabled": not args.disable_cache,
        "dataset_n": len(results),
        "planning_full_mean": statistics.mean(scores),
        "planning_candidate_mean": statistics.mean(c_scores) if c_scores else None,
        "first_attempt_plan_validity_rate": first_valid,
        "validation_violation_distribution": dict(violations),
        "mean_steps_per_item": statistics.mean(
            r["metrics"]["steps_executed"] for r in results
        ),
        "step_success_rate": (
            sum(r["metrics"]["successful_steps"] for r in results) /
            max(1, sum(r["metrics"]["steps_executed"] for r in results))
        ),
        "criterion_caught_failures": sum(
            r["metrics"]["criterion_caught_failures"] for r in results
        ),
        "replan_rate": sum(r["metrics"]["replans"] > 0 for r in results) / len(results),
        "escalation_rate": sum(r["metrics"]["escalations"] > 0 for r in results) / len(results),
        "abandoned_items": [
            r["case_id"] for r in results if r["metrics"]["abandoned_planning"]
        ],
        "input_tokens": total_in,
        "output_tokens": total_out,
        "cache_creation_input_tokens": cache_create,
        "cache_read_input_tokens": cache_read,
        "cache_read_verified_nonzero": cache_read > 0,
        "total_cost_usd": total_cost,
        "mean_latency_ms": statistics.mean(lat),
        "p95_latency_ms": sorted(lat)[math.ceil(.95*len(lat))-1],
        "required_comparisons": {
            "baseline_mean": "copy from Module 1 real summary",
            "reflection_mean": "copy from Module 2 real summary",
            "tools_mean": "copy from Module 3 real summary",
            "noise_floor": "copy from Module 1 real baseline comparison",
            "direct_call_cost_usd": "copy from Module 1 real summary",
        },
    }
    out = Path(args.out_root)
    out.mkdir(parents=True, exist_ok=True)
    (out/"summary-live.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
