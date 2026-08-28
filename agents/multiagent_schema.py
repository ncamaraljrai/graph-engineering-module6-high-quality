"""Bounded multi-agent artifact contracts for Module 5."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

from agents.critique_schema import Issue

MAX_OUTPUT_CHARS = 4200
MAX_RATIONALE_CHARS = 800
MAX_ASSUMPTIONS = 8
MAX_UNRESOLVED = 8
MAX_DEFECTS = 12


class GeneratorArtifact(BaseModel):
    output: str
    assumptions: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    trace_id: str

    @field_validator("output")
    @classmethod
    def bounded_output(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("output must be non-empty")
        return value[:MAX_OUTPUT_CHARS]

    @field_validator("assumptions")
    @classmethod
    def bounded_assumptions(cls, values: list[str]) -> list[str]:
        return [" ".join(v.split())[:320] for v in values[:MAX_ASSUMPTIONS]]

    @field_validator("unresolved")
    @classmethod
    def bounded_unresolved(cls, values: list[str]) -> list[str]:
        return [" ".join(v.split())[:320] for v in values[:MAX_UNRESOLVED]]

    @field_validator("trace_id")
    @classmethod
    def nonblank_trace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("trace_id must be non-empty")
        return value


class CriticArtifact(BaseModel):
    defects: list[Issue] = Field(default_factory=list)
    decision: Literal["accept", "revise", "reject"]
    rationale: str
    trace_id: str
    rejected_assumptions: list[str] = Field(default_factory=list)
    revision_instructions: list[str] = Field(default_factory=list)

    @field_validator("defects")
    @classmethod
    def bounded_defects(cls, values: list[Issue]) -> list[Issue]:
        return values[:MAX_DEFECTS]

    @field_validator("rationale")
    @classmethod
    def bounded_rationale(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("rationale must be non-empty")
        return " ".join(value.split())[:MAX_RATIONALE_CHARS]

    @field_validator("trace_id")
    @classmethod
    def nonblank_trace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("trace_id must be non-empty")
        return value

    @model_validator(mode="after")
    def blocking_never_accepts(self):
        if any(x.severity == "blocking" for x in self.defects) and self.decision == "accept":
            self.decision = "revise"
        return self


class PanelCriticArtifact(CriticArtifact):
    reviewer_role: Literal["correctness", "security", "robustness"]


class MergedDefect(BaseModel):
    location: str
    rubric_criterion: str
    observation: str
    severity: Literal["blocking", "major", "minor"]
    roles: list[str]


class PanelMergeArtifact(BaseModel):
    defects: list[MergedDefect]
    decision: Literal["accept", "revise", "reject"]
