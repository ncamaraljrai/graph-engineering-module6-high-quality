$ErrorActionPreference = "Stop"

Write-Host "### Module 6 tests"
python -m unittest discover -s tests -v

Write-Host "`n### Lab 6.1 chain"
python -m evals.workflow.run_chain_experiment

Write-Host "`n### Lab 6.1 router"
python -m evals.workflow.run_router_experiment

Write-Host "`n### Lab 6.2 parallelization/voting"
python -m evals.workflow.run_parallel_experiments

Write-Host "`n### Lab 6.2 orchestrator bottleneck"
python -m evals.workflow.run_orchestrator_experiment

Write-Host "`n### Reports"
python -m evals.workflow.build_reports

Write-Host "`nModule 6 offline evidence complete."
