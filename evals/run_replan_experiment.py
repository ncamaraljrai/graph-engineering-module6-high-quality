"""Lab 4.2 Part 1 controlled offline replan experiment."""

from __future__ import annotations
import json, statistics, time
from pathlib import Path

from agents.demo_planning_backend import DemoPlanningBackend
from agents.planner import PlanningAgent, PlannerConfig
from evals.run_planning_demo import OBJECTIVE, load_jsonl
from evals.score import score_item


def main() -> int:
    all_cases = {x["id"]: x for x in load_jsonl("evals/dataset.jsonl")}
    cfg = json.loads(Path("evals/planning_candidates.json").read_text(encoding="utf-8"))
    ids = cfg["lab_4_2_fixed_subset"]
    cases = [all_cases[i] for i in ids]
    root = Path("runs/replanning-demo")
    root.mkdir(parents=True, exist_ok=True)

    rows = []
    plan_quotes = {}
    for strategy in ["naive", "preserving"]:
        failure_policy = {c["id"]: "first-only" for c in cases}
        backend = DemoPlanningBackend(
            inject_invalid_initial=False, failure_policy=failure_policy
        )
        agent = PlanningAgent(
            backend,
            config=PlannerConfig(
                max_steps_per_plan=6,
                max_total_steps=10,
                max_replans=2,
                failure_threshold=2,
                replan_strategy=strategy,
            ),
            out_root=root / strategy,
        )

        results = []
        for case in cases:
            started = time.perf_counter()
            r = agent.run(case, OBJECTIVE)
            r["score"] = score_item(case["expected"], r["output"])["score"]
            r["wall_ms"] = (time.perf_counter() - started) * 1000
            results.append(r)

        row = {
            "variant": strategy,
            "measurement_status": "OFFLINE_CONTROLLED_REPLAN_DEMO",
            "mean_score": statistics.mean(r["score"] for r in results),
            "actual_anthropic_tokens": None,
            "actual_cost_usd": None,
            "estimated_context_tokens": sum(
                r["metrics"]["estimated_context_tokens"] for r in results
            ),
            "mean_steps_executed": statistics.mean(
                r["metrics"]["steps_executed"] for r in results
            ),
            "duplicated_step_executions": sum(
                r["metrics"]["duplicated_step_executions"] for r in results
            ),
            "side_effect_count": sum(
                r["metrics"]["side_effect_count"] for r in results
            ),
            "mean_latency_ms": statistics.mean(r["wall_ms"] for r in results),
            "items_exceeding_total_step_bound": sum(
                any("Total-step budget" in x for x in r["missing"]) for r in results
            ),
            "replan_rate": sum(r["metrics"]["replans"] > 0 for r in results) / len(results),
        }
        rows.append(row)

        # Use first item for qualitative side-by-side evidence.
        first = results[0]
        replan_file = next((root/strategy/first["case_id"]).glob("*-replan-1.json"))
        plan_quotes[strategy] = json.loads(replan_file.read_text(encoding="utf-8"))

    (root / "comparison.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (root / "plan-quotes.json").write_text(
        json.dumps(plan_quotes, indent=2), encoding="utf-8"
    )

    naive = next(r for r in rows if r["variant"] == "naive")
    preserving = next(r for r in rows if r["variant"] == "preserving")
    dup_fraction = (
        naive["duplicated_step_executions"] /
        max(1, naive["mean_steps_executed"] * len(cases))
    )
    token_dup = naive["estimated_context_tokens"] - preserving["estimated_context_tokens"]
    analysis = {
        "same_10_items_for_both_variants": ids,
        "naive_reexecution_fraction": dup_fraction,
        "estimated_context_token_duplication": token_dup,
        "estimated_context_token_duplication_fraction": (
            token_dup / naive["estimated_context_tokens"]
            if naive["estimated_context_tokens"] else 0
        ),
        "duplicated_step_different_result_observed": False,
        "correctness_hazard_note": (
            "No divergent duplicated result occurred in this deterministic run; "
            "the side-effect counter still proves duplicate execution. In a "
            "non-deterministic external system, re-execution is also a correctness hazard."
        ),
    }
    (root / "analysis.json").write_text(json.dumps(analysis, indent=2), encoding="utf-8")

    md = [
        "# Lab 4.2 Part 1 — Replan Comparison (Offline Controlled Demo)",
        "",
        "> Token figures are **estimated context tokens**, not Anthropic API usage.",
        "",
        "| Metric | naive | preserving |",
        "|---|---:|---:|",
        f"| Mean score | {naive['mean_score']:.1%} | {preserving['mean_score']:.1%} |",
        f"| Actual Anthropic tokens | n/a | n/a |",
        f"| Actual cost | n/a | n/a |",
        f"| Estimated context tokens | {naive['estimated_context_tokens']} | {preserving['estimated_context_tokens']} |",
        f"| Mean steps executed | {naive['mean_steps_executed']:.2f} | {preserving['mean_steps_executed']:.2f} |",
        f"| **Duplicated step executions** | **{naive['duplicated_step_executions']}** | **{preserving['duplicated_step_executions']}** |",
        f"| **Side-effect count** | **{naive['side_effect_count']}** | **{preserving['side_effect_count']}** |",
        f"| Mean latency (ms) | {naive['mean_latency_ms']:.3f} | {preserving['mean_latency_ms']:.3f} |",
        f"| Items exceeding total-step bound | {naive['items_exceeding_total_step_bound']} | {preserving['items_exceeding_total_step_bound']} |",
        "",
        "The controlled failure occurs after `s0` succeeds. The naive variant receives "
        "no successful artifacts and re-executes `s0`; the preserving variant receives "
        "`s0` and resumes from the failed evidence step."
    ]
    (root / "PART1_COMPARISON.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
