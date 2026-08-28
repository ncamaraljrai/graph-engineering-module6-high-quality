# Baseline run artifacts

This directory intentionally contains no fabricated API results.

After authentication, run:

```powershell
python -m evals.run_baseline --run-name run1 --effort low
python -m evals.run_baseline --run-name run2 --effort low
python -m evals.analyze_baselines
```

Expected generated files:

- `run1/<item-id>.json`
- `run2/<item-id>.json`
- `summary-run1.json`
- `summary-run2.json`
- root-level `BASELINE_REPORT.md`
