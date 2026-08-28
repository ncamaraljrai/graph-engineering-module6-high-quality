# Fallback Comparison — SIMULATED DEMO

| Failure | Config | Completion | Fallback | Ungrounded | Mean calls | Confirm reject |
|---|---|---:|---:|---:|---:|---:|
| none | implicit | 100% | 0% | 0% | 1.00 | 0% |
| none | explicit | 100% | 0% | 0% | 1.00 | 0% |
| rate_limit | implicit | 60% | 0% | 60% | 1.00 | 0% |
| rate_limit | explicit | 100% | 100% | 0% | 4.00 | 0% |
| timeout | implicit | 40% | 0% | 40% | 1.00 | 0% |
| timeout | explicit | 100% | 100% | 0% | 4.00 | 0% |
| auth | implicit | 80% | 0% | 80% | 1.00 | 0% |
| auth | explicit | 100% | 100% | 0% | 2.00 | 0% |
| empty | implicit | 70% | 0% | 70% | 1.00 | 100% |
| empty | explicit | 100% | 100% | 0% | 2.00 | 50% |
| garbage | implicit | 60% | 0% | 60% | 1.00 | 100% |
| garbage | explicit | 100% | 100% | 0% | 2.00 | 50% |
