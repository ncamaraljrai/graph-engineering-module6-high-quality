"""Run Lab 5.1 offline role-separated generator–critic pair."""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from agents.gen_critic import run_gen_critic
from agents.offline_multiagent_roles import OfflineGenerator, OfflineCritic


def load_jsonl(path):
    return [
        json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]


def _module2_summary():
    p = Path("runs/reflection-demo/summary.json")
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def run(adversarial: bool, out_root: str) -> dict:
    root = Path(".").resolve()
    cases = load_jsonl("evals/dataset.jsonl")
    gen = OfflineGenerator()
    crit = OfflineCritic(adversarial=adversarial)
    results = [
        run_gen_critic(
            project_root=root, case=case, generator=gen, critic=crit,
            out_root=Path(out_root), max_iterations=3
        )
        for case in cases
    ]
    m2 = _module2_summary()

    summary = {
        "measurement_status": (
            "OFFLINE_GEN_CRITIC_DEMO_ADVERSARIAL"
            if adversarial else "OFFLINE_GEN_CRITIC_DEMO_NEUTRAL"
        ),
        "n": len(results),
        "mean_score": statistics.mean(r["best_score"] for r in results),
        "accept_at_iteration_1_rate": sum(r["accept_at_1"] for r in results) / len(results),
        "mean_iterations": statistics.mean(r["iterations"] for r in results),
        "blocking_defects_found_per_item": statistics.mean(
            r["blocking_defects_found"] for r in results
        ),
        "assumptions_declared_per_item": statistics.mean(
            r["assumptions_declared"] for r in results
        ),
        "assumptions_rejected_per_item": statistics.mean(
            r["assumptions_rejected"] for r in results
        ),
        "gate_failure_rate": statistics.mean(r["gate_failure_rate"] for r in results),
        "module2_reflection_demo": {
            "mean_score": m2.get("reflection_mean") if m2 else None,
            "accept_proxy": (
                m2.get("stopping_distribution", {}).get("satisfaction-at-1", 0) /
                m2.get("n", 1)
                if m2 else None
            ),
            "mean_iterations": m2.get("mean_iterations") if m2 else None,
        },
        "live_token_metrics": None,
        "live_cached_tokens": None,
        "live_cost_usd": None,
        "noise_floor": None,
        "lift_vs_module2_demonstrated": None,
        "note": (
            "Offline deterministic evidence demonstrates architecture and stance "
            "effects; API token/cost/cache and live lift require authenticated runs."
        ),
    }
    Path(out_root).mkdir(parents=True, exist_ok=True)
    (Path(out_root) / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


def main() -> int:
    adv = run(True, "runs/gen-critic-demo")
    neutral = run(False, "runs/gen-critic-neutral-demo")
    ablation = {
        "measurement_status": "OFFLINE_STANCE_ABLATION",
        "adversarial": adv,
        "neutral": neutral,
        "delta_accept_at_1": (
            adv["accept_at_iteration_1_rate"] - neutral["accept_at_iteration_1_rate"]
        ),
        "delta_blocking_per_item": (
            adv["blocking_defects_found_per_item"] - neutral["blocking_defects_found_per_item"]
        ),
        "delta_mean_score": adv["mean_score"] - neutral["mean_score"],
    }
    Path("runs/gen-critic-demo/stance-ablation.json").write_text(
        json.dumps(ablation, indent=2), encoding="utf-8"
    )
    print(json.dumps(ablation, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
