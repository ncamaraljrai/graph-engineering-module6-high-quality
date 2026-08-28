"""Lab 6.2 Part 1 — sectioning and voting experiments."""

from __future__ import annotations

import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agents.offline_multiagent_roles import panel_review
from agents.review_panel import defect_key, jaccard
from evals.score import score_item


ROLES = ["correctness", "security", "robustness"]


def load_cases():
    return [
        json.loads(x) for x in Path("evals/dataset.jsonl").read_text(
            encoding="utf-8"
        ).splitlines() if x.strip()
    ]


def _finding_from_issue(issue):
    category = issue.observation.split("Missing verified ", 1)[1].split(" defect", 1)[0]
    line = int(issue.location.split("line ", 1)[1].split()[0].strip(",:"))
    severity = (
        "critical" if issue.severity == "blocking"
        else "high" if issue.severity == "major" else "low"
    )
    return {
        "line": line, "category": category, "severity": severity,
        "rationale": issue.observation,
    }


def output_from_artifacts(arts, *, rule="union", expected=None):
    sets = []
    for a in arts:
        sets.append({
            (f["line"], f["category"], f["severity"]): f
            for f in [_finding_from_issue(x) for x in a.defects]
        })

    if rule == "union":
        keys = set().union(*(set(x) for x in sets))
    elif rule == "intersection":
        keys = set.intersection(*(set(x) for x in sets)) if sets else set()
    elif rule == "majority":
        all_keys = set().union(*(set(x) for x in sets))
        keys = {k for k in all_keys if sum(k in s for s in sets) >= 2}
    elif rule == "best-by-score":
        if expected is None:
            raise ValueError("offline benchmark best-by-score requires expected labels")
        candidates = []
        for s in sets:
            out = json.dumps({"findings": list(s.values())})
            candidates.append((score_item(expected, out)["score"], s))
        keys = set(max(candidates, key=lambda x: x[0])[1])
        chosen = max(candidates, key=lambda x: x[0])[1]
        return json.dumps({"findings": list(chosen.values())})
    else:
        raise ValueError(rule)

    merged = {}
    for s in sets:
        for k, f in s.items():
            if k in keys:
                merged[k] = f
    return json.dumps({"findings": list(merged.values())})


def pr(expected, output):
    want = {(int(x["line"]), str(x["category"])) for x in expected["defects"]}
    got_obj = json.loads(output)
    got = {(int(x["line"]), str(x["category"])) for x in got_obj["findings"]}
    tp = len(want & got)
    precision = tp / len(got) if got else (1.0 if not want else 0.0)
    recall = tp / len(want) if want else 1.0
    return precision, recall


def _role_call(root, case, role, controlled_latency=True):
    # The small deterministic analyzer is sub-millisecond, so a tiny explicit
    # I/O wait models remote-call waiting only for the offline concurrency proof.
    if controlled_latency:
        time.sleep(0.006)
    return panel_review(project_root=root, case=case, role=role)


