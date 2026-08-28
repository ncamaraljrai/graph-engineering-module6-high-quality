$ErrorActionPreference = "Stop"
python -m unittest discover -s tests -v
python -m evals.run_protocol_demo
python -m evals.run_tools_demo
python -m evals.run_fallbacks_demo
python -m evals.run_permission_boundary
Write-Host "Done. See runs/tools-demo, runs/fallback-demo, runs/audit.jsonl, reports/."
