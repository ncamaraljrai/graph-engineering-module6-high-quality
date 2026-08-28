# Module 4 — Planning Report

## Measurement status

The included executable evidence is **OFFLINE_PLANNING_DEMO**. The tool and
evidence-refinement stages truly execute against the frozen 25-item dataset,
but plan generation/failure injection are deterministic so the harness can be
verified without an API key. No Anthropic token, cache, cost, latency, or model
plan-validity number is fabricated.

## Candidate subset

Only **5/25 (20%)**
items are plausible planning candidates: the five hard cases. This is below one
quarter of the set. The dataset is dominated by compact single-file reviews,
so the default architectural conclusion is already **route most items away
from planning**.

## Lab 4.1 — Quality

| Metric | Offline result |
|---|---:|
| Tools mean, full set | 81.3% |
| Planning-harness mean, full set | 100.0% |
| Delta vs tools, full set | +18.7% |
| Tools mean, candidate subset | 60.0% |
| Planning-harness mean, candidate subset | 100.0% |
| Delta vs tools, candidate subset | +40.0% |
| Baseline / reflection / noise floor | requires authenticated prior-stage runs |

The apparent offline lift comes from decomposing review into candidate
generation followed by deterministic evidence confirmation. It does **not**
establish that autonomous plan generation earns its cost. A fixed chain can
express this exact sequence and should be tested first.

## Plan health

- First-attempt validity in the controlled injection: **80.0%**.
- Violation types: `{'unknown_tool': 1, 'dangling_dependency': 1, 'step_bound': 1, 'cycle': 2, 'forward_dependency': 2}`.
- Mean executed steps: **4.00**.
- Step success rate: **100.0%**.
- Replan rate: **0.0%**.
- Escalation rate: **0.0%**.
- Plan abandonments after two invalid revisions: `[]`.

Every initial plan is validated before execution. Invalid plans receive the
specific violation and at most two revisions; the third invalid state falls
back to the Module 3 tool path.

## Cost engineering

All three required controls are in the implementation:

1. per-plan bound = **6** and global execution bound = **10**;
2. `StepArtifact` bounds the volatile produced value to roughly 300 tokens;
3. the live backend places objective/plan/tool definitions in cacheable stable
   prefixes and records `cache_read_input_tokens`.

The offline summary records **84818**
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
| Mean score | 100.0% | 100.0% |
| Estimated context tokens | 50791 | 45643 |
| Mean steps | 6.00 | 5.00 |
| **Duplicated executions** | **10** | **0** |
| **Side-effect count** | **20** | **10** |

The naive variant re-executed **10** already
successful steps. The controlled side-effect counter therefore ran
**20** times versus **10**
for preserving. Estimated duplicated context was
**5148** units
(10.1% of naive context).

No duplicated deterministic step produced a different value in this run. That
does not remove the correctness hazard: a real write, external API, clock read,
or non-deterministic query can differ on re-execution.

### Side-by-side replan evidence

**Naive replan receives:**
```json
[]
```

**Preserving replan receives:**
```json
[
  {
    "step_id": "s0",
    "status": "success",
    "produced_name": "risk_scope",
    "produced_value": "correctness",
    "summary": "Risk scope: correctness",
    "success_criterion": "risk_scope names at least one concrete review focus",
    "criterion_met": true,
    "tool_name": null,
    "attempt": 1
  }
]
```

The preserving replan has the successful `s0` artifact and therefore skips
repeating that work.

## Part 2: retry-threshold sweep

| Threshold | Score | Est. context tokens | Escalation rate | Resolved attempts |
|---:|---:|---:|---:|---|
| 1 | 20.0% | 18674 | 80.0% | `{'1': 2}` |
| 2 | 50.0% | 34017 | 50.0% | `{'2': 3, '1': 2}` |
| 3 | 50.0% | 40713 | 50.0% | `{'2': 3, '1': 2}` |
| 5 | 50.0% | 55462 | 50.0% | `{'2': 3, '1': 2}` |

The knee is **2 attempts**. Threshold 1 escalates
**3** transient items
that one retry fixes. At thresholds 3 and 5 there is no additional quality
because **0.0%** of
eventual successes occur on attempt 3 or later; the extra work is spent only
on persistent failures.

**Recommended threshold: 2.**

## Part 3: escalation quality

Five escalated outputs were audited against the required properties:

- explicitly names incomplete work;
- avoids claims that depend on the failed step;
- tells a human what to do next.

All-three pass rate: **100.0%**.
Silent-synthesis defects: **0**.

### One-sentence conclusion

**The controlled data supports the two-strikes rule on this task: one retry
recovers every transient success, while third and later attempts add cost but
no quality.**
