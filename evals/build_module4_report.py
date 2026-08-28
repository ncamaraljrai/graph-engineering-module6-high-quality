"""Generate Module 4 reports from the executed offline artifacts."""

from __future__ import annotations
import json
from pathlib import Path


def pct(x): return "n/a" if x is None else f"{x:.1%}"


def main() -> int:
    s = json.loads(Path("runs/planning-demo/summary.json").read_text())
    part1 = json.loads(Path("runs/replanning-demo/comparison.json").read_text())
    p1a = json.loads(Path("runs/replanning-demo/analysis.json").read_text())
    part2 = json.loads(Path("runs/retry-sweep-demo/sweep.json").read_text())
    p2a = json.loads(Path("runs/retry-sweep-demo/analysis.json").read_text())
    p3 = json.loads(Path("runs/escalation-quality-demo/assessment.json").read_text())
    quotes = json.loads(Path("runs/replanning-demo/plan-quotes.json").read_text())

    naive = next(x for x in part1 if x["variant"] == "naive")
    preserving = next(x for x in part1 if x["variant"] == "preserving")

    report = f"""# Module 4 — Planning Report

## Measurement status

The included executable evidence is **OFFLINE_PLANNING_DEMO**. The tool and
evidence-refinement stages truly execute against the frozen 25-item dataset,
but plan generation/failure injection are deterministic so the harness can be
verified without an API key. No Anthropic token, cache, cost, latency, or model
plan-validity number is fabricated.

## Candidate subset

Only **{s['planning_candidate_n']}/{s['dataset_n']} ({s['planning_candidate_fraction']:.0%})**
items are plausible planning candidates: the five hard cases. This is below one
quarter of the set. The dataset is dominated by compact single-file reviews,
so the default architectural conclusion is already **route most items away
from planning**.

## Lab 4.1 — Quality

| Metric | Offline result |
|---|---:|
| Tools mean, full set | {s['quality']['tools_full_mean']:.1%} |
| Planning-harness mean, full set | {s['quality']['planning_full_mean']:.1%} |
| Delta vs tools, full set | {s['quality']['delta_vs_tools_full']:+.1%} |
| Tools mean, candidate subset | {s['quality']['tools_candidate_mean']:.1%} |
| Planning-harness mean, candidate subset | {s['quality']['planning_candidate_mean']:.1%} |
| Delta vs tools, candidate subset | {s['quality']['delta_vs_tools_candidate']:+.1%} |
| Baseline / reflection / noise floor | requires authenticated prior-stage runs |

The apparent offline lift comes from decomposing review into candidate
generation followed by deterministic evidence confirmation. It does **not**
establish that autonomous plan generation earns its cost. A fixed chain can
express this exact sequence and should be tested first.

## Plan health

- First-attempt validity in the controlled injection: **{s['plan_health']['first_attempt_plan_validity_rate']:.1%}**.
- Violation types: `{s['plan_health']['validation_violation_distribution']}`.
- Mean executed steps: **{s['plan_health']['mean_steps_executed']:.2f}**.
- Step success rate: **{s['plan_health']['step_success_rate']:.1%}**.
- Replan rate: **{s['plan_health']['replan_rate']:.1%}**.
- Escalation rate: **{s['plan_health']['escalation_rate']:.1%}**.
- Plan abandonments after two invalid revisions: `{s['plan_health']['planning_abandoned_items']}`.

Every initial plan is validated before execution. Invalid plans receive the
specific violation and at most two revisions; the third invalid state falls
back to the Module 3 tool path.

## Cost engineering

All three required controls are in the implementation:

1. per-plan bound = **6** and global execution bound = **10**;
2. `StepArtifact` bounds the volatile produced value to roughly 300 tokens;
3. the live backend places objective/plan/tool definitions in cacheable stable
   prefixes and records `cache_read_input_tokens`.

The offline summary records **{s['cost']['offline_estimated_context_tokens']}**
estimated context-token units solely as a relative engineering signal. Actual
USD cost, cost multiple versus direct call, cost per point, and five-item cache
saving are intentionally left unclaimed until `run_planning_live.py` and
`run_cache_ablation_live.py` are run with credentials.

## Verdict

**I would not ship autonomous planning globally for this task.** The candidate
subset is only 20%, and the useful offline decomposition is fixed enough to be
a chain. I would route easy/medium snippets to the Module 3 tool pipeline and
test a fixed evidence-confirmation chain on hard items. Planning earns
promotion only if its live candidate-subset lift exceeds the Module 1 noise
floor and its measured cost multiple is acceptable.

---

# Lab 4.2 — Replanning Under Failure

## Part 1: preserving vs naive

| Metric | naive | preserving |
|---|---:|---:|
| Mean score | {naive['mean_score']:.1%} | {preserving['mean_score']:.1%} |
| Estimated context tokens | {naive['estimated_context_tokens']} | {preserving['estimated_context_tokens']} |
| Mean steps | {naive['mean_steps_executed']:.2f} | {preserving['mean_steps_executed']:.2f} |
| **Duplicated executions** | **{naive['duplicated_step_executions']}** | **{preserving['duplicated_step_executions']}** |
| **Side-effect count** | **{naive['side_effect_count']}** | **{preserving['side_effect_count']}** |

The naive variant re-executed **{naive['duplicated_step_executions']}** already
successful steps. The controlled side-effect counter therefore ran
**{naive['side_effect_count']}** times versus **{preserving['side_effect_count']}**
for preserving. Estimated duplicated context was
**{p1a['estimated_context_token_duplication']}** units
({p1a['estimated_context_token_duplication_fraction']:.1%} of naive context).

No duplicated deterministic step produced a different value in this run. That
does not remove the correctness hazard: a real write, external API, clock read,
or non-deterministic query can differ on re-execution.

### Side-by-side replan evidence

**Naive replan receives:**
```json
{json.dumps(quotes['naive']['received_successful_results'], indent=2)[:1200]}
```

**Preserving replan receives:**
```json
{json.dumps(quotes['preserving']['received_successful_results'], indent=2)[:1200]}
```

The preserving replan has the successful `s0` artifact and therefore skips
repeating that work.

## Part 2: retry-threshold sweep

| Threshold | Score | Est. context tokens | Escalation rate | Resolved attempts |
|---:|---:|---:|---:|---|
""" + "\n".join(
        f"| {x['threshold']} | {x['mean_score']:.1%} | "
        f"{x['estimated_context_tokens']} | {x['escalation_rate']:.1%} | "
        f"`{x['resolved_on_attempt_n']}` |"
        for x in part2
    ) + f"""

The knee is **2 attempts**. Threshold 1 escalates
**{p2a['threshold_1_items_escalated_that_one_retry_would_fix']}** transient items
that one retry fixes. At thresholds 3 and 5 there is no additional quality
because **{p2a['fraction_eventual_successes_on_attempt_3_or_later']:.1%}** of
eventual successes occur on attempt 3 or later; the extra work is spent only
on persistent failures.

**Recommended threshold: 2.**

## Part 3: escalation quality

Five escalated outputs were audited against the required properties:

- explicitly names incomplete work;
- avoids claims that depend on the failed step;
- tells a human what to do next.

All-three pass rate: **{p3['all_three_properties_pass_rate']:.1%}**.
Silent-synthesis defects: **{p3['silent_synthesis_defects']}**.

### One-sentence conclusion

**The controlled data supports the two-strikes rule on this task: one retry
recovers every transient success, while third and later attempts add cost but
no quality.**
"""
    Path("reports/MODULE4_REPORT.md").write_text(report, encoding="utf-8")

    monitoring = """# Module 4 — Production Monitoring

| Risk | Metric | Suggested alert |
|---|---|---|
| Over-planning | `planning_steps_on_router_simple_items` | >1% of router-simple items |
| Plan-execution gap | `first_plan_unknown_tool_or_unsatisfied_input_rate` | >5% over 100 plans |
| Cascading failure | `criterion_rejection_after_tool_success_rate` | >5% or 2× trailing baseline |
| Unbounded replanning | `replan_without_completion_progress_rate` | >10% |
| Naive work loss | `duplicated_successful_step_execution_rate` | >0% for side-effecting steps |
| Excessive escalation | `same_step_second_failure_rate` | >10% by tool/step |
| Hidden gap | `escalated_output_missing_gap_disclosure_rate` | >0% |
| Cost blowout | `planning_cost_multiple_vs_direct` | >10× unless lift clears approved ROI |
| Cache regression | `cache_read_input_tokens_share` | drops >50% from 7-day baseline |
| Router opportunity | `planning_candidate_fraction` | <25% => default route most items away |

Dashboard dimensions: model, prompt version, plan schema version, tool, step id,
candidate/non-candidate, failure code, replan strategy, and run id.
"""
    Path("reports/PRODUCTION_MONITORING.md").write_text(monitoring, encoding="utf-8")
    print("wrote reports/MODULE4_REPORT.md")
    print("wrote reports/PRODUCTION_MONITORING.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
