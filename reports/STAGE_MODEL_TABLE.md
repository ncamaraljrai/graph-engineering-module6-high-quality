# Stage Model / Effort / Tool Design

| Stage | Transformation | Model | Effort | Tools | Schema constrained | Why |
|---|---|---|---|---|---|---|
| `parse_source` | source → normalized line map | deterministic code (cheap model only if needed) | low | no | yes | Parsing should not spend reasoning tokens. |
| `identify_risk_areas` | parsed source → risk categories | cheapest capable classifier | low | no | yes | Short constrained classification; ideal router-like work. |
| `review_areas` | risk areas → evidence-backed candidate defects | default course model in live mode | medium | yes | yes | This is the reasoning/evidence-heavy stage. |
| `rank_findings` | verified findings → ordered final review | deterministic code | low | no | yes | Ranking/deduplication is deterministic and testable. |

## Caching consequence

Each distinct model has a separate prompt cache. Stable stage role/schema content
must precede volatile item content. The offline run cannot measure provider cache
reads; live measurement must report `cache_read_input_tokens` per stage. Avoid
alternating models unless the measured price saving exceeds cache fragmentation.
