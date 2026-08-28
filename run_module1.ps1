$ErrorActionPreference = "Stop"

Write-Host "### Offline validation"
python evals/validate_dataset.py
python -m unittest discover -s tests -v

Write-Host ""
Write-Host "### Lab 1.1 live API verification"
python verify_setup.py

Write-Host ""
Write-Host "### Lab 1.2 baseline run 1"
python -m evals.run_baseline --run-name run1 --effort low

Write-Host ""
Write-Host "### Lab 1.2 baseline run 2 (NO CHANGES)"
python -m evals.run_baseline --run-name run2 --effort low

Write-Host ""
Write-Host "### Noise floor and report"
python -m evals.analyze_baselines
