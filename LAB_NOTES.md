# Module 6 Lab Notes

## Lab 6.1

Four fixed stages:
`parse_source → identify_risk_areas → review_areas → rank_findings`.

Every adjacent boundary has a code gate with structural and semantic checks.
Controlled omissions are injected only to quantify silent-late failure. The
gated path never passes a known-failing handoff forward.

Router routes:
- simple = narrow direct/tool path (1×)
- standard = gated chain (3×)
- complex = three-rubric panel (10×)
- other = explicit capable fallback (12×)

Thresholds are asymmetric by consequence: simple needs 0.85; complex entry on
strong cross-step cues uses 0.72; global is 0.80.

## Lab 6.2

Sectioning uses independent correctness/security/robustness work. A declared
6ms I/O wait is included only so local offline execution demonstrates
concurrency; it is not reported as provider latency.

Voting:
- repeat: identical perspective;
- rubrics: three stances;
- evidence: disjoint evidence shards.

Orchestrator:
- artifact handoffs are bounded;
- transcript handoffs are ~5k-token controlled transcripts;
- synthesis accepts the full input but has a fixed 35k-token attention scan
  budget, intentionally reproducing silent omission without a runtime error;
- seed survival is measured 3× per team-size/mode cell;
- fixes are bounded artifacts, hierarchical synthesis, and a JSONL shared store.

The shared store is deliberately not a graph database.
