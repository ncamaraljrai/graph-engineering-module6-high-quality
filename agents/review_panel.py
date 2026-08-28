"""Three-role review panel with deterministic merge/deduplication."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from agents.multiagent_schema import (
    MergedDefect, PanelCriticArtifact, PanelMergeArtifact
)
from agents.offline_multiagent_roles import panel_review


def normalize_text(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    return " ".join(value.split())


def defect_key(issue) -> tuple[str, str, str]:
    return (
        normalize_text(issue.location),
        issue.rubric_criterion.lower(),
        normalize_text(issue.observation),
    )


def merge_panel(artifacts: list[PanelCriticArtifact]) -> PanelMergeArtifact:
    merged: dict[tuple[str, str, str], dict] = {}
    rank = {"minor": 1, "major": 2, "blocking": 3}
    any_reject = any(a.decision == "reject" for a in artifacts)

    for artifact in artifacts:
        for issue in artifact.defects:
            key = defect_key(issue)
            if key not in merged:
                merged[key] = {
                    "location": issue.location,
                    "rubric_criterion": issue.rubric_criterion,
                    "observation": issue.observation,
                    "severity": issue.severity,
                    "roles": [artifact.reviewer_role],
                }
            else:
                if artifact.reviewer_role not in merged[key]["roles"]:
                    merged[key]["roles"].append(artifact.reviewer_role)
                if rank[issue.severity] > rank[merged[key]["severity"]]:
                    merged[key]["severity"] = issue.severity

    defects = [MergedDefect(**x) for x in merged.values()]
    if any_reject:
        decision = "reject"
    elif any(x.severity == "blocking" for x in defects):
        decision = "revise"
    else:
        decision = "accept"
    return PanelMergeArtifact(defects=defects, decision=decision)


def run_panel_parallel(*, project_root: Path, case: dict):
    roles = ["correctness", "security", "robustness"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {
            role: pool.submit(
                panel_review, project_root=project_root, case=case, role=role
            )
            for role in roles
        }
        return [futures[r].result() for r in roles]


def jaccard(a: set, b: set) -> float:
    union = a | b
    return len(a & b) / len(union) if union else 0.0
