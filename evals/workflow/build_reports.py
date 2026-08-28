"""Generate the two Module 6 lab reports from executed evidence."""

from __future__ import annotations

import json
from pathlib import Path


def pct(x):
    return "n/a" if x is None else f"{x:.1%}"


def main() -> int:
    chain = json.loads(Path("runs/chain/summary.json").read_text())
    router = json.loads(Path("runs/router/summary.json").read_text())
    section = json.loads(Path("runs/sectioning/summary.json").read_text())
    voting = json.loads(Path("runs/voting/three-mechanisms.json").read_text())
    rules = json.loads(Path("runs/voting/aggregation-rules.json").read_text())
    orch = json.loads(Path("runs/orchestrator/scaling.json").read_text())
    fixes = json.loads(Path("runs/orchestrator/fixes.json").read_text())
    transition = json.loads(Path("runs/orchestrator/transition.json").read_text())

    cal_lines = []
    for x in router["calibration"]:
        acc = "n/a" if x["actual_accuracy"] is None else format(x["actual_accuracy"], ".1%")
        cal_lines.append(f"| {x['bucket']} | {x['n']} | {acc} |")
    calibration_rows = "\n".join(cal_lines)

    lab61 = f"""# Module 6 — Lab 6.1 Report: Gated Chain and Calibrated Router

## Measurement integrity

The included chain and routing outputs are **offline deterministic execution**.
Four risk-classification omissions are intentionally injected only for the
ungated/gated experiment so silent-late failure can be measured. Provider token,
cache, USD cost, and model-confidence claims are not fabricated.

## Part 1 — Four-stage chain

`parse_source → identify_risk_areas → review_areas → rank_findings`

Every boundary is typed. Gates are code and cover schema, required fields,
referential integrity, ranges/enums, size, cross-field invariants, and semantic
plausibility. Two distinct fallbacks are exercised:

1. parse failure → retry with the specific complaint;
2. risk-classification semantic failure → escalate that item to a broad evidence scan.

### Ungated vs gated

| Metric | ungated | gated |
|---|---:|---:|
| Mean score | {chain['ungated']['mean_score']:.1%} | {chain['gated']['mean_score']:.1%} |
| Items where a gate would fire | {chain['ungated']['items_gate_would_fire']} | {chain['gated']['items_gate_would_fire']} |
| Confident output on gate items | {chain['ungated']['confident_outputs_on_gate_items']} | {chain['gated']['confident_outputs_on_gate_items']} |
| Fallbacks used | {chain['ungated']['fallback_count']} | {chain['gated']['fallback_count']} |
| Explicit failures | {chain['ungated']['explicit_failures']} | {chain['gated']['explicit_failures']} |
| Relative cost units | {chain['ungated']['relative_cost_units']:.1f} | {chain['gated']['relative_cost_units']:.1f} |
| Mean local latency (ms) | {chain['ungated']['mean_latency_ms_local']:.3f} | {chain['gated']['mean_latency_ms_local']:.3f} |

**Silent-late failures: {chain['silent_late_failures']} / {chain['n']} =
{chain['silent_late_failure_rate_full_set']:.1%}.**

Among items whose semantic gate fired, the silent-late rate was
**{chain['silent_late_failure_rate_among_gate_items']:.1%}**. The ungated
pipeline produced well-formed confident output despite an omitted risk area;
the gated pipeline blocked that handoff and rescued
**{chain['items_rescued_by_fallback']}** items.

Worked example: `{chain['worked_example']['case_id']}`. The detailed input,
stage artifact, exact gate complaint, wrong ungated final output, and rescued
gated output are in `runs/chain/worked-example.json`.

## Part 2 — Calibrated router

Routes:
- simple = 1× narrow direct/tool path;
- standard = 3× gated chain;
- complex = 10× three-rubric panel;
- other = 12× explicit most-capable fallback.

`other` is mandatory. Global threshold starts at 0.80. `simple` requires 0.85,
while `complex` accepts 0.72 on strong cross-step cues because false-complex is
mostly a cost error while false-simple can silently miss a severe defect.

### Calibration cross-product (10 items)

| Confidence bucket | N | Actual routing accuracy |
|---|---:|---:|
{calibration_rows}

Routing errors: `{router['routing_error_distribution']}`.

The offline confidence numbers are deterministic policy confidence, not model
calibration. The live router must repeat this exact cross-product and recalibrate
its threshold using observed accuracy.

### Router value

| Configuration | Mean score | Total relative cost | Mean local latency |
|---|---:|---:|---:|
| Everything cheapest | {router['full_set_comparison']['cheapest']['mean_score']:.1%} | {router['full_set_comparison']['cheapest']['total_relative_cost_units']:.1f} | {router['full_set_comparison']['cheapest']['mean_latency_ms_local']:.3f} ms |
| Everything most expensive | {router['full_set_comparison']['expensive']['mean_score']:.1%} | {router['full_set_comparison']['expensive']['total_relative_cost_units']:.1f} | {router['full_set_comparison']['expensive']['mean_latency_ms_local']:.3f} ms |
| Routed | {router['full_set_comparison']['routed']['mean_score']:.1%} | {router['full_set_comparison']['routed']['total_relative_cost_units']:.1f} | {router['full_set_comparison']['routed']['mean_latency_ms_local']:.3f} ms |

The routed policy preserves high coverage while spending materially less than
the always-expensive policy. Live USD/token economics remain an authenticated
measurement requirement.

## Caching observation

The stable-prefix design is implemented in `agents/workflow/live_workflow.py`.
Offline execution cannot honestly claim non-zero provider cache reads. A live
run must report `cache_read_input_tokens` per stage and compare model mixing
against a single-model chain.
"""
    Path("reports/LAB61_REPORT.md").write_text(lab61, encoding="utf-8")

    # Survival table.
    surv = {(x["team_size"],x["mode"]):x["survival_rate"] for x in orch["survival"]}
    scaling_rows = []
    for n in [3,5,10,20]:
        for mode in ["artifact","transcript"]:
            cell = [x for x in orch["rows"] if x["team_size"]==n and x["mode"]==mode]
            scaling_rows.append(
                f"| {n} | {mode} | {sum(x['orchestrator_input_tokens_est'] for x in cell)/len(cell):.0f} | "
                f"{sum(x['synthesis_score'] for x in cell)/len(cell):.1%} | "
                f"{sum(x['context_error'] for x in cell)} | "
                f"{sum(x['compaction_triggered'] for x in cell)} |"
            )

    lab62 = f"""# Module 6 — Lab 6.2 Report: Parallelization and Orchestrator Bottleneck

## Part 1 — Sectioning

| Metric | Sequential | Sectioned |
|---|---:|---:|
| Mean wall-clock latency | {section['sequential']['mean_wall_clock_ms']:.3f} ms | {section['sectioned']['mean_wall_clock_ms']:.3f} ms |
| p95 latency | {section['sequential']['p95_latency_ms']:.3f} ms | {section['sectioned']['p95_latency_ms']:.3f} ms |
| Est. serialized artifact tokens | {section['sequential']['estimated_tokens_total']} | {section['sectioned']['estimated_tokens_total']} |
| Mean score | {section['sequential']['mean_score']:.1%} | {section['sectioned']['mean_score']:.1%} |

The offline concurrency proof uses a declared 6ms I/O wait per worker because
local deterministic functions are otherwise sub-millisecond. It demonstrates
sectioning mechanics, not provider network latency.

## Voting diversity

| Mechanism | Score | Pairwise agreement | Unique contribution | Score Δ vs N=1 |
|---|---:|---:|---|---:|
| repeat | {voting['repeat']['mean_score_after_aggregation']:.1%} | {voting['repeat']['mean_pairwise_agreement']:.3f} | `{voting['repeat']['mean_unique_contribution_per_voter']}` | {voting['repeat']['score_improvement_over_n1']:+.1%} |
| rubrics | {voting['rubrics']['mean_score_after_aggregation']:.1%} | {voting['rubrics']['mean_pairwise_agreement']:.3f} | `{voting['rubrics']['mean_unique_contribution_per_voter']}` | {voting['rubrics']['score_improvement_over_n1']:+.1%} |
| evidence | {voting['evidence']['mean_score_after_aggregation']:.1%} | {voting['evidence']['mean_pairwise_agreement']:.3f} | `{voting['evidence']['mean_unique_contribution_per_voter']}` | {voting['evidence']['score_improvement_over_n1']:+.1%} |

Repeat has high agreement and no genuine diversity. Distinct rubrics/evidence
create different error distributions.

## Aggregation rules

| Rule | Mean score | Precision | Recall |
|---|---:|---:|---:|
| Majority | {rules['majority']['mean_score']:.1%} | {rules['majority']['precision']:.1%} | {rules['majority']['recall']:.1%} |
| Union | {rules['union']['mean_score']:.1%} | {rules['union']['precision']:.1%} | {rules['union']['recall']:.1%} |
| Intersection | {rules['intersection']['mean_score']:.1%} | {rules['intersection']['precision']:.1%} | {rules['intersection']['recall']:.1%} |
| Best-by-score | {rules['best-by-score']['mean_score']:.1%} | {rules['best-by-score']['precision']:.1%} | {rules['best-by-score']['recall']:.1%} |

**Best-by-score beats majority: {rules['verdict']['best_by_score_beats_majority']}.**
The offline best-by-score experiment uses benchmark oracle scoring; production
selection needs a non-oracle reliable scorer.

## Part 2 — Orchestrator bottleneck

| Team size | Mode | Mean orchestrator input tokens (est.) | Score | Context errors | Compactions |
|---:|---|---:|---:|---:|---:|
""" + "\n".join(scaling_rows) + f"""

Transcript/artifact token-slope ratio:
**{orch['slope_ratio_transcript_to_artifact']:.1f}×**.

### Seeded-finding survival (3 runs/cell)

| Team size | Artifact | Transcript |
|---:|---:|---:|
| 3 | {surv[(3,'artifact')]:.0%} | {surv[(3,'transcript')]:.0%} |
| 5 | {surv[(5,'artifact')]:.0%} | {surv[(5,'transcript')]:.0%} |
| 10 | {surv[(10,'artifact')]:.0%} | {surv[(10,'transcript')]:.0%} |
| 20 | {surv[(20,'artifact')]:.0%} | {surv[(20,'transcript')]:.0%} |

Transcript mode first drops the distinctive seeded finding at team size
**{transition['first_transcript_seed_drop_team_size']}** in this controlled
harness. It raises **no runtime context error** at that point; the omission is
silent. Artifact mode preserves the seed at every tested size.

### Fixes at 20 workers

| Fix | Top-level input tokens (est.) | Seed survived |
|---|---:|---:|
| Bounded artifacts | {fixes['bounded_artifacts']['top_level_input_tokens_est']} | {fixes['bounded_artifacts']['seed_survived']} |
| Hierarchical synthesis | {fixes['hierarchical_synthesis']['top_level_input_tokens_est']} | {fixes['hierarchical_synthesis']['seed_survived']} |
| Shared store | {fixes['shared_store']['top_level_input_tokens_est']} | {fixes['shared_store']['seed_survived']} |

## Transition argument

{transition['argument']}

The shared JSONL store is intentionally crude. It is a preview of externalized
state, not a graph database; the proper graph stage comes later.
"""
    Path("reports/LAB62_REPORT.md").write_text(lab62, encoding="utf-8")
    print("wrote reports/LAB61_REPORT.md")
    print("wrote reports/LAB62_REPORT.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
