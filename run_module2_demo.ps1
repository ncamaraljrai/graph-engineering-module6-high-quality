$ErrorActionPreference = "Stop"

Write-Host "### Offline tests"
python -m unittest discover -s tests -v

Write-Host "`n### Lab 2.1 demo"
python -m evals.run_reflection --backend demo

Write-Host "`n### Lab 2.2 failure-mode injection demo"
python -m evals.run_failure_injection

Write-Host "`n### Reports"
python -m evals.diagnostics

Write-Host "`nDone. See:"
Write-Host "  runs\reflection-demo\summary.json"
Write-Host "  runs\failure-injection-demo\COMPARATIVE_TABLE.md"
Write-Host "  reports\MODULE2_REPORT.md"
Write-Host "  reports\PRODUCTION_MONITORING.md"
