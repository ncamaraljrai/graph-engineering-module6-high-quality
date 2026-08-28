"""Structured planning contracts for Module 4.

The required fields exactly preserve the course schema. `requires` is a
backwards-compatible executor extension that makes the lab's required-input
validation mechanically checkable instead of relying on prose parsing.
"""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator


class Step(BaseModel):
    id: str
    description: str
    tool: str | None = None
    depends_on: list[str] = Field(default_factory=list)
    produces: str
    success_criterion: str
    requires: list[str] = Field(default_factory=list)

    @field_validator("id", "description", "produces", "success_criterion")
    @classmethod
    def non_blank(cls, value: str) -> str:
        if not str(value).strip():
            raise ValueError("field must be non-empty")
        return str(value).strip()


class Plan(BaseModel):
    objective: str
    steps: list[Step]
    completion_criterion: str

    @field_validator("objective", "completion_criterion")
    @classmethod
    def non_blank(cls, value: str) -> str:
        if not str(value).strip():
            raise ValueError("field must be non-empty")
        return str(value).strip()


class StepArtifact(BaseModel):
    step_id: str
    status: Literal["success", "failed", "blocked"]
    produced_name: str
    produced_value: str
    summary: str
    success_criterion: str
    criterion_met: bool
    tool_name: str | None = None
    attempt: int = 1

    @field_validator("produced_value")
    @classmethod
    def bound_value(cls, value: str) -> str:
        # ~300-token practical cap without pretending characters are exact tokens.
        if len(value) > 1200:
            return value[:1190] + "…[bounded]"
        return value

    @field_validator("summary")
    @classmethod
    def one_line_summary(cls, value: str) -> str:
        value = " ".join(str(value).split())
        return value[:320]


class StepAssessment(BaseModel):
    criterion_met: bool
    produced_value: str
    summary: str


class PlanningSynthesis(BaseModel):
    findings: list[dict] = Field(default_factory=list)
    incomplete: bool = False
    missing: list[str] = Field(default_factory=list)
    next_action: str | None = None
