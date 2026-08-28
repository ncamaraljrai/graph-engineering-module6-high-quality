"""Generate human-readable Module 2 reports from demo/live summaries."""

from __future__ import annotations
import json
from collections import Counter
from pathlib import Path

def main() -> int:
    demo = Path("runs/reflection-demo/summary.json")
    inj = Path("runs/failure-injection-demo/comparison.json")
    if not demo.exists() or not inj.exists():
        raise SystemExit("Run the demo commands first.")

    s = json.loads(demo.read_text(encoding="utf-8"))
    rows = json.loads(inj.read_text(encoding="utf-8"))

    issue_counts = Counter()
    for path in Path("runs/reflection-demo").glob("item-*/iter-*.json"):
        d = json.loads(path.read_text(encoding="utf-8"))
        for issue in d.get("critique", {}).get("issues", []):
            issue_counts[issue.get("rubric_criterion", "unknown")] += 1

    report = f"""# Module 2 — Reflection Report

> **Measurement status:** `{s['measurement_status']}`. This report is generated
> from the deterministic offline demonstration so the artifact tree can be
> inspected without an API key. Replace demo metrics with live measurements
> before presenting quality/cost claims.

## Lab 2.1 result

- Demo baseline mean: **{s['baseline_mean']:.1%}**
- Demo reflection mean: **{s['reflection_mean']:.1%}**
- Demo delta: **{s['delta']:+.1%}**
- Noise floor: **not claimed in demo mode**
- Mean iterations: **{s['mean_iterations']:.2f}**
- Mechanical gate failure fraction: **{s['mechanical_gate_failure_fraction']:.1%}**
- Non-monotonicity rate: **{s['non_monotonicity_rate']:.1%}**
- Cached-token counter: **{s['cached_tokens']} demo tokens**
- API cost: **not measured in demo mode**

### Verdict

The demo proves the control flow, artifact recording, scoring, best-draft
selection, gate ordering, and failure-injection instrumentation. It does **not**
prove production lift. Production lift is demonstrated only when a real
reflection delta exceeds the real Module 1 noise floor.

## Diagnostic findings

1. **Stopping distribution:** `{s['stopping_distribution']}`.
2. **Evaluator audit:** demo critiques explicitly identify missing supported
   findings via `RQ6`; inspect any five `iter-*.json` files end-to-end.
3. **Per-iteration scoring:** every result stores `scores_by_iteration`, making
   non-monotonic revision directly observable.
4. **Issue clustering:** {dict(issue_counts)}. If one criterion dominates real
   first-draft critiques, the next change belongs in the generator prompt.

## Next change

After obtaining live results, first fix any generator-prompt defect that
dominates first-draft issue clusters. Do not increase iteration count until the
stored score curves show that more rounds are the binding constraint.
"""
    Path("reports/MODULE2_REPORT.md").write_text(report, encoding="utf-8")

    monitoring = """# Reflection Production Monitoring

| Failure mode | Primary signal | Suggested alert |
|---|---|---|
| Self-confirmation | `cosmetic_only_critique_rate_on_failed_outputs` | >25% over 50 reviewed failures |
| Rubric drift | `sat_at_1_and_task_fail_rate` | >10% or 2× trailing 30-day baseline |
| Non-monotonic revision | `non_final_best_rate` | >15% over 100 reflected items |

Secondary signals:
- satisfaction-at-1 rate by rubric version,
- issue severity distribution,
- gate-regression rate per revision,
- best-minus-final score gap,
- cap termination rate,
- cache-read token rate,
- cost per score point.
"""
    Path("reports/PRODUCTION_MONITORING.md").write_text(monitoring, encoding="utf-8")

    print("wrote reports/MODULE2_REPORT.md")
    print("wrote reports/PRODUCTION_MONITORING.md")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
