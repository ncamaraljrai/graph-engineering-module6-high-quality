"""Live Anthropic role-separated Module 5 implementation.

Stable role prompt + rubric + schema go first; item-specific content goes last.
The same model is used by default for all roles.
"""

from __future__ import annotations

import json
from pathlib import Path

from agents.llm import call_json_cached
from agents.multiagent_schema import GeneratorArtifact, CriticArtifact, PanelCriticArtifact


def _read(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


class LiveGenerator:
    def __init__(self, model=None):
        self.model = model
        self.role = _read("agents/roles/generator.md")

    def produce(self, *, task_statement: str, code: str):
        stable = f"""{self.role}

TASK CONTRACT:
{task_statement}

OUTPUT SCHEMA:
{json.dumps(GeneratorArtifact.model_json_schema(), ensure_ascii=False)}
"""
        volatile = f"""ITEM SOURCE:
```python
{code}
```

Produce the bounded generator artifact. `trace_id` must be a placeholder
`PENDING_TRACE` that the harness replaces after writing the full transcript."""
        return call_json_cached(
            stable_prefix=stable,
            volatile_suffix=volatile,
            schema=GeneratorArtifact,
            effort="medium",
            max_tokens=1400,
            model=self.model,
        )


class LiveCritic:
    def __init__(self, role_path="agents/roles/critic.md", model=None):
        self.model = model
        self.role = _read(role_path)

    def review(self, *, task_statement: str, rubric: str, artifact: GeneratorArtifact):
        stable = f"""{self.role}

IMMUTABLE TASK:
{task_statement}

IMMUTABLE RUBRIC:
{rubric}

OUTPUT SCHEMA:
{json.dumps(CriticArtifact.model_json_schema(), ensure_ascii=False)}
"""
        volatile = f"""GENERATOR ARTIFACT ONLY:
{artifact.model_dump_json(indent=2)}
"""
        return call_json_cached(
            stable_prefix=stable,
            volatile_suffix=volatile,
            schema=CriticArtifact,
            effort="medium",
            max_tokens=1200,
            model=self.model,
        )


class LivePanelCritic:
    def __init__(self, role: str, model=None):
        self.role_name = role
        self.model = model
        self.role = _read(f"agents/roles/{role}.md")
        self.rubric = _read(f"evals/rubrics/{role}.md")

    def review(self, *, task_statement: str, code: str):
        stable = f"""{self.role}

RUBRIC:
{self.rubric}

TASK:
{task_statement}

SCHEMA:
{json.dumps(PanelCriticArtifact.model_json_schema(), ensure_ascii=False)}
"""
        volatile = f"""ITEM SOURCE:
```python
{code}
```

Set reviewer_role to `{self.role_name}`."""
        return call_json_cached(
            stable_prefix=stable,
            volatile_suffix=volatile,
            schema=PanelCriticArtifact,
            effort="medium",
            max_tokens=1200,
            model=self.model,
        )
