"""Run the five Lab 2.2 configurations on the same 10-item subset."""

from __future__ import annotations
import json
import shutil
import statistics
from pathlib import Path

from agents.demo_reflection_backend import DemoReflectionBackend
from agents.reflection import reflect
from evals.run_reflection import TASK_STATEMENT, load_jsonl, demo_baseline_score

RUNS = [
    "control",
    "inject-self-confirm",
    "inject-drift",
    "inject-nonmono",
    "all-controls",
]

def main() -> int:
    cases = load_jsonl(Path("evals/dataset.jsonl"))[:10]
    rubric = Path("evals/rubric.md").read_text(encoding="utf-8")
    root = Path("runs/failure-injection-demo")
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)

    rows = []
    predictions = {
        "inject-self-confirm": (
            "Prediction: satisfaction-at-1 will rise and issue severity will fall, "
            "because the critic inherits the generator's framing."
        ),
        "inject-drift": (
            "Prediction: satisfaction-at-1 will rise while task score stays flat "
            "or falls; outputs may look polished but be wrong."
        ),
        "inject-nonmono": (
            "Prediction: more iterations plus returning the last draft will expose "
            "best-before-final cases and a measurable best-vs-final gap."
        ),
    }
    (root / "PREDICTIONS.md").write_text(
        "# Predictions written before demo execution\n\n" +
        "\n\n".join(f"## {k}\n{v}" for k, v in predictions.items()),
        encoding="utf-8",
    )

    for mode in RUNS:
        out = root / mode
        results = []
        for case in cases:
            results.append(reflect(
                case=case,
                task_statement=TASK_STATEMENT,
                rubric=rubric,
                backend=DemoReflectionBackend(case),
                out_dir=out,
                max_iterations=5 if mode == "inject-nonmono" else 3,
                mode=mode,
                return_best=(mode != "inject-nonmono"),
                change_nothing_else=(mode != "inject-nonmono"),
                adversarial_critic=(mode == "all-controls"),
            ))

        returned_scores = [
            (r.best_score if mode != "inject-nonmono" else r.final_score)
            for r in results
        ]
        sat1 = sum(r.termination_reason == "satisfaction-at-1" for r in results) / len(results)
        nonmono = sum(r.non_monotonic for r in results) / len(results)
        best_final_gap = statistics.mean(
            max(0.0, r.best_score - r.final_score) for r in results
        )
        row = {
            "run": mode,
            "mean_score": statistics.mean(returned_scores),
            "sat_at_1_rate": sat1,
            "mean_iters": statistics.mean(r.reflection_iterations for r in results),
            "non_mono_rate": nonmono,
            "mean_best_minus_final_gap": best_final_gap,
            "cost_usd": sum(r.total_cost_usd for r in results),
            "measurement_status": "SIMULATED_DEMO",
        }
        rows.append(row)
        (out / "summary.json").write_text(json.dumps(row, indent=2), encoding="utf-8")

    control = rows[0]["mean_score"]
    for r in rows:
        r["delta_vs_control"] = r["mean_score"] - control

    (root / "comparison.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    lines = [
        "# Lab 2.2 Comparative Table — SIMULATED DEMO",
        "",
        "> These numbers exercise the harness offline. They are not Anthropic quality measurements.",
        "",
        "| Run | Mean score | Δ vs control | Sat@1 | Mean iters | Non-mono | Best-final gap | Cost |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {r['run']} | {r['mean_score']:.1%} | {r['delta_vs_control']:+.1%} | "
            f"{r['sat_at_1_rate']:.1%} | {r['mean_iters']:.2f} | "
            f"{r['non_mono_rate']:.1%} | {r['mean_best_minus_final_gap']:.1%} | "
            f"${r['cost_usd']:.4f} |"
        )
    (root / "COMPARATIVE_TABLE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
