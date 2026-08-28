"""Typed boundaries for Module 6 Track A workflow stages."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator

ALLOWED_AREAS = {"correctness", "security", "robustness", "broad"}
ALLOWED_SEVERITY = {"low", "medium", "high", "critical"}


class SourceLine(BaseModel):
    number: int
    text: str


class ParseInput(BaseModel):
    file_name: str
    code: str


class ParsedSource(BaseModel):
    file_name: str
    line_count: int
    lines: list[SourceLine]
    source_sha256: str

    @field_validator("line_count")
    @classmethod
    def positive_lines(cls, value: int) -> int:
        if value < 1:
            raise ValueError("line_count must be >= 1")
        return value


class RiskArea(BaseModel):
    id: str
    kind: Literal["correctness", "security", "robustness", "broad"]
    cue_lines: list[int]
    rationale: str


class RiskAreas(BaseModel):
    source_sha256: str
    areas: list[RiskArea]


class CandidateFinding(BaseModel):
    line: int
    category: str
    severity: Literal["low", "medium", "high", "critical"]
    rationale: str
    source_area: str


class ReviewArtifact(BaseModel):
    source_sha256: str
    reviewed_area_ids: list[str]
    findings: list[CandidateFinding] = Field(default_factory=list)
    status: Literal["complete", "partial"] = "complete"
    note: str = ""


class RankedReview(BaseModel):
    findings: list[dict]
    status: Literal["complete", "partial", "failed"]
    confidence_label: Literal["high", "degraded", "none"]
    missing: list[str] = Field(default_factory=list)


class RouteDecision(BaseModel):
    route: Literal["simple", "standard", "complex", "other"]
    confidence: float
    rationale: str

    @field_validator("confidence")
    @classmethod
    def in_unit_interval(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("confidence must be in [0,1]")
        return value


class WorkerFinding(BaseModel):
    identifier: str
    line: int | None = None
    category: str
    severity: str
    rationale: str


class WorkerArtifact(BaseModel):
    worker_role: str
    status: Literal["complete", "partial", "failed"]
    findings: list[WorkerFinding] = Field(default_factory=list)
    summary: str
    trace_id: str

    @field_validator("summary")
    @classmethod
    def bound_summary(cls, value: str) -> str:
        # Practical ~200-token bound using a conservative char cap.
        value = " ".join(value.split())
        return value[:800]
