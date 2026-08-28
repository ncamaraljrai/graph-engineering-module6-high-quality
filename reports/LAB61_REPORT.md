# Module 6 — Lab 6.1 Report: Gated Chain and Calibrated Router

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
| Mean score | 80.0% | 88.0% |
| Items where a gate would fire | 4 | 4 |
| Confident output on gate items | 4 | 4 |
| Fallbacks used | 0 | 4 |
| Explicit failures | 0 | 0 |
| Relative cost units | 75.0 | 79.0 |
| Mean local latency (ms) | 0.447 | 0.328 |

**Silent-late failures: 3 / 25 =
12.0%.**

Among items whose semantic gate fired, the silent-late rate was
**75.0%**. The ungated
pipeline produced well-formed confident output despite an omitted risk area;
the gated pipeline blocked that handoff and rescued
**2** items.

Worked example: `item-005`. The detailed input,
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
| 0.5-0.7 | 0 | n/a |
| 0.7-0.8 | 2 | 0.0% |
| 0.8-0.9 | 0 | n/a |
| 0.9-1.0 | 8 | 100.0% |

Routing errors: `{'over_routing': 2, 'under_routing': 0, 'correct': 8}`.

The offline confidence numbers are deterministic policy confidence, not model
calibration. The live router must repeat this exact cross-product and recalibrate
its threshold using observed accuracy.

### Router value

| Configuration | Mean score | Total relative cost | Mean local latency |
|---|---:|---:|---:|
| Everything cheapest | 56.0% | 25.0 | 0.166 ms |
| Everything most expensive | 100.0% | 300.0 | 0.893 ms |
| Routed | 100.0% | 145.0 | 0.446 ms |

The routed policy preserves high coverage while spending materially less than
the always-expensive policy. Live USD/token economics remain an authenticated
measurement requirement.

## Caching observation

The stable-prefix design is implemented in `agents/workflow/live_workflow.py`.
Offline execution cannot honestly claim non-zero provider cache reads. A live
run must report `cache_read_input_tokens` per stage and compare model mixing
against a single-model chain.
