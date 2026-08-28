$ErrorActionPreference = "Stop"

Write-Host "### Module 3 prerequisite offline tool measurement"
python -m evals.run_tools_demo

Write-Host "`n### All tests"
python -m unittest discover -s tests -v

Write-Host "`n### Lab 4.1 planning demo"
python -m evals.run_planning_demo

Write-Host "`n### Lab 4.2 Part 1"
python -m evals.run_replan_experiment

Write-Host "`n### Lab 4.2 Part 2"
python -m evals.run_retry_sweep

Write-Host "`n### Lab 4.2 Part 3"
python -m evals.assess_escalations

Write-Host "`n### Reports"
python -m evals.build_module4_report

Write-Host "`nModule 4 offline evidence complete."
