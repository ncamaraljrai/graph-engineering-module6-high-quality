# Module 4 — Production Monitoring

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
