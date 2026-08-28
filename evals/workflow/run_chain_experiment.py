"""Lab 6.1 Part 1: ungated versus gated chain."""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from agents.workflow.chain import GatedChain
from evals.score import score_item


def load_cases():
    return [
        json.loads(x) for x in Path("evals/dataset.jsonl").read_text(
            encoding="utf-8"
        ).splitlines() if x.strip()
    ]


def main() -> int:
    cases = load_cases()
    modes = {}
    for mode in ["ungated", "gated"]:
        chain = GatedChain(mode=mode, out_root="runs/chain")
        rows = []
        for case in cases:
            r = chain.run(case, inject_controlled_faults=True)
            r["score"] = float(score_item(case["expected"], r["output"])["score"])
            rows.append(r)
        modes[mode] = rows

    ungated = modes["ungated"]
    gated = modes["gated"]

    fired_ids = {r["case_id"] for r in ungated if r["gate_would_fire"]}
    silent = [
        r for r in ungated
        if r["case_id"] in fired_ids and r.get("confident_output") and r["score"] < 1.0
    ]
    rescued = [
        g for g in gated
        if g["case_id"] in fired_ids
        and g["score"] > next(u["score"] for u in ungated if u["case_id"] == g["case_id"])
    ]

    def summarize(rows):
        return {
            "mean_score": statistics.mean(r["score"] for r in rows),
            "items_gate_would_fire": sum(r["gate_would_fire"] for r in rows),
            "gate_firing_ids": [r["case_id"] for r in rows if r["gate_would_fire"]],
            "confident_outputs_on_gate_items": sum(
                r.get("confident_output", False) and r["gate_would_fire"] for r in rows
            ),
            "explicit_failures": sum(r["explicit_failed"] for r in rows),
            "fallback_count": sum(r["fallbacks"] for r in rows),
            "mean_latency_ms_local": statistics.mean(r["latency_ms"] for r in rows),
            "relative_cost_units": (
                len(rows) * 3.0 + sum(r["fallbacks"] for r in rows) * 1.0
            ),
        }

    example = silent[0]
    example_trace = example["trace"]
    worked = {
        "case_id": example["case_id"],
        "input": next(c for c in cases if c["id"] == example["case_id"])["input"],
        "ungated_trace": example_trace,
        "gate_complaint": [
            x["gate"]["violations"] for x in example_trace
            if "gate" in x and not x["gate"]["passed"]
        ],
        "ungated_final_output": example["output"],
        "ungated_score": example["score"],
        "gated_final_output": next(g for g in gated if g["case_id"] == example["case_id"])["output"],
        "gated_score": next(g for g in gated if g["case_id"] == example["case_id"])["score"],
    }

    summary = {
        "measurement_status": "OFFLINE_CONTROLLED_GATED_CHAIN",
        "warning": (
            "Four plausible risk-classification omissions are deliberately injected "
            "to measure visible-early vs silent-late behavior. Scores and gates are "
            "actual deterministic execution; cost units are relative, not USD."
        ),
        "n": len(cases),
        "ungated": summarize(ungated),
        "gated": summarize(gated),
        "silent_late_failures": len(silent),
        "silent_late_failure_rate_full_set": len(silent) / len(cases),
        "silent_late_failure_rate_among_gate_items": (
            len(silent) / len(fired_ids) if fired_ids else 0.0
        ),
        "silent_late_case_ids": [r["case_id"] for r in silent],
        "items_rescued_by_fallback": len(rescued),
        "rescued_case_ids": [r["case_id"] for r in rescued],
        "worked_example": worked,
        "live_cost_usd": None,
        "live_cache_read_input_tokens_by_stage": None,
    }
    Path("runs/chain/summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    Path("runs/chain/worked-example.json").write_text(
        json.dumps(worked, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
