# Module 5 — Multi-Agent Collaboration Report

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
| Mean score | 100.0% | 100.0% |
| Accept/satisfaction @ iteration 1 | 68.0% | 68.0% |
| Mean iterations | 1.32 | 1.32 |
| Blocking defects found/item | n/a | 0.28 |
| Assumptions declared/item | n/a | 1.32 |
| Assumptions rejected/item | n/a | 0.64 |
| Gate failure rate | n/a | 0.0% |
| Live tokens / cached tokens / cost | not measured | not measured |

The Module 2 deterministic demo already reaches its ceiling, so role separation
does **not** demonstrate score lift over that demo. Its measurable offline value
is diagnostic: explicit assumptions become reviewable and the adversarial role
rejects false trust assumptions on security-sensitive items.

## Stance ablation

| Metric | Adversarial critic | Neutral critic |
|---|---:|---:|
| Accept @ iteration 1 | 68.0% | 100.0% |
| Blocking defects/item | 0.28 | 0.00 |
| Mean final score | 100.0% | 68.0% |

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
| Correctness–Security Jaccard | 0.000 |
| Correctness–Robustness Jaccard | 0.000 |
| Security–Robustness Jaccard | 0.000 |
| Unique contribution — correctness | 36.0% |
| Unique contribution — security | 32.0% |
| Unique contribution — robustness | 32.0% |
| Defects found by all three | 0 |

The offline panel is not an echo chamber: the rubrics intentionally partition
error classes. This is exactly what the test is intended to verify.

## Formal keep/drop test

| Role | Unique defects | Score with | Score without | Δ | Verdict |
|---|---:|---:|---:|---:|---|
| Correctness | 9 | 100.0% | 64.0% | +36.0% | **keep** |
| Security | 8 | 100.0% | 68.0% | +32.0% | **keep** |
| Robustness | 8 | 100.0% | 68.0% | +32.0% | **keep** |

Each role passes the offline formal test because it contributes a distinct
class that materially changes scoring when removed.

## Count tokens, not agents

The matched-budget table is stored in
`runs/token-budget-demo/comparison.json`. Its token figures are explicitly
**serialized-context estimates**, not billing tokens. The offline proxy supports
distinct rubrics over repeated identical sampling, but only the live matched
budget run can establish the production conclusion.

## Latency

- Parallel local panel mean: **1.846 ms**
- Sequential local estimate: **0.738 ms**
- Difference: **-1.108 ms**

The local deterministic work is too small to stand in for network LLM latency;
the live version should run independent reviewer calls concurrently and report
real wall-clock reduction.

## Engineering verdict

**Keep the three rubrics as distinct review responsibilities, but do not infer
that three LLM agents are automatically the right production implementation.**
The evidence proves role distinctness, not optimal orchestration. A router or a
single role selected by item may recover most of the defect coverage more
cheaply; that is exactly the experiment Module 6 should formalize.
