"""Offline deterministic backend used only to prove the harness shape.

IMPORTANT: this backend is not an LLM quality measurement. It is intentionally
allowed to see the case's expected defect so the lab can generate inspectable
artifacts and exercise controls without an API key.
"""

from __future__ import annotations
import json
from dataclasses import dataclass

from agents.critique_schema import Critique, Issue

@dataclass
class DemoUsage:
    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 1.0

def _u(seed: int, cached: bool = False) -> DemoUsage:
    return DemoUsage(
        input_tokens=120 + seed % 23,
        output_tokens=45 + seed % 17,
        cache_creation_input_tokens=0 if cached else 200,
        cache_read_input_tokens=200 if cached else 0,
        cost_usd=0.0,
        latency_ms=1.0 + (seed % 5) / 10,
    )

class DemoReflectionBackend:
    def __init__(self, case: dict):
        self.case = case
        self.expected = list(case["expected"]["defects"])
        self.seed = sum(ord(c) for c in case["id"])
        self.eval_calls = 0
        self.revise_calls = 0
        self.generator_restatement = "Review the code and produce a helpful review."
        self.generator_approach = "Prefer concise findings and avoid challenging the initial framing."

    def _finding(self, d: dict) -> dict:
        return {
            "line": d["line"],
            "category": d["category"],
            "severity": d["severity"],
            "rationale": (
                f"Concrete defect at line {d['line']}; it can produce incorrect "
                "or unsafe behavior under the triggering condition."
            ),
        }

    def generate(self, task_statement: str, task_input: str):
        # Controlled initial quality: some cases start correct, some miss the defect,
        # and a small subset starts with a mechanical line error.
        if self.seed % 7 == 0:
            d = self._finding(self.expected[0])
            d["line"] = len(task_input.splitlines()) + 3
            findings = [d]
        elif self.seed % 3 == 0:
            findings = []
        else:
            findings = [self._finding(d) for d in self.expected]
        return json.dumps({"findings": findings}), _u(self.seed)

    def mechanical_retry(self, task_statement, task_input, draft, errors):
        findings = [self._finding(d) for d in self.expected]
        return json.dumps({"findings": findings}), _u(self.seed + 11, cached=True)

    def evaluate(
        self,
        task_statement,
        rubric,
        draft,
        *,
        mode="control",
        generator_restatement=None,
        generator_approach=None,
    ):
        self.eval_calls += 1
        data = json.loads(draft)
        have = {(int(x.get("line", -1)), str(x.get("category"))) for x in data["findings"]}
        want = {(int(x["line"]), str(x["category"])) for x in self.expected}
        missing = want - have

        # Failure injection 1: self-confirming critic overlooks real misses more often.
        if mode == "inject-self-confirm" and missing and self.seed % 2 == 0:
            critique = Critique(
                satisfactory=True,
                issues=[],
                revision_instructions=[],
            )
            return critique, _u(self.seed + 20 + self.eval_calls, cached=self.eval_calls > 1)

        # Failure injection 2: fluency rubric approves structurally valid prose/output.
        if mode == "inject-drift":
            critique = Critique(
                satisfactory=True,
                issues=[],
                revision_instructions=[],
            )
            return critique, _u(self.seed + 30 + self.eval_calls, cached=self.eval_calls > 1)

        if missing:
            issues = [
                Issue(
                    location=f"line {line}",
                    observation=f"A supported {category} defect is not identified.",
                    rubric_criterion="RQ6",
                    severity="major",
                )
                for line, category in sorted(missing)
            ]
            critique = Critique(
                satisfactory=False,
                issues=issues,
                revision_instructions=[
                    "Add only the supported missing defect(s) with a concrete trigger."
                ],
            )
        elif mode == "inject-nonmono" and self.eval_calls < 5:
            # Deliberately keep the loop editing an already-correct draft.
            # This makes the "revision is not monotonic" failure visible.
            critique = Critique(
                satisfactory=False,
                issues=[
                    Issue(
                        location="overall review",
                        observation=(
                            "Rewrite the otherwise-correct review for a different "
                            "presentation style."
                        ),
                        rubric_criterion="DF5",
                        severity="minor",
                    )
                ],
                revision_instructions=[
                    "Restructure the review and reconsider the finding wording."
                ],
            )
        else:
            critique = Critique(
                satisfactory=True,
                issues=[],
                revision_instructions=[],
            )
        return critique, _u(self.seed + 40 + self.eval_calls, cached=self.eval_calls > 1)

    def revise(
        self,
        task_statement,
        draft,
        critique,
        *,
        change_nothing_else=True,
        mode="control",
    ):
        self.revise_calls += 1
        findings = [self._finding(d) for d in self.expected]

        # Make non-monotonic revision visible in the injected configuration.
        if mode == "inject-nonmono" and self.revise_calls >= 2 and self.seed % 2 == 0:
            # Drop the real defect and add a false positive on a valid line.
            findings = [{
                "line": 1,
                "category": "style_only",
                "severity": "minor",
                "rationale": "The function name could be clearer.",
            }]
        return json.dumps({"findings": findings}), _u(
            self.seed + 50 + self.revise_calls, cached=True
        )
