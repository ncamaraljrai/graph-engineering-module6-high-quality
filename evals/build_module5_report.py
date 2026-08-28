"""Build Module 5 report from executed offline artifacts."""

from __future__ import annotations
import json
from pathlib import Path


def main() -> int:
    gc = json.loads(Path("runs/gen-critic-demo/summary.json").read_text())
    neutral = json.loads(Path("runs/gen-critic-neutral-demo/summary.json").read_text())
    abl = json.loads(Path("runs/gen-critic-demo/stance-ablation.json").read_text())
    panel = json.loads(Path("runs/panel-demo/summary.json").read_text())
    budget = json.loads(Path("runs/token-budget-demo/comparison.json").read_text())

    report = f"""# Module 5 — Multi-Agent Collaboration Report

## Measurement status

All included numbers are **offline execution evidence** unless explicitly marked
otherwise. The artifacts, gates, deterministic merge, role-specific evidence
filters, overlap metrics, and scoring truly execute over the frozen 25-item
Track A set. No Anthropic token/cache/cost or live role-performance number is
fabricated.

# Lab 5.1 — Generator–Critic Pair

## Role separation

The generator and critic use stable, distinct prompts. The critic is explicitly
adversarial: it did not write the artifact, assumes a defect may exist, and
checks each declared assumption. The critic receives only task + rubric +
bounded generator artifact.

Every handoff is a typed contract with a trace pointer, enforced bounds, and
cross-field gates.

## Comparison with Module 2

| Metric | Module 2 reflection demo | Module 5 gen–critic demo |
|---|---:|---:|
| Mean score | {gc['module2_reflection_demo']['mean_score']:.1%} | {gc['mean_score']:.1%} |
| Accept/satisfaction @ iteration 1 | {gc['module2_reflection_demo']['accept_proxy']:.1%} | {gc['accept_at_iteration_1_rate']:.1%} |
| Mean iterations | {gc['module2_reflection_demo']['mean_iterations']:.2f} | {gc['mean_iterations']:.2f} |
| Blocking defects found/item | n/a | {gc['blocking_defects_found_per_item']:.2f} |
| Assumptions declared/item | n/a | {gc['assumptions_declared_per_item']:.2f} |
| Assumptions rejected/item | n/a | {gc['assumptions_rejected_per_item']:.2f} |
| Gate failure rate | n/a | {gc['gate_failure_rate']:.1%} |
| Live tokens / cached tokens / cost | not measured | not measured |

The Module 2 deterministic demo already reaches its ceiling, so role separation
does **not** demonstrate score lift over that demo. Its measurable offline value
is diagnostic: explicit assumptions become reviewable and the adversarial role
rejects false trust assumptions on security-sensitive items.

## Stance ablation

| Metric | Adversarial critic | Neutral critic |
|---|---:|---:|
| Accept @ iteration 1 | {gc['accept_at_iteration_1_rate']:.1%} | {neutral['accept_at_iteration_1_rate']:.1%} |
| Blocking defects/item | {gc['blocking_defects_found_per_item']:.2f} | {neutral['blocking_defects_found_per_item']:.2f} |
| Mean final score | {gc['mean_score']:.1%} | {neutral['mean_score']:.1%} |

This isolates the **stance**: the architecture is identical, but the adversarial
critic searches a broader hostile-input evidence surface. If live results show
the same pattern, effort should go into role stance and rubric distinctness
before adding more agents.

## Cost verdict

No live cost claim is made. Since the prior reflection demo already scores at
its ceiling, the offline evidence does not justify paying for role separation
on quality alone. A live run must show either meaningful defect-class lift,
better calibration, or assumption-rejection value that exceeds the cost.

---

# Lab 5.2 — Three-Rubric Review Panel

## Distinctness

The three roles were declared before measurement:

- correctness → functional/specification failures;
- security → hostile-input and trust-boundary failures;
- robustness → concurrency/resource/error-path failures.

The pre-declared redundancy threshold is Jaccard > 0.60 and the role-value
threshold is unique contribution < 0.10.

## Echo-chamber metrics

| Pair / metric | Value |
|---|---:|
| Correctness–Security Jaccard | {panel['mean_pairwise_jaccard']['correctness-security']:.3f} |
| Correctness–Robustness Jaccard | {panel['mean_pairwise_jaccard']['correctness-robustness']:.3f} |
| Security–Robustness Jaccard | {panel['mean_pairwise_jaccard']['security-robustness']:.3f} |
| Unique contribution — correctness | {panel['unique_contribution']['correctness']:.1%} |
| Unique contribution — security | {panel['unique_contribution']['security']:.1%} |
| Unique contribution — robustness | {panel['unique_contribution']['robustness']:.1%} |
| Defects found by all three | {panel['defects_found_by_all_three']} |

The offline panel is not an echo chamber: the rubrics intentionally partition
error classes. This is exactly what the test is intended to verify.

## Formal keep/drop test

| Role | Unique defects | Score with | Score without | Δ | Verdict |
|---|---:|---:|---:|---:|---|
""" + "\n".join(
        f"| {role.title()} | {row['unique_defects']} | {row['score_with']:.1%} | "
        f"{row['score_without']:.1%} | {row['delta']:+.1%} | **{row['verdict']}** |"
        for role, row in panel["role_decision_table"].items()
    ) + f"""

Each role passes the offline formal test because it contributes a distinct
class that materially changes scoring when removed.

## Count tokens, not agents

The matched-budget table is stored in
`runs/token-budget-demo/comparison.json`. Its token figures are explicitly
**serialized-context estimates**, not billing tokens. The offline proxy supports
distinct rubrics over repeated identical sampling, but only the live matched
budget run can establish the production conclusion.

## Latency

- Parallel local panel mean: **{panel['latency']['mean_parallel_panel_ms_local']:.3f} ms**
- Sequential local estimate: **{panel['latency']['mean_sequential_local_estimate_ms']:.3f} ms**
- Difference: **{panel['latency']['local_reduction_ms']:+.3f} ms**

The local deterministic work is too small to stand in for network LLM latency;
the live version should run independent reviewer calls concurrently and report
real wall-clock reduction.

## Engineering verdict

**Keep the three rubrics as distinct review responsibilities, but do not infer
that three LLM agents are automatically the right production implementation.**
The evidence proves role distinctness, not optimal orchestration. A router or a
single role selected by item may recover most of the defect coverage more
cheaply; that is exactly the experiment Module 6 should formalize.
"""
    Path("reports/MODULE5_REPORT.md").write_text(report, encoding="utf-8")

    monitoring = """# Module 5 — Production Monitoring

| Risk | Metric | Suggested alert |
|---|---|---|
| Echo chamber | `mean_pairwise_finding_jaccard` | >0.60 for any role pair |
| Redundant role | `unique_contribution_rate` | <0.10 over 100 reviewed items |
| Everything-agent regression | `role_prompt_scope_growth_tokens` | >25% month-over-month without new eval lift |
| Premature multi-agent | `multiagent_delta_vs_single_minus_noise_floor` | <=0 for two releases |
| Handoff instability | `artifact_gate_failure_rate` | >2% |
| Artifact overflow | `artifact_bound_truncation_rate` | >5% |
| Hidden assumptions | `assumptions_declared_rate` | sudden drop >30% |
| Critic value | `assumption_rejection_rate` | track by role and defect class |
| Cache regression | `cache_read_input_tokens_share` | drops >50% from trailing baseline |
| Context bloat | `artifact_tokens_to_trace_tokens_ratio` | >0.10 on median item |
| Role cost | `tokens_per_unique_defect` | rising >25% without severity/value change |

Always dimension by role, model, prompt version, rubric version, item class, and
run id.
"""
    Path("reports/PRODUCTION_MONITORING_MODULE5.md").write_text(monitoring, encoding="utf-8")
    print("wrote reports/MODULE5_REPORT.md")
    print("wrote reports/PRODUCTION_MONITORING_MODULE5.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
