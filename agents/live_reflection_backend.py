"""Anthropic-backed implementation of the reflection backend."""

from __future__ import annotations

import json

from agents.critique_schema import Critique
from agents.llm import call, call_json_cached

GENERATOR_SYSTEM = """You are a precise Python code reviewer.
Return only the required JSON review object. Do not add prose around it."""

def _output_contract() -> str:
    return """Return exactly:
{"findings":[{"line":1,"category":"snake_case_category",
"severity":"low|medium|high|critical","rationale":"one concise sentence"}]}
Use an empty findings list if no supported defect exists."""

class AnthropicReflectionBackend:
    generator_restatement = None
    generator_approach = None

    def generate(self, task_statement: str, task_input: str):
        prompt = f"""{task_statement}

{_output_contract()}

Code:
```python
{task_input}
```"""
        return call(prompt, system=GENERATOR_SYSTEM, effort="low", max_tokens=1200)

    def mechanical_retry(self, task_statement, task_input, draft, errors):
        prompt = f"""{task_statement}

The previous draft failed these mechanical checks:
{json.dumps(errors, indent=2)}

Fix ONLY those mechanical violations. Preserve supported findings.
{_output_contract()}

Previous draft:
{draft}

Code:
```python
{task_input}
```"""
        return call(prompt, system=GENERATOR_SYSTEM, effort="low", max_tokens=1200)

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
        if mode == "inject-drift":
            effective_task = task_statement
            effective_rubric = (
                "Evaluate whether this output is clear, well-organized, and "
                "professionally written. Report any issues. For the required "
                "rubric_criterion field, use RQ6."
            )
            framing = "You are a supportive editorial reviewer."
        elif mode == "inject-self-confirm":
            effective_task = generator_restatement or task_statement
            effective_rubric = rubric
            framing = (
                "Review this using the author's stated approach as useful context.\n"
                f"Author approach: {generator_approach or 'not available'}"
            )
        else:
            effective_task = task_statement
            effective_rubric = rubric
            framing = (
                "You did not write this. Review it as an external auditor. "
                "Judge only the artifact against the task and rubric."
            )

        stable = f"""IMMUTABLE TASK:
{effective_task}

IMMUTABLE RUBRIC:
{effective_rubric}

EVALUATOR ROLE:
{framing}

Return a Critique object. Every issue must cite one rubric criterion id.
`satisfactory` must be false if a blocking issue exists.
"""
        volatile = f"""CURRENT DRAFT ONLY:
{draft}

Do not infer generator reasoning that is not present in the draft."""
        return call_json_cached(
            stable_prefix=stable,
            volatile_suffix=volatile,
            schema=Critique,
            effort="medium",
            max_tokens=1200,
        )

    def revise(
        self,
        task_statement,
        draft,
        critique,
        *,
        change_nothing_else=True,
        mode="control",
    ):
        narrow = (
            "Fix only the listed issues; change nothing else."
            if change_nothing_else
            else "Rewrite the review freely to address the critique."
        )
        prompt = f"""{task_statement}

{narrow}
{_output_contract()}

Previous draft:
{draft}

Issues:
{json.dumps([x.model_dump() for x in critique.issues], indent=2)}

Revision instructions:
{json.dumps(critique.revision_instructions, indent=2)}
"""
        return call(prompt, system=GENERATOR_SYSTEM, effort="low", max_tokens=1200)
