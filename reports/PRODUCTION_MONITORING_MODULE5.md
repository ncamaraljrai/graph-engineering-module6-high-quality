# Module 5 — Production Monitoring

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
