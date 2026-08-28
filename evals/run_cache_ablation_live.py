"""Run the required five-item live caching ablation.

Requires ANTHROPIC_API_KEY. Runs the same five frozen planning candidates with
cache on and off, then compares real input/cache tokens, cost, and latency.
"""

from __future__ import annotations
import json, subprocess, sys
from pathlib import Path


def main() -> int:
    cfg = json.loads(Path("evals/planning_candidates.json").read_text(encoding="utf-8"))
    n = len(cfg["planning_candidates"])
    if n != 5:
        raise SystemExit("This ablation expects the five-item candidate subset.")

    commands = [
        [sys.executable, "-m", "evals.run_planning_live",
         "--limit", "5", "--out-root", "runs/cache-ablation/on"],
        [sys.executable, "-m", "evals.run_planning_live",
         "--limit", "5", "--disable-cache", "--out-root", "runs/cache-ablation/off"],
    ]
    for cmd in commands:
        subprocess.run(cmd, check=True)

    on = json.loads(Path("runs/cache-ablation/on/summary-live.json").read_text())
    off = json.loads(Path("runs/cache-ablation/off/summary-live.json").read_text())
    result = {
        "cache_on": on,
        "cache_off": off,
        "cost_saving_usd": off["total_cost_usd"] - on["total_cost_usd"],
        "latency_saving_ms_mean": off["mean_latency_ms"] - on["mean_latency_ms"],
        "cache_read_nonzero": on["cache_read_input_tokens"] > 0,
    }
    Path("runs/cache-ablation/comparison.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
