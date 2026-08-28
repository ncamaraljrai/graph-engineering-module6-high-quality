"""Mechanical gate for the code-review reflection loop.

Every check here is cheaper and more reproducible than asking a model.
"""

from __future__ import annotations
import json
import re

SEVERITIES = {"low", "medium", "high", "critical"}
REQUIRED = {"line", "category", "severity", "rationale"}

def _normalise_category(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")

def parse_draft(draft: str) -> tuple[dict | None, str | None]:
    text = (draft or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"RQ1 valid-structure: invalid JSON ({exc})"
    if not isinstance(parsed, dict) or not isinstance(parsed.get("findings"), list):
        return None, "RQ1 valid-structure: expected object containing findings[]"
    return parsed, None

def check(task_input: str, draft: str) -> list[str]:
    """Return mechanical violations. Empty means the draft passed."""
    violations: list[str] = []
    parsed, error = parse_draft(draft)
    if error:
        return [error]

    findings = parsed["findings"]
    if len(findings) > 12:
        violations.append(
            f"RQ5 bounded-output: {len(findings)} findings exceeds maximum 12"
        )

    max_line = len((task_input or "").splitlines())
    seen: set[tuple[int, str]] = set()

    for index, finding in enumerate(findings, 1):
        if not isinstance(finding, dict):
            violations.append(f"RQ2 required-fields: finding {index} is not an object")
            continue

        missing = REQUIRED - set(finding)
        if missing:
            violations.append(
                f"RQ2 required-fields: finding {index} missing {sorted(missing)}"
            )
            continue

        try:
            line = int(finding["line"])
        except Exception:
            violations.append(
                f"RQ2 required-fields: finding {index} line is not an integer"
            )
            continue

        if line < 1 or line > max_line:
            violations.append(
                f"RQ3/DF3 valid-line-reference: finding {index} cites line {line}; "
                f"valid range is 1..{max_line}"
            )

        severity = str(finding["severity"]).lower()
        if severity not in SEVERITIES:
            violations.append(
                f"RQ2 required-fields: finding {index} severity {severity!r} is invalid"
            )

        if not str(finding["category"]).strip():
            violations.append(
                f"RQ2 required-fields: finding {index} category is blank"
            )
        if not str(finding["rationale"]).strip():
            violations.append(
                f"RQ2 required-fields: finding {index} rationale is blank"
            )

        key = (line, _normalise_category(finding["category"]))
        if key in seen:
            violations.append(
                f"RQ4/DF4 no-duplicate-findings: duplicate {key}"
            )
        seen.add(key)

    return violations

def regression_check(previous: list[str], current: list[str]) -> list[str]:
    """Return newly-introduced deterministic failures."""
    before = set(previous)
    return [v for v in current if v not in before]
