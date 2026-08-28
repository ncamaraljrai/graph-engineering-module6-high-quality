# Module 6 — Lab 6.2 Report: Parallelization and Orchestrator Bottleneck

## Part 1 — Sectioning

| Metric | Sequential | Sectioned |
|---|---:|---:|
| Mean wall-clock latency | 20.478 ms | 8.708 ms |
| p95 latency | 22.644 ms | 10.380 ms |
| Est. serialized artifact tokens | 5515 | 5515 |
| Mean score | 100.0% | 100.0% |

The offline concurrency proof uses a declared 6ms I/O wait per worker because
local deterministic functions are otherwise sub-millisecond. It demonstrates
sectioning mechanics, not provider network latency.

## Voting diversity

| Mechanism | Score | Pairwise agreement | Unique contribution | Score Δ vs N=1 |
|---|---:|---:|---|---:|
| repeat | 36.0% | 1.000 | `[0.0, 0.0, 0.0]` | +0.0% |
| rubrics | 100.0% | 0.333 | `[0.36, 0.32, 0.32]` | +64.0% |
| evidence | 100.0% | 0.333 | `[1.0, 0.0, 0.0]` | +0.0% |

Repeat has high agreement and no genuine diversity. Distinct rubrics/evidence
create different error distributions.

## Aggregation rules

| Rule | Mean score | Precision | Recall |
|---|---:|---:|---:|
| Majority | 0.0% | 0.0% | 0.0% |
| Union | 100.0% | 100.0% | 100.0% |
| Intersection | 0.0% | 0.0% | 0.0% |
| Best-by-score | 100.0% | 100.0% | 100.0% |

**Best-by-score beats majority: True.**
The offline best-by-score experiment uses benchmark oracle scoring; production
selection needs a non-oracle reliable scorer.

## Part 2 — Orchestrator bottleneck

| Team size | Mode | Mean orchestrator input tokens (est.) | Score | Context errors | Compactions |
|---:|---|---:|---:|---:|---:|
| 3 | artifact | 758 | 100.0% | 0 | 0 |
| 3 | transcript | 19943 | 100.0% | 0 | 0 |
| 5 | artifact | 1216 | 100.0% | 0 | 0 |
| 5 | transcript | 33188 | 100.0% | 0 | 0 |
| 10 | artifact | 2364 | 100.0% | 0 | 0 |
| 10 | transcript | 66358 | 100.0% | 0 | 0 |
| 20 | artifact | 4662 | 100.0% | 0 | 0 |
| 20 | transcript | 133161 | 100.0% | 0 | 0 |

Transcript/artifact token-slope ratio:
**29.0×**.

### Seeded-finding survival (3 runs/cell)

| Team size | Artifact | Transcript |
|---:|---:|---:|
| 3 | 100% | 100% |
| 5 | 100% | 100% |
| 10 | 100% | 0% |
| 20 | 100% | 0% |

Transcript mode first drops the distinctive seeded finding at team size
**10** in this controlled
harness. It raises **no runtime context error** at that point; the omission is
silent. Artifact mode preserves the seed at every tested size.

### Fixes at 20 workers

| Fix | Top-level input tokens (est.) | Seed survived |
|---|---:|---:|
| Bounded artifacts | 4662 | True |
| Hierarchical synthesis | 199 | True |
| Shared store | 94 | True |

## Transition argument

In this controlled harness, transcript handoffs stop being sufficient at team size 10: the seeded finding begins disappearing with no runtime error. Bounded artifacts remain stable; hierarchical synthesis and a shared store restore survival while sharply reducing top-level context. This is the concrete trigger for externalized shared state.

The shared JSONL store is intentionally crude. It is a preview of externalized
state, not a graph database; the proper graph stage comes later.
