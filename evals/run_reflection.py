"""Run Module 2 reflection in demo or live mode."""

from __future__ import annotations
import argparse
import json
import statistics
import time
from collections import Counter
from pathlib import Path

from agents.reflection import reflect
from evals.score import score_item

TASK_STATEMENT = """Review the supplied Python code for real defects that can
cause incorrect behavior, security problems, authorization failures, data
corruption, resource leakage, or material reliability problems. Return a JSON
object with findings containing line, category, severity, and rationale. Do
not report style preferences or invent missing context."""

def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]

def demo_baseline_score(case: dict) -> float:
    # Mirrors the deterministic demo backend's initial draft construction.
    from agents.demo_reflection_backend import DemoReflectionBackend
    backend = DemoReflectionBackend(case)
    draft, _ = backend.generate(TASK_STATEMENT, case["input"]["code"])
    return float(score_item(case["expected"], draft)["score"])

def summarize(results, baseline_scores, *, run_label, mode, demo):
    scores = [r.best_score for r in results]
    baseline = [baseline_scores[r.case_id] for r in results]
    stop = Counter(r.termination_reason for r in results)
    total_gate_checks = sum(r.gate_checks for r in results)
    total_gate_failures = sum(r.gate_failures for r in results)
    improvement = statistics.mean(scores) - statistics.mean(baseline)
    total_cost = sum(r.total_cost_usd for r in results)

    return {
        "measurement_status": "SIMULATED_DEMO" if demo else "LIVE_API_MEASUREMENT",
        "run_label": run_label,
        "mode": mode,
        "n": len(results),
        "baseline_mean": statistics.mean(baseline),
        "reflection_mean": statistics.mean(scores),
        "delta": improvement,
        "noise_floor": None if demo else "LOAD_FROM_MODULE1_REAL_BASELINE",
        "lift_demonstrated": None if demo else "COMPARE_DELTA_TO_REAL_NOISE_FLOOR",
        "per_item": {
            r.case_id: {
                "baseline": baseline_scores[r.case_id],
                "reflection": r.best_score,
                "scores_by_iteration": r.per_iteration_scores,
                "best_iteration": r.best_iteration,
                "returned_iteration": r.returned_iteration,
                "termination": r.termination_reason,
            }
            for r in results
        },
        "stopping_distribution": dict(stop),
        "mean_iterations": statistics.mean(r.reflection_iterations for r in results),
        "mechanical_gate_failure_fraction": (
            total_gate_failures / total_gate_checks if total_gate_checks else 0.0
        ),
        "non_monotonicity_rate": sum(r.non_monotonic for r in results) / len(results),
        "non_final_best_rate": sum(
            r.best_iteration != r.reflection_iterations for r in results
        ) / len(results),
        "total_input_tokens": sum(r.input_tokens for r in results),
        "total_output_tokens": sum(r.output_tokens for r in results),
        "cached_tokens": sum(r.cached_tokens for r in results),
        "total_cost_usd": total_cost,
        "cost_per_score_point": (
            total_cost / (improvement * 100) if improvement > 0 else None
        ),
    }

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--backend", choices=["demo", "live"], default="demo")
    p.add_argument("--dataset", default="evals/dataset.jsonl")
    p.add_argument("--run-label", default="reflection")
    p.add_argument("--mode", default="control",
                   choices=["control", "inject-self-confirm", "inject-drift",
                            "inject-nonmono", "all-controls"])
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--out-root", default=None)
    args = p.parse_args()

    cases = load_jsonl(Path(args.dataset))
    if args.limit:
        cases = cases[:args.limit]
    rubric = Path("evals/rubric.md").read_text(encoding="utf-8")
    demo = args.backend == "demo"
    out_root = Path(args.out_root or (
        "runs/reflection-demo" if demo else "runs/reflection"
    ))
    out_root.mkdir(parents=True, exist_ok=True)

    if demo:
        from agents.demo_reflection_backend import DemoReflectionBackend
        make_backend = DemoReflectionBackend
    else:
        from agents.live_reflection_backend import AnthropicReflectionBackend
        make_backend = lambda case: AnthropicReflectionBackend()

    results = []
    baseline_scores = {}
    started = time.perf_counter()

    for i, case in enumerate(cases, 1):
        print(f"[{i:02d}/{len(cases):02d}] {case['id']}")
        if demo:
            baseline_scores[case["id"]] = demo_baseline_score(case)
        else:
            # Prefer a real Module 1 baseline artifact if present.
            art = Path("runs/baseline/run1") / f"{case['id']}.json"
            if not art.exists():
                raise SystemExit(
                    f"Missing real baseline artifact {art}. Run Module 1 first."
                )
            baseline_scores[case["id"]] = float(
                json.loads(art.read_text(encoding="utf-8"))["score"]
            )

        mode = args.mode
        result = reflect(
            case=case,
            task_statement=TASK_STATEMENT,
            rubric=rubric,
            backend=make_backend(case),
            out_dir=out_root,
            max_iterations=5 if mode == "inject-nonmono" else 3,
            mode=mode,
            return_best=(mode != "inject-nonmono"),
            change_nothing_else=(mode != "inject-nonmono"),
            adversarial_critic=(mode == "all-controls"),
        )
        results.append(result)

    summary = summarize(
        results, baseline_scores,
        run_label=args.run_label, mode=args.mode, demo=demo
    )
    summary["wall_clock_seconds"] = time.perf_counter() - started
    (out_root / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps({
        "status": summary["measurement_status"],
        "baseline_mean": summary["baseline_mean"],
        "reflection_mean": summary["reflection_mean"],
        "delta": summary["delta"],
        "stopping_distribution": summary["stopping_distribution"],
        "non_monotonicity_rate": summary["non_monotonicity_rate"],
    }, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
