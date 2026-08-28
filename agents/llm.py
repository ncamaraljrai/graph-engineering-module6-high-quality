"""Shared Anthropic client for the graph-engineering labs.

The module intentionally stays small. It centralises:
- the model id,
- effort configuration,
- token counting,
- usage accounting,
- structured JSON validation.

Important course constraint:
Current Opus/Sonnet 5 requests use `output_config={"effort": ...}`.
Do NOT set temperature, top_p, or top_k in this harness.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

MODEL = os.environ.get("EVAL_MODEL", "claude-opus-5")

# The Module 1 lab brief explicitly provides these Opus 5 prices.
# For a substituted model, override both values in the environment.
INPUT_PRICE_PER_MTOK = float(os.environ.get("EVAL_INPUT_PRICE_PER_MTOK", "5"))
OUTPUT_PRICE_PER_MTOK = float(os.environ.get("EVAL_OUTPUT_PRICE_PER_MTOK", "25"))

_client = anthropic.Anthropic()
T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    latency_ms: float = 0.0

    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_creation_input_tokens
            + self.cache_read_input_tokens
        )

    @property
    def cost_usd(self) -> float:
        # Cached-token pricing is intentionally not invented here because the
        # lab brief only supplies normal input/output prices.
        return (
            self.input_tokens / 1_000_000 * INPUT_PRICE_PER_MTOK
            + self.output_tokens / 1_000_000 * OUTPUT_PRICE_PER_MTOK
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class UsageLedger:
    """Accumulates usage across calls without hiding the arithmetic."""

    def __init__(self) -> None:
        self.calls: list[Usage] = []

    def add(self, usage: Usage) -> None:
        self.calls.append(usage)

    @property
    def input_tokens(self) -> int:
        return sum(x.input_tokens for x in self.calls)

    @property
    def output_tokens(self) -> int:
        return sum(x.output_tokens for x in self.calls)

    @property
    def cached_tokens(self) -> int:
        return sum(
            x.cache_creation_input_tokens + x.cache_read_input_tokens
            for x in self.calls
        )

    @property
    def cost_usd(self) -> float:
        return sum(x.cost_usd for x in self.calls)

    def summary(self) -> dict[str, Any]:
        return {
            "model": MODEL,
            "calls": len(self.calls),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cached_tokens": self.cached_tokens,
            "cost_usd": round(self.cost_usd, 8),
        }


def _text_from_response(response: Any) -> str:
    parts = [
        block.text
        for block in response.content
        if getattr(block, "type", None) == "text"
    ]
    return "\n".join(parts).strip()


def _usage(response: Any, latency_ms: float) -> Usage:
    u = response.usage
    return Usage(
        model=MODEL,
        input_tokens=int(getattr(u, "input_tokens", 0) or 0),
        output_tokens=int(getattr(u, "output_tokens", 0) or 0),
        cache_creation_input_tokens=int(
            getattr(u, "cache_creation_input_tokens", 0) or 0
        ),
        cache_read_input_tokens=int(
            getattr(u, "cache_read_input_tokens", 0) or 0
        ),
        latency_ms=latency_ms,
    )


def call(
    prompt: str,
    *,
    system: str | None = None,
    max_tokens: int = 1024,
    effort: str = "high",
    model: str | None = None,
) -> tuple[str, Usage]:
    """Make one text-in/text-out model call and return text plus usage."""
    chosen_model = model or MODEL
    request: dict[str, Any] = {
        "model": chosen_model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        request["system"] = system
    if effort:
        request["output_config"] = {"effort": effort}

    started = time.perf_counter()
    response = _client.messages.create(**request)
    latency_ms = (time.perf_counter() - started) * 1000

    # A refusal is a normal API response and must remain visible to the caller.
    if getattr(response, "stop_reason", None) == "refusal":
        text = "[MODEL REFUSED — stop_reason: refusal]"
    else:
        text = _text_from_response(response)

    usage = _usage(response, latency_ms)
    if usage.model != chosen_model:
        usage = Usage(**{**usage.to_dict(), "model": chosen_model})
    return text, usage


def count_tokens(prompt: str, *, system: str | None = None, model: str | None = None) -> int:
    """Count prompt tokens without running inference."""
    request: dict[str, Any] = {
        "model": model or MODEL,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        request["system"] = system
    result = _client.messages.count_tokens(**request)
    return int(result.input_tokens)


def call_json(
    prompt: str,
    schema: type[T],
    *,
    system: str | None = None,
    max_tokens: int = 1024,
    effort: str = "high",
    model: str | None = None,
) -> tuple[T, Usage]:
    """Call the model with a JSON-schema output contract and validate with Pydantic.

    The course requires machine-readable judge/agent artifacts. We use the
    model's output format plus local Pydantic validation, so malformed data
    cannot silently enter the harness.
    """
    chosen_model = model or MODEL
    request: dict[str, Any] = {
        "model": chosen_model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
        "output_config": {
            "effort": effort,
            "format": {
                "type": "json_schema",
                "schema": schema.model_json_schema(),
            },
        },
    }
    if system:
        request["system"] = system

    started = time.perf_counter()
    response = _client.messages.create(**request)
    latency_ms = (time.perf_counter() - started) * 1000
    text = _text_from_response(response)
    usage = _usage(response, latency_ms)
    if usage.model != chosen_model:
        usage = Usage(**{**usage.to_dict(), "model": chosen_model})

    try:
        parsed = schema.model_validate_json(text)
    except ValidationError as exc:
        raise ValueError(
            "Model returned JSON that did not satisfy the requested schema"
        ) from exc
    return parsed, usage


def call_json_cached(
    *,
    stable_prefix: str,
    volatile_suffix: str,
    schema: type[T],
    max_tokens: int = 1200,
    effort: str = "high",
    model: str | None = None,
) -> tuple[T, Usage]:
    """Structured call with an explicitly cacheable stable prompt prefix.

    The immutable task + rubric belong in `stable_prefix`; the current draft
    belongs in `volatile_suffix`. Anthropic prompt caching is a prefix cache, so
    stable-before-volatile is both correct reflection design and cost control.

    This code is intentionally isolated here because caching API details may
    evolve independently of the rest of the lab.
    """
    chosen_model = model or MODEL
    system_blocks = [
        {
            "type": "text",
            "text": stable_prefix,
            "cache_control": {"type": "ephemeral"},
        }
    ]
    request: dict[str, Any] = {
        "model": chosen_model,
        "max_tokens": max_tokens,
        "system": system_blocks,
        "messages": [{"role": "user", "content": volatile_suffix}],
        "output_config": {
            "effort": effort,
            "format": {
                "type": "json_schema",
                "schema": schema.model_json_schema(),
            },
        },
    }
    started = time.perf_counter()
    response = _client.messages.create(**request)
    latency_ms = (time.perf_counter() - started) * 1000
    text = _text_from_response(response)
    usage = _usage(response, latency_ms)
    if usage.model != chosen_model:
        usage = Usage(**{**usage.to_dict(), "model": chosen_model})
    try:
        parsed = schema.model_validate_json(text)
    except ValidationError as exc:
        raise ValueError(
            "Model returned JSON that did not satisfy the requested schema"
        ) from exc
    return parsed, usage
