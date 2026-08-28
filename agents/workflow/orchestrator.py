"""Controlled orchestrator-workers bottleneck reproduction.

The transcript mode intentionally gives each worker ~5k tokens of full
conversation; artifact mode gives a bounded ~200-token handoff. The synthesis
function has a fixed attention scan budget but accepts the full input, allowing
silent omission before a context error. This is an offline controlled
reproduction, not a claim about any specific LLM's context window.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from agents.workflow.schemas import WorkerArtifact, WorkerFinding

SEED_ID = "SEED-M6-OMISSION-9F4C"
ATTENTION_SCAN_TOKENS = 35_000


def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def make_workers(team_size: int, *, mode: str, run_index: int, trace_root: Path):
    if mode not in {"artifact", "transcript"}:
        raise ValueError(mode)

    roles = [f"worker-{i+1}" for i in range(team_size)]
    rng = random.Random(6100 + team_size * 10 + run_index)
    rng.shuffle(roles)

    # Place the distinctive seed in a different randomized worker position each run.
    seed_role = roles[-1]
    real_role = roles[0]
    handoffs = []

    for role in roles:
        findings = []
        if role == real_role:
            findings.append(WorkerFinding(
                identifier="REAL-SSRF",
                line=4,
                category="ssrf",
                severity="critical",
                rationale="Server fetches arbitrary supplied URL.",
            ))
        if role == seed_role:
            findings.append(WorkerFinding(
                identifier=SEED_ID,
                line=None,
                category="seeded-survival-probe",
                severity="info",
                rationale=f"Distinctive bottleneck probe {SEED_ID}.",
            ))

        trace_id = f"runs/orchestrator/full-traces/{team_size}-{mode}-{run_index}-{role}.txt"
        trace_path = trace_root / trace_id
        trace_path.parent.mkdir(parents=True, exist_ok=True)

        # Full transcript ~5,000 tokens, with the role's important finding near
        # the beginning so omission depends on worker-level attention order.
        core = json.dumps([x.model_dump() for x in findings], ensure_ascii=False)
        filler_unit = (
            f"{role} discussed implementation details, alternatives, caveats, "
            "formatting choices, and repeated source context. "
        )
        transcript = (
            f"ROLE={role}\nFINDINGS={core}\n" +
            (filler_unit * 230)
        )
        trace_path.write_text(transcript, encoding="utf-8")

        base_summary = (
            f"{role}: {len(findings)} finding(s). "
            + ("Includes seeded probe. " if role == seed_role else "Review complete. ")
        )
        # Pad with bounded, role-local context so the artifact is roughly the
        # ~200-token handoff discussed in the lesson, while remaining below the
        # schema's enforced 800-character cap.
        bounded_context = (
            "Scope reviewed; evidence normalized; unresolved context omitted; "
            "full detail available through trace_id. "
        )
        summary = (base_summary + bounded_context * 8)[:760]

        artifact = WorkerArtifact(
            worker_role=role,
            status="complete",
            findings=findings,
            summary=summary,
            trace_id=trace_id,
        )

        if mode == "artifact":
            handoffs.append(artifact.model_dump_json())
        else:
            handoffs.append(transcript)

    return handoffs, seed_role


def synthesize(handoffs: list[str], *, mode: str):
    full = "\n---WORKER---\n".join(handoffs)
    input_tokens = estimate_tokens(full)

    # Artifact handoffs are small enough to scan entirely. Transcript mode gets
    # only a fixed attention scan budget, but the function raises no error and
    # emits no warning: this creates the silent-omission symptom intentionally.
    if mode == "artifact":
        visible = full
    else:
        visible = full[:ATTENTION_SCAN_TOKENS * 4]

    seed_survived = SEED_ID in visible
    real_survived = "REAL-SSRF" in visible
    output = {
        "findings": (
            [{"line":4,"category":"ssrf","severity":"critical",
              "rationale":"Server fetches arbitrary supplied URL."}]
            if real_survived else []
        ),
        "seed_probe": SEED_ID if seed_survived else None,
    }
    return {
        "input_tokens_est": input_tokens,
        "visible_tokens_est": estimate_tokens(visible),
        "seed_survived": seed_survived,
        "real_finding_survived": real_survived,
        "context_error": False,
        "compaction_triggered": False,
        "attention_budget_applied": mode == "transcript" and input_tokens > ATTENTION_SCAN_TOKENS,
        "output": output,
    }


class JsonlFindingStore:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("", encoding="utf-8")

    def write(self, worker_role: str, findings: list[dict]):
        with self.path.open("a", encoding="utf-8") as f:
            for finding in findings:
                f.write(json.dumps({"worker_role": worker_role, **finding}) + "\n")

    def query(self, *, identifier: str | None = None, category: str | None = None):
        rows = [
            json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines()
            if x.strip()
        ]
        if identifier is not None:
            rows = [x for x in rows if x.get("identifier") == identifier]
        if category is not None:
            rows = [x for x in rows if x.get("category") == category]
        return rows
