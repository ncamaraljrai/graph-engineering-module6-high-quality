# Graph Engineering — Module 6: Workflow Patterns

Cumulative Track A project carrying forward Modules 1–5.

Implemented:

- Lab 6.1 — Gated Chain + Calibrated Router
- Lab 6.2 — Sectioning, Voting + Orchestrator Bottleneck

## Run the offline evidence

```powershell
python -m unittest discover -s tests -v
python -m evals.workflow.run_chain_experiment
python -m evals.workflow.run_router_experiment
python -m evals.workflow.run_parallel_experiments
python -m evals.workflow.run_orchestrator_experiment
python -m evals.workflow.build_reports
```

Or:

```powershell
.\run_module6_demo.ps1
```

## Measurement integrity

The package makes three kinds of claims and labels them separately:

1. **Actual deterministic execution:** gates, route outputs, scores, set overlap,
   aggregation, traces, shared-store queries.
2. **Controlled experiments:** injected risk omission, 6ms I/O wait for
   sectioning, 35k-token attention scan for bottleneck reproduction.
3. **Live-provider measurements:** intentionally blank until an authenticated
   run supplies real tokens, cache reads, USD cost, model confidence, and
   network latency.

No controlled/offline value is presented as an Anthropic/OpenAI live metric.
