# Module 6 Output Summary

Offline execution status: **PASS**

## Lab 6.1 — gated chain

- Ungated mean score: **80.0%**
- Gated mean score: **88.0%**
- Silent-late failures exposed: **3**
- Silent-late rate over full set: **12.0%**
- Items rescued by fallback: **2**
- Worked trace: `runs/chain/worked-example.json`

## Lab 6.1 — router

- Cheapest-path score: **56.0%**
- Always-expensive score: **100.0%**
- Routed score: **100.0%**
- Cheapest total relative cost: **25.0**
- Always-expensive total relative cost: **300.0**
- Routed total relative cost: **145.0**
- Live USD/provider token measurements: **not fabricated**

## Lab 6.2 — sectioning

- Sequential mean latency (controlled I/O harness): **20.48 ms**
- Sectioned mean latency: **8.71 ms**
- Sequential score: **100.0%**
- Sectioned score: **100.0%**

## Lab 6.2 — voting

- Repeat pairwise agreement: **1.000**
- Rubric pairwise agreement: **0.333**
- Evidence pairwise agreement: **0.333**
- Best-by-score beats majority: **True**

## Lab 6.2 — orchestrator bottleneck

- Transcript/artifact token-slope ratio: **29.0×**
- First transcript-mode seeded-finding drop: **team size 10**
- Artifact survival at every tested team size: **True**
- Runtime context errors at first drop: **0**
- Fix 1 bounded artifacts seed survives: **True**
- Fix 2 hierarchical synthesis seed survives: **True**
- Fix 3 shared store seed survives: **True**

## Engineering conclusion

The lab demonstrates the intended progression: fixed work belongs in a gated
workflow; routing avoids paying for the expensive path on every item;
parallelization only adds value when work or error distributions are genuinely
independent; and transcript-style orchestrator handoffs create a measurable
context bottleneck. Externalizing worker state eliminates that growth and sets
up the transition to durable graph-backed state.

> Controlled/offline results are labeled as such. They are not provider-model
> performance, billing, cache, or context-window claims.
