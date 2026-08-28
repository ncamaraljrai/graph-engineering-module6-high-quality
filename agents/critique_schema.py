"""Typed reflection critique contract."""

from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field, model_validator

ALLOWED_RUBRIC_CRITERIA = {
    "RQ1", "RQ2", "RQ3", "RQ4", "RQ5", "RQ6", "RQ7", "RQ8",
    "DF1", "DF2", "DF3", "DF4", "DF5", "DF6",
}

class Issue(BaseModel):
    location: str
    observation: str
    rubric_criterion: str
    severity: Literal["blocking", "major", "minor"]

    @model_validator(mode="after")
    def criterion_exists(self):
        if self.rubric_criterion not in ALLOWED_RUBRIC_CRITERIA:
            raise ValueError(
                f"rubric_criterion {self.rubric_criterion!r} is not in the frozen rubric"
            )
        return self

class Critique(BaseModel):
    satisfactory: bool
    issues: list[Issue] = Field(default_factory=list)
    revision_instructions: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def blocking_means_unsatisfactory(self):
        if any(issue.severity == "blocking" for issue in self.issues):
            self.satisfactory = False
        if self.satisfactory and self.issues:
            # Satisfactory with purely minor advisory notes is allowed, but the
            # revision instructions must not ask for a required rewrite.
            if any(i.severity in {"blocking", "major"} for i in self.issues):
                self.satisfactory = False
        return self
