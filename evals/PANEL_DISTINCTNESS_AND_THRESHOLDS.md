# Panel Distinctness Declaration — written before measurement

| Pair | Defect X catches that Y need not |
|---|---|
| Correctness vs Security | off-by-one/index failure is correctness; SQL injection is security |
| Correctness vs Robustness | missing return is correctness; deadlock is robustness |
| Security vs Robustness | SSRF/unsafe deserialization is security; unbounded retry is robustness |

Pre-declared echo-chamber thresholds:
- pairwise Jaccard > **0.60** => roles are largely redundant;
- unique contribution < **0.10** => role is not earning its cost;
- high triple overlap is treated as a warning that all roles focus on easy defects.

These thresholds are fixed before the panel run.