def main() -> int:
    root = Path(".").resolve()
    cases = load_cases()

    # --- Sectioning: same independent work, sequential vs concurrent ---
    section_rows = {"sequential": [], "sectioned": []}
    for case in cases:
        t0 = time.perf_counter()
        seq_arts = [_role_call(root, case, r) for r in ROLES]
        seq_ms = (time.perf_counter()-t0)*1000
        seq_out = output_from_artifacts(seq_arts, rule="union")
        section_rows["sequential"].append({
            "latency_ms": seq_ms,
            "score": float(score_item(case["expected"], seq_out)["score"]),
            "estimated_context_tokens": sum(max(1, len(a.model_dump_json())//4) for a in seq_arts),
        })

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = {r: pool.submit(_role_call, root, case, r) for r in ROLES}
            par_arts = [futs[r].result() for r in ROLES]
        par_ms = (time.perf_counter()-t0)*1000
        par_out = output_from_artifacts(par_arts, rule="union")
        section_rows["sectioned"].append({
            "latency_ms": par_ms,
            "score": float(score_item(case["expected"], par_out)["score"]),
            "estimated_context_tokens": sum(max(1, len(a.model_dump_json())//4) for a in par_arts),
        })

    def p95(vals):
        vals = sorted(vals)
        return vals[math.ceil(0.95*len(vals))-1]

    import math
    section_summary = {
        "measurement_status": "OFFLINE_CONTROLLED_IO_LATENCY_SECTIONING",
        "warning": (
            "A 6ms per-worker controlled I/O wait is used because local deterministic "
            "review functions are otherwise too fast to demonstrate remote-call "
            "parallelism. Token figures are serialized artifact estimates."
        ),
    }
    for name, rows in section_rows.items():
        section_summary[name] = {
            "mean_wall_clock_ms": statistics.mean(x["latency_ms"] for x in rows),
            "p95_latency_ms": p95([x["latency_ms"] for x in rows]),
            "estimated_tokens_total": sum(x["estimated_context_tokens"] for x in rows),
            "mean_score": statistics.mean(x["score"] for x in rows),
        }
    Path("runs/sectioning/summary.json").write_text(
        json.dumps(section_summary, indent=2), encoding="utf-8"
    )

    # --- Voting, three diversity mechanisms ---
    voting = {}
    agreement_pairs = [(0,1),(0,2),(1,2)]
    for mechanism in ["repeat", "rubrics", "evidence"]:
        item_rows = []
        for case in cases:
            if mechanism == "repeat":
                base = panel_review(project_root=root, case=case, role="correctness")
                arts = [base, base.model_copy(deep=True), base.model_copy(deep=True)]
            elif mechanism == "rubrics":
                arts = [panel_review(project_root=root, case=case, role=r) for r in ROLES]
            else:
                # Evidence diversity: start from all three distinct rubric artifacts
                # and assign each visible defect to one evidence shard. The workers
                # therefore do not share the same evidence subset.
                full = [panel_review(project_root=root, case=case, role=r) for r in ROLES]
                all_issues = [i for a in full for i in a.defects]
                arts = []
                template = full[0]
                for idx in range(3):
                    shard = [i for j,i in enumerate(all_issues) if j % 3 == idx]
                    arts.append(template.model_copy(update={
                        "reviewer_role": "correctness",
                        "defects": shard,
                        "rationale": f"Evidence shard {idx+1}/3",
                    }))

            sets = [{defect_key(i) for i in a.defects} for a in arts]
            agreements = [
                1.0 if sets[a] == sets[b] else 0.0
                for a, b in agreement_pairs
            ]
            union = set().union(*sets)
            uniques = [
                len(sets[i] - set().union(*(sets[j] for j in range(3) if j != i)))
                / max(1, len(union))
                for i in range(3)
            ]
            out = output_from_artifacts(arts, rule="union")
            n1 = output_from_artifacts([arts[0]], rule="union")
            item_rows.append({
                "score": float(score_item(case["expected"], out)["score"]),
                "n1_score": float(score_item(case["expected"], n1)["score"]),
                "mean_pairwise_agreement": statistics.mean(agreements),
                "unique_contribution": uniques,
                "estimated_tokens": sum(max(1, len(a.model_dump_json())//4) for a in arts),
            })

        voting[mechanism] = {
            "mean_score_after_aggregation": statistics.mean(x["score"] for x in item_rows),
            "mean_pairwise_agreement": statistics.mean(x["mean_pairwise_agreement"] for x in item_rows),
            "mean_unique_contribution_per_voter": [
                statistics.mean(x["unique_contribution"][i] for x in item_rows)
                for i in range(3)
            ],
            "estimated_tokens_total": sum(x["estimated_tokens"] for x in item_rows),
            "mean_n1_score": statistics.mean(x["n1_score"] for x in item_rows),
            "score_improvement_over_n1": (
                statistics.mean(x["score"] for x in item_rows)
                - statistics.mean(x["n1_score"] for x in item_rows)
            ),
        }

    Path("runs/voting/three-mechanisms.json").write_text(
        json.dumps(voting, indent=2), encoding="utf-8"
    )

    # --- Aggregation rules on rubric voters ---
    rules = {}
    for rule in ["majority", "union", "intersection", "best-by-score"]:
        scores, precisions, recalls = [], [], []
        for case in cases:
            arts = [panel_review(project_root=root, case=case, role=r) for r in ROLES]
            out = output_from_artifacts(
                arts, rule=rule,
                expected=case["expected"] if rule == "best-by-score" else None
            )
            scores.append(float(score_item(case["expected"], out)["score"]))
            p, r = pr(case["expected"], out)
            precisions.append(p); recalls.append(r)
        rules[rule] = {
            "mean_score": statistics.mean(scores),
            "precision": statistics.mean(precisions),
            "recall": statistics.mean(recalls),
        }
    rules["verdict"] = {
        "best_by_score_beats_majority": (
            rules["best-by-score"]["mean_score"] > rules["majority"]["mean_score"]
        ),
        "important_caveat": (
            "Offline best-by-score uses the benchmark deterministic scorer/oracle labels. "
            "Production selection requires a non-oracle reliable scorer."
        ),
    }
    Path("runs/voting/aggregation-rules.json").write_text(
        json.dumps(rules, indent=2), encoding="utf-8"
    )

    print(json.dumps({"sectioning": section_summary, "voting": voting, "rules": rules}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
