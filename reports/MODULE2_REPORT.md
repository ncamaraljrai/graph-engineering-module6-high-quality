# Module 2 — Reflection Report

> **Measurement status:** `SIMULATED_DEMO`. This report is generated
> from the deterministic offline demonstration so the artifact tree can be
> inspected without an API key. Replace demo metrics with live measurements
> before presenting quality/cost claims.

## Lab 2.1 result

- Demo baseline mean: **52.0%**
- Demo reflection mean: **100.0%**
- Demo delta: **+48.0%**
- Noise floor: **not claimed in demo mode**
- Mean iterations: **1.32**
- Mechanical gate failure fraction: **10.8%**
- Non-monotonicity rate: **0.0%**
- Cached-token counter: **14000 demo tokens**
- API cost: **not measured in demo mode**

### Verdict

The demo proves the control flow, artifact recording, scoring, best-draft
selection, gate ordering, and failure-injection instrumentation. It does **not**
prove production lift. Production lift is demonstrated only when a real
reflection delta exceeds the real Module 1 noise floor.

## Diagnostic findings

1. **Stopping distribution:** `{'satisfaction-at-2': 8, 'satisfaction-at-1': 17}`.
2. **Evaluator audit:** demo critiques explicitly identify missing supported
   findings via `RQ6`; inspect any five `iter-*.json` files end-to-end.
3. **Per-iteration scoring:** every result stores `scores_by_iteration`, making
   non-monotonic revision directly observable.
4. **Issue clustering:** {'RQ6': 8}. If one criterion dominates real
   first-draft critiques, the next change belongs in the generator prompt.

## Next change

After obtaining live results, first fix any generator-prompt defect that
dominates first-draft issue clusters. Do not increase iteration count until the
stored score curves show that more rounds are the binding constraint.
