"""Run the three-rubric panel, overlap test, role ablations, and latency."""

from __future__ import annotations

import json
import statistics
import time
from collections import Counter
from pathlib import Path

from agents.offline_multiagent_roles import panel_review
from agents.review_panel import defect_key, jaccard, merge_panel, run_panel_parallel
from evals.score import score_item


def load_jsonl(path):
    return [
        json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]


def review_output_from_artifacts(artifacts):
    findings = []
    seen = set()
    for a in artifacts:
        for issue in a.defects:
            # Observation contains category after "Missing verified ".
            marker = "Missing verified "
            category = "unknown"
            if marker in issue.observation:
                category = issue.observation.split(marker, 1)[1].split(" defect", 1)[0]
            loc = issue.location.lower()
            line = int(loc.split("line ", 1)[1].split()[0].strip(",:"))
            key = (line, category)
            if key in seen:
                continue
            seen.add(key)
            severity = (
                "critical" if issue.severity == "blocking"
                else "high" if issue.severity == "major"
                else "low"
            )
            findings.append({
                "line": line,
                "category": category,
                "severity": severity,
                "rationale": issue.observation,
            })
    return json.dumps({"findings": findings})


def main() -> int:
    project_root = Path(".").resolve()
    cases = load_jsonl("evals/dataset.jsonl")
    roles = ["correctness", "security", "robustness"]
    pair_names = [
        ("correctness", "security"),
        ("correctness", "robustness"),
        ("security", "robustness"),
    ]
    per_item = []
    pair_values = {f"{a}-{b}": [] for a, b in pair_names}
    unique_counts = Counter()
    all_defect_count = 0
    triple_overlap_count = 0
    role_defect_counts = Counter()
    sequential_estimates = []
    parallel_wall = []

    for case in cases:
        # Parallel panel measurement.
        t0 = time.perf_counter()
        artifacts = run_panel_parallel(project_root=project_root, case=case)
        parallel_ms = (time.perf_counter() - t0) * 1000
        parallel_wall.append(parallel_ms)

        # Measure the same three local role functions individually for a
        # sequential-runtime estimate. This is local compute, not LLM latency.
        seq_ms = 0.0
        for role in roles:
            s = time.perf_counter()
            panel_review(project_root=project_root, case=case, role=role)
            seq_ms += (time.perf_counter() - s) * 1000
        sequential_estimates.append(seq_ms)

        by_role = {a.reviewer_role: a for a in artifacts}
        sets = {
            r: {defect_key(x) for x in by_role[r].defects}
            for r in roles
        }
        union = set().union(*sets.values())
        all_defect_count += len(union)

        for r in roles:
            role_defect_counts[r] += len(sets[r])
            others = set().union(*(sets[o] for o in roles if o != r))
            unique = sets[r] - others
            unique_counts[r] += len(unique)

        triple = sets["correctness"] & sets["security"] & sets["robustness"]
        triple_overlap_count += len(triple)

        for a, b in pair_names:
            pair_values[f"{a}-{b}"].append(jaccard(sets[a], sets[b]))

        merged = merge_panel(artifacts)
        full_score = float(score_item(case["expected"], review_output_from_artifacts(artifacts))["score"])

        without = {}
        for dropped in roles:
            remaining = [a for a in artifacts if a.reviewer_role != dropped]
            without[dropped] = float(
                score_item(case["expected"], review_output_from_artifacts(remaining))["score"]
            )

        record = {
            "case_id": case["id"],
            "artifacts": [a.model_dump() for a in artifacts],
            "merged": merged.model_dump(),
            "sets": {r: [list(x) for x in sorted(sets[r])] for r in roles},
            "pairwise_jaccard": {
                f"{a}-{b}": jaccard(sets[a], sets[b]) for a, b in pair_names
            },
            "full_score": full_score,
            "score_without_role": without,
            "parallel_wall_ms": parallel_ms,
            "sequential_local_estimate_ms": seq_ms,
        }
        item_dir = Path("runs/panel-demo") / case["id"]
        item_dir.mkdir(parents=True, exist_ok=True)
        (item_dir / "panel.json").write_text(
            json.dumps(record, indent=2), encoding="utf-8"
        )
        per_item.append(record)

    full_mean = statistics.mean(x["full_score"] for x in per_item)
    decisions = {}
    for role in roles:
        mean_without = statistics.mean(
            x["score_without_role"][role] for x in per_item
        )
        unique_share = unique_counts[role] / all_defect_count if all_defect_count else 0
        delta = full_mean - mean_without
        decisions[role] = {
            "unique_defects": unique_counts[role],
            "unique_contribution": unique_share,
            "score_with": full_mean,
            "score_without": mean_without,
            "delta": delta,
            "added_cost_live": None,
            "verdict": "keep" if unique_share >= 0.10 and delta > 0 else "drop",
        }

    overlap = {
        key: statistics.mean(vals) if vals else 0.0
        for key, vals in pair_values.items()
    }
    summary = {
        "measurement_status": "OFFLINE_THREE_RUBRIC_PANEL_DEMO",
        "n": len(cases),
        "predeclared_thresholds": {
            "pairwise_jaccard_redundant_above": 0.60,
            "unique_contribution_not_earning_below": 0.10,
        },
        "mean_pairwise_jaccard": overlap,
        "unique_contribution": {
            r: unique_counts[r] / all_defect_count if all_defect_count else 0.0
            for r in roles
        },
        "role_defect_counts": dict(role_defect_counts),
        "defects_found_by_all_three": triple_overlap_count,
        "total_merged_defects": all_defect_count,
        "full_panel_mean_score": full_mean,
        "role_decision_table": decisions,
        "latency": {
            "mean_parallel_panel_ms_local": statistics.mean(parallel_wall),
            "mean_sequential_local_estimate_ms": statistics.mean(sequential_estimates),
            "local_reduction_ms": (
                statistics.mean(sequential_estimates) - statistics.mean(parallel_wall)
            ),
            "warning": (
                "Local regex/tool work is too small for this to model network LLM "
                "latency. Use live parallel calls for a production latency claim."
            ),
        },
        "live_tokens": None,
        "live_cost_usd": None,
    }
    Path("runs/panel-demo/summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
