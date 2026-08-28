$ErrorActionPreference = "Stop"

Write-Host "### Tests"
python -m unittest discover -s tests -v

Write-Host "`n### Lab 5.1"
python -m evals.run_gen_critic_demo

Write-Host "`n### Lab 5.2 panel"
python -m evals.run_panel_demo

Write-Host "`n### Matched-budget offline proxy"
python -m evals.run_token_budget_demo

Write-Host "`n### Report"
python -m evals.build_module5_report

Write-Host "`nModule 5 offline evidence complete."
