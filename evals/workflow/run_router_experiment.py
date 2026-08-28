"""Lab 6.1 Part 2: route cross-product, calibration, and value."""

from __future__ import annotations

import json
import statistics
import time
from collections import defaultdict
from pathlib import Path

from agents.workflow.router import (
    OfflineRouter, RELATIVE_COST, execute_route
)
from evals.score import score_item


ROUTES = ["simple", "standard", "complex", "other"]
CROSS_PRODUCT_IDS = [
    "item-001", "item-005", "item-009", "item-010", "item-014",
    "item-016", "item-019", "item-021", "item-022", "item-025",
]
OFFLINE_NOISE_FLOOR = 0.0  # deterministic scorer/run: no run-to-run noise.


def load_cases():
    return [
        json.loads(x) for x in Path("evals/dataset.jsonl").read_text(
            encoding="utf-8"
        ).splitlines() if x.strip()
    ]


def bucket(conf: float) -> str:
    if 0.5 <= conf < 0.7:
        return "0.5-0.7"
    if 0.7 <= conf < 0.8:
        return "0.7-0.8"
    if 0.8 <= conf < 0.9:
        return "0.8-0.9"
    if 0.9 <= conf <= 1.0:
        return "0.9-1.0"
    return "outside"


def main() -> int:
    root = Path(".").resolve()
    cases = load_cases()
    by_id = {c["id"]: c for c in cases}
    router = OfflineRouter()

    # Expensive truth table on exactly 10 items.
    cross = {}
    for cid in CROSS_PRODUCT_IDS:
        case = by_id[cid]
        rows = {}
        for route in ROUTES:
            output, latency = execute_route(route, case, root)
            rows[route] = {
                "score": float(score_item(case["expected"], output)["score"]),
                "relative_cost": RELATIVE_COST[route],
                "latency_ms_local": latency,
            }
        best_score = max(x["score"] for x in rows.values())
        eligible = [
            r for r in ROUTES
            if rows[r]["score"] >= best_score - OFFLINE_NOISE_FLOOR
        ]
        correct = min(eligible, key=lambda r: RELATIVE_COST[r])
        cross[cid] = {"routes": rows, "best_score": best_score,
                      "cheapest_within_noise_floor": correct}

    Path("runs/router/cross-product-10.json").write_text(
        json.dumps(cross, indent=2), encoding="utf-8"
    )

    # Calibration is evaluated on the cross-product subset.
    cal_rows = []
    bins = defaultdict(list)
    routing_errors = {"over_routing": 0, "under_routing": 0, "correct": 0}
    for cid in CROSS_PRODUCT_IDS:
        case = by_id[cid]
        raw = router.decide(case)
        applied = router.apply_threshold(raw)
        correct_route = cross[cid]["cheapest_within_noise_floor"]
        is_correct = applied.route == correct_route
        bins[bucket(raw.confidence)].append(is_correct)

        if is_correct:
            kind = "correct"
        elif RELATIVE_COST[applied.route] > RELATIVE_COST[correct_route]:
            kind = "over_routing"
        else:
            kind = "under_routing"
        routing_errors[kind] += 1

        cal_rows.append({
            "case_id": cid,
            "raw_decision": raw.model_dump(),
            "executed_decision": applied.model_dump(),
            "correct_route": correct_route,
            "routing_correct": is_correct,
            "error_type": kind,
        })

    calibration = []
    for name in ["0.5-0.7", "0.7-0.8", "0.8-0.9", "0.9-1.0"]:
        vals = bins.get(name, [])
        calibration.append({
            "bucket": name,
            "n": len(vals),
            "actual_accuracy": sum(vals)/len(vals) if vals else None,
        })

    # Full-set value comparison.
    configs = {"cheapest": [], "expensive": [], "routed": []}
    route_log = []
    for case in cases:
        # Cheapest path.
        out, lat = execute_route("simple", case, root)
        configs["cheapest"].append({
            "score": float(score_item(case["expected"], out)["score"]),
            "cost": RELATIVE_COST["simple"], "lat": lat
        })

        # Most expensive path.
        out, lat = execute_route("other", case, root)
        configs["expensive"].append({
            "score": float(score_item(case["expected"], out)["score"]),
            "cost": RELATIVE_COST["other"], "lat": lat
        })

        raw = router.decide(case)
        applied = router.apply_threshold(raw)
        out, lat = execute_route(applied.route, case, root)
        score = float(score_item(case["expected"], out)["score"])
        configs["routed"].append({
            "score": score, "cost": RELATIVE_COST[applied.route], "lat": lat
        })
        log = {
            "case_id": case["id"],
            "raw": raw.model_dump(),
            "executed": applied.model_dump(),
            "score": score,
            "relative_cost": RELATIVE_COST[applied.route],
        }
        route_log.append(log)
        p = Path("runs/router/decisions")
        p.mkdir(parents=True, exist_ok=True)
        (p/f"{case['id']}.json").write_text(json.dumps(log, indent=2), encoding="utf-8")

    comparison = {}
    for name, rows in configs.items():
        comparison[name] = {
            "mean_score": statistics.mean(x["score"] for x in rows),
            "total_relative_cost_units": sum(x["cost"] for x in rows),
            "mean_relative_cost_units": statistics.mean(x["cost"] for x in rows),
            "mean_latency_ms_local": statistics.mean(x["lat"] for x in rows),
        }

    summary = {
        "measurement_status": "OFFLINE_CALIBRATED_ROUTER_DEMO",
        "warning": (
            "Calibration uses deterministic route outputs and relative cost units. "
            "The offline scorer has zero run variance, so the offline noise floor "
            "for route selection is 0.0. This is not the live Module 1 noise floor."
        ),
        "global_threshold": 0.80,
        "per_route_thresholds": {
            "simple": 0.85, "standard": 0.80, "complex": 0.72, "other": 0.0
        },
        "asymmetry_justification": (
            "False-simple can silently omit security/complex defects, so simple "
            "requires high confidence. False-complex mainly spends extra cost, so "
            "complex entry is deliberately more permissive for cross-step cues."
        ),
        "cross_product_ids": CROSS_PRODUCT_IDS,
        "calibration": calibration,
        "routing_error_distribution": routing_errors,
        "threshold_recommendation": (
            "Keep 0.80 globally, require 0.85 for simple, and allow 0.72 for "
            "complex cross-step cues. Low-confidence standard cases go to other; "
            "live confidence must be recalibrated from actual route accuracy."
        ),
        "full_set_comparison": comparison,
        "route_distribution": {
            r: sum(x["executed"]["route"] == r for x in route_log) for r in ROUTES
        },
        "live_cost_usd": None,
        "live_model_confidence_calibration": None,
    }
    Path("runs/router/summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    Path("runs/router/calibration-items.json").write_text(
        json.dumps(cal_rows, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
