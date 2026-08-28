# Module 3 — Tool Use Report

## Architecture choice

**Ordering A — tools in generation.** The generator uses read-only tools to ground the first draft; the reflection evaluator still receives only the immutable task, frozen rubric, and current draft. This choice targets better first drafts and fewer reflection cycles while preserving Module 2's evaluator isolation.

## Lab 3.1 controls

- Three typed, strict, read-only tools: `run_tests`, `run_linter`, `read_file`.
- Every property is described; enums constrain fixed values.
- Executors validate independently from schemas.
- The manual loop preserves full assistant content, returns all tool results in one user message, returns errors with `is_error: true`, handles `pause_turn`, and caps tool steps at 8.
- Every tool result is confirmed before incorporation. `run_tests` explicitly inspects stderr even when exit code is 0.
- Tool-call traces record arguments, result summary, confirmation verdict, latency, and protocol step.

## Offline evidence

`runs/tools-demo/summary.json` is an **OFFLINE_TOOL_DEMO**, not a model-quality claim. It executes the static analyzer over all 25 frozen Track A cases and scores the grounded draft mechanically. A deliberate malformed-result probe is included solely to prove result confirmation rejects bad data and is excluded from task scoring.

A real submission-quality score progression must come from authenticated model runs: **Module 1 baseline → Module 2 reflection → Module 3 tools**, with the real Module 1 noise floor restated. The package leaves those comparison fields null rather than fabricating them.

## Lab 3.2 fallback finding

The deterministic comparison makes the distinction visible: implicit recovery can complete while ungrounded, whereas the explicit policy retries boundedly, names the fallback, and fails explicitly if no grounded path remains. `empty` and `garbage` are treated as confirmation failures, not transport errors.

The production metric to lead with is **ungrounded-answer rate**. Completion without grounding is not a successful recovery.

## Permission boundary

The write tool is `post_review_comment`, backed by a local JSONL comment store. Read access is represented by a separate `ReadOnlyRepo` capability object that has no write method. The writer implements all five required boundary elements: separate handles, confirmation callback (`auto_approve`, `auto_deny`, `interactive`), dry run, executor validation including canonical-path confinement, and an audit line for every attempt including denials and failures.

The four required hostile/happy cases plus a dry-run case are executed into `runs/audit.jsonl` and `runs/permission-results.json`.

## Junior-engineer analogy

The analogy holds on authority: both a junior engineer and an agent may be competent and well-intentioned while still being wrong about consequences, so least privilege, review, audit, and reversible rollout are appropriate. It breaks on speed and hesitation: an agent can issue many actions in milliseconds and does not experience the human pause that often precedes a destructive command. That makes programmatic gates and blast-radius limits more—not less—important.

## Next live experiment

Run the same frozen 25-item set with `ToolAgent`/`ToolGroundedReflectionBackend`, calculate real score deltas and cost per point against Module 2, then inspect any case where a useful tool existed but was not called. Treat those misses first as tool-description problems and rerun only those cases after a versioned description change.
