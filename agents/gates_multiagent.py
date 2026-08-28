"""Validation gates for every Module 5 handoff."""

from __future__ import annotations

import json
from pathlib import Path

from agents.multiagent_schema import GeneratorArtifact, CriticArtifact

MAX_HANDOFF_CHARS = 6500


def _trace_exists(project_root: Path, trace_id: str) -> bool:
    path = project_root / trace_id
    try:
        resolved = path.resolve()
        resolved.relative_to(project_root.resolve())
    except Exception:
        return False
    return resolved.exists() and resolved.is_file()


def _valid_lines(task_input: str, artifact: GeneratorArtifact) -> list[str]:
    errors: list[str] = []
    try:
        obj = json.loads(artifact.output)
    except Exception as exc:
        return [f"generator.output must be JSON: {exc}"]
    findings = obj.get("findings")
    if not isinstance(findings, list):
        return ["generator.output must contain findings[]"]
    max_line = len(task_input.splitlines())
    for i, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            errors.append(f"finding {i} is not an object")
            continue
        line = f.get("line")
        if not isinstance(line, int) or line < 1 or line > max_line:
            errors.append(f"finding {i} references invalid line {line!r}")
    return errors


def gate_generator(
    *, project_root: Path, task_input: str, artifact: GeneratorArtifact
) -> list[str]:
    errors: list[str] = []
    if not artifact.output.strip():
        errors.append("output is empty")
    if not artifact.assumptions:
        errors.append("assumptions must be present and non-trivial")
    if not _trace_exists(project_root, artifact.trace_id):
        errors.append(f"trace_id does not exist: {artifact.trace_id}")
    errors.extend(_valid_lines(task_input, artifact))
    if len(artifact.model_dump_json()) > MAX_HANDOFF_CHARS:
        errors.append("generator artifact exceeds handoff size bound")
    return errors


def gate_critic(
    *, project_root: Path, task_input: str, artifact: CriticArtifact
) -> list[str]:
    errors: list[str] = []
    if not artifact.rationale.strip():
        errors.append("critic rationale is empty")
    if not _trace_exists(project_root, artifact.trace_id):
        errors.append(f"trace_id does not exist: {artifact.trace_id}")
    max_line = len(task_input.splitlines())
    for i, issue in enumerate(artifact.defects, 1):
        loc = issue.location.lower()
        if "line " in loc:
            try:
                n = int(loc.split("line ", 1)[1].split()[0].strip(",:"))
                if n < 1 or n > max_line:
                    errors.append(f"critic defect {i} references invalid line {n}")
            except Exception:
                pass
    if any(x.severity == "blocking" for x in artifact.defects):
        if artifact.decision == "accept":
            errors.append("blocking defect cannot coexist with accept decision")
    if len(artifact.model_dump_json()) > MAX_HANDOFF_CHARS:
        errors.append("critic artifact exceeds handoff size bound")
    return errors
