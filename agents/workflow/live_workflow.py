"""Live-ready Module 6 workflow components.

Requires ANTHROPIC_API_KEY. Stable role/schema prefixes are cacheable; actual
token/cache/cost results must come from authenticated execution.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agents.llm import call_json_cached
from agents.workflow.schemas import RiskAreas, ReviewArtifact, RankedReview, RouteDecision

STAGE_CONFIG = {
    "parse_source": {
        "model": "cheap-capable-model",
        "effort": "low",
        "tools": False,
        "schema_constrained": True,
        "justification": "Extraction/normalization is deterministic locally; if model-backed, keep it cheap."
    },
    "identify_risk_areas": {
        "model": "cheap-capable-model",
        "effort": "low",
        "tools": False,
        "schema_constrained": True,
        "justification": "Short classification with constrained categories."
    },
    "review_areas": {
        "model": "default-course-model",
        "effort": "medium",
        "tools": True,
        "schema_constrained": True,
        "justification": "Evidence-heavy review benefits from tools and stronger reasoning."
    },
    "rank_findings": {
        "model": "cheap-capable-model",
        "effort": "low",
        "tools": False,
        "schema_constrained": True,
        "justification": "Ranking/deduplication should be code-first; model use is optional."
    },
}

ROUTER_STABLE = """You are a low-cost routing classifier.
Choose exactly one route: simple, standard, complex, other.
Use other when the input does not fit or confidence is insufficient.
Do not solve the task.
"""

def live_route(code: str):
    stable = ROUTER_STABLE + "\nSCHEMA:\n" + json.dumps(RouteDecision.model_json_schema())
    volatile = f"ITEM:\n```python\n{code}\n```"
    return call_json_cached(
        stable_prefix=stable,
        volatile_suffix=volatile,
        schema=RouteDecision,
        effort="low",
        max_tokens=350,
    )


def live_parallel_role_calls(role_callables):
    """Independent calls execute concurrently; caller records true wall time."""
    with ThreadPoolExecutor(max_workers=len(role_callables)) as pool:
        futures = [pool.submit(fn) for fn in role_callables]
        return [f.result() for f in futures]
