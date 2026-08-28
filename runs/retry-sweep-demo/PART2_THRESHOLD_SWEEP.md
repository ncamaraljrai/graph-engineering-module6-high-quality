# Lab 4.2 Part 2 — Retry Threshold Sweep

> Cost is not fabricated. Offline context-token estimates are shown; authenticated USD cost remains `n/a`.

| Threshold | Mean score | Actual cost | Est. context tokens | Escalation rate | Resolved on attempt N |
|---:|---:|---:|---:|---:|---|
| 1 | 20.0% | n/a | 18674 | 80.0% | `{"1": 2}` |
| 2 | 50.0% | n/a | 34017 | 50.0% | `{"1": 2, "2": 3}` |
| 3 | 50.0% | n/a | 40713 | 50.0% | `{"1": 2, "2": 3}` |
| 5 | 50.0% | n/a | 55462 | 50.0% | `{"1": 2, "2": 3}` |

**Recommendation:** threshold **2**. All eventual successes in this controlled experiment occurred on attempts 1–2; extra attempts only increased work on persistent failures.
