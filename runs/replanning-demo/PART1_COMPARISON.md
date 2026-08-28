# Lab 4.2 Part 1 — Replan Comparison (Offline Controlled Demo)

> Token figures are **estimated context tokens**, not Anthropic API usage.

| Metric | naive | preserving |
|---|---:|---:|
| Mean score | 100.0% | 100.0% |
| Actual Anthropic tokens | n/a | n/a |
| Actual cost | n/a | n/a |
| Estimated context tokens | 50791 | 45643 |
| Mean steps executed | 6.00 | 5.00 |
| **Duplicated step executions** | **10** | **0** |
| **Side-effect count** | **20** | **10** |
| Mean latency (ms) | 1.626 | 1.264 |
| Items exceeding total-step bound | 0 | 0 |

The controlled failure occurs after `s0` succeeds. The naive variant receives no successful artifacts and re-executes `s0`; the preserving variant receives `s0` and resumes from the failed evidence step.
