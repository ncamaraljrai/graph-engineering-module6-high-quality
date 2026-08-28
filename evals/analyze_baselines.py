"""Compare two unchanged baseline runs and write the noise-floor report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("run1", nargs="?", default="runs/baseline/summary-run1.json")
    p.add_argument("run2", nargs="?", default="runs/baseline/summary-run2.json")
    p.add_argument("--out", default="BASELINE_REPORT.md")
    args = p.parse_args()

    a, b = load(args.run1), load(args.run2)

    for key in ("dataset_sha256", "prompt_sha256", "model", "effort", "n_items"):
        if a.get(key) != b.get(key):
            raise SystemExit(
                f"REFUSING COMPARISON: {key} differs: {a.get(key)!r} vs {b.get(key)!r}"
            )

    noise = abs(a["mean_score"] - b["mean_score"])
    average = (a["mean_score"] + b["mean_score"]) / 2

    common = sorted(set(a["per_item_scores"]) & set(b["per_item_scores"]))
    averaged_items = sorted(
        (
            (
                cid,
                (a["per_item_scores"][cid] + b["per_item_scores"][cid]) / 2,
                a["per_item_scores"][cid],
                b["per_item_scores"][cid],
            )
            for cid in common
        ),
        key=lambda x: x[1],
    )
    worst = averaged_items[:5]

    report = f"""# Module 1 — Zero-Shot Baseline Report

## Task

**Track A: code review assistant.** The system receives a Python file and
returns a structured list of defects with line, category, severity, and
rationale.

This task is:
- **Evaluable:** seeded defect categories and lines support deterministic
  precision/recall/F1 scoring.
- **Non-trivial:** the measurement set contains easy, medium, and hard defects,
  including concurrency and security cases.
- **Amenable to grounding:** later modules can represent files, functions,
  findings, vulnerabilities, and relationships in a graph.

## Frozen measurement contract

- Dataset version: `{a['dataset_version']}`
- Dataset SHA-256: `{a['dataset_sha256']}`
- Prompt SHA-256: `{a['prompt_sha256']}`
- Model: `{a['model']}`
- Effort: `{a['effort']}`
- Items: {a['n_items']}
- Scoring: deterministic defect-level F1

## Baseline measurements

| Measure | Run 1 | Run 2 |
|---|---:|---:|
| Mean score | {a['mean_score']:.1%} | {b['mean_score']:.1%} |
| Mean latency/item | {a['mean_latency_ms']/1000:.2f}s | {b['mean_latency_ms']/1000:.2f}s |
| Input tokens | {a['total_input_tokens']:,} | {b['total_input_tokens']:,} |
| Output tokens | {a['total_output_tokens']:,} | {b['total_output_tokens']:,} |
| Total cost | ${a['total_cost_usd']:.6f} | ${b['total_cost_usd']:.6f} |

**Average baseline:** {average:.1%}

**Observed noise floor:** {noise:.1%} absolute difference between two
unchanged runs.

A future lift smaller than this observed run-to-run difference is not credible
from these two measurements alone.

## Five weakest items

| Case | Avg score | Run 1 | Run 2 | Architectural hypothesis |
|---|---:|---:|---:|---|
"""
    roadmap = [
        "Inspect output; reflection is the first candidate if the model emitted an internally inconsistent review.",
        "Inspect output; tool use may help if executable evidence or a static-analysis result would resolve the miss.",
        "Inspect output; planning/chaining may help if the review lost coherence across multiple interacting facts.",
        "Inspect output; a specialized security/reliability reviewer may help if the defect class was systematically missed.",
        "Inspect output; preserve as evidence for later graph grounding if the miss depends on relationships or prior findings.",
    ]
    for i, (cid, avg, s1, s2) in enumerate(worst):
        report += f"| `{cid}` | {avg:.1%} | {s1:.1%} | {s2:.1%} | {roadmap[i]} |\n"

    report += """
## Judge note

This baseline does **not** use a model judge. The chosen Track A task has
machine-checkable seeded defects, so deterministic scoring is both cheaper and
more reproducible. If a later module introduces prose-quality criteria, that
judge must be calibrated separately.

## Submission honesty

The numbers above come only from the two referenced run files. Do not replace
them with manually edited values. If either run was produced with a different
prompt, dataset, model, or effort, this script refuses the comparison.
"""
    Path(args.out).write_text(report, encoding="utf-8")
    print(f"noise floor: {noise:.1%}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
