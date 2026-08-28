$ErrorActionPreference = "Stop"
if (-not $env:ANTHROPIC_API_KEY) {
    throw "Set ANTHROPIC_API_KEY before running live measurements."
}
python -m evals.run_planning_live
python -m evals.run_cache_ablation_live
