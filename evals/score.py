"""Deterministic scorer for the Track A code-review baseline."""

from __future__ import annotations

import json
import re
from typing import Any

CATEGORY_ALIASES = {
    "sql_injection": {"sql_injection", "injection_sql", "unsafe_sql"},
    "command_injection": {"command_injection", "shell_injection", "os_command_injection"},
    "path_traversal": {"path_traversal", "directory_traversal"},
    "hardcoded_secret": {"hardcoded_secret", "embedded_secret", "credential_exposure"},
    "resource_leak": {"resource_leak", "file_handle_leak", "unclosed_resource"},
    "division_by_zero": {"division_by_zero", "zero_division"},
    "index_error": {"index_error", "out_of_bounds", "off_by_one"},
    "mutable_default": {"mutable_default", "mutable_default_argument"},
    "missing_return": {"missing_return", "implicit_none_return"},
    "swallowed_exception": {"swallowed_exception", "bare_except", "exception_swallowing"},
    "race_condition": {"race_condition", "data_race"},
    "authz_bypass": {"authz_bypass", "missing_authorization", "authorization_bypass"},
    "n_plus_one": {"n_plus_one", "n_plus_one_query"},
    "blocking_async": {"blocking_async", "blocking_call_in_async"},
    "mutation_during_iteration": {"mutation_during_iteration", "dict_size_change"},
    "cache_key_scope": {"cache_key_scope", "tenant_cache_leak", "cross_tenant_cache"},
    "tls_verification_disabled": {"tls_verification_disabled", "insecure_tls"},
    "toctou": {"toctou", "time_of_check_time_of_use"},
    "deadlock": {"deadlock", "lock_order_inversion"},
    "ssrf": {"ssrf", "server_side_request_forgery"},
    "unsafe_deserialization": {"unsafe_deserialization", "pickle_deserialization"},
    "non_atomic_check_set": {"non_atomic_check_set", "check_then_act_race"},
    "pagination_loss": {"pagination_loss", "pagination_bug"},
    "float_money": {"float_money", "floating_point_money"},
    "unbounded_retry": {"unbounded_retry", "infinite_retry"},
    "timezone_naive": {"timezone_naive", "naive_datetime"},
}


def _canonical(category: str) -> str:
    raw = re.sub(r"[^a-z0-9]+", "_", (category or "").strip().lower()).strip("_")
    for canonical, aliases in CATEGORY_ALIASES.items():
        if raw == canonical or raw in aliases:
            return canonical
    return raw


def _parse(output: str) -> tuple[list[dict[str, Any]], str | None]:
    text = (output or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return [], f"invalid_json: {exc}"
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        return [], "output must be an object containing a findings list"
    findings = [x for x in data["findings"] if isinstance(x, dict)]
    return findings, None


def score_item(expected: dict, output: str) -> dict:
    """Return a reproducible defect-level precision/recall/F1 score."""
    predicted, parse_error = _parse(output)
    wanted = expected.get("defects", [])

    if parse_error:
        return {
            "score": 0.0,
            "detail": {
                "parse_error": parse_error,
                "precision": 0.0,
                "recall": 0.0,
                "f1": 0.0,
                "matched": [],
                "missed": wanted,
                "false_positives": [],
            },
        }

    expected_pairs = [
        (int(d["line"]), _canonical(d["category"]), d)
        for d in wanted
    ]
    predicted_pairs = [
        (int(f.get("line", -1)), _canonical(str(f.get("category", ""))), f)
        for f in predicted
    ]

    matched_expected: set[int] = set()
    matched_predicted: set[int] = set()
    matches = []

    for pi, (pline, pcat, finding) in enumerate(predicted_pairs):
        for ei, (eline, ecat, defect) in enumerate(expected_pairs):
            if ei in matched_expected:
                continue
            if pline == eline and pcat == ecat:
                matched_expected.add(ei)
                matched_predicted.add(pi)
                matches.append({
                    "line": eline,
                    "category": ecat,
                    "expected_severity": defect.get("severity"),
                    "reported_severity": finding.get("severity"),
                })
                break

    tp = len(matches)
    fp = len(predicted_pairs) - tp
    fn = len(expected_pairs) - tp

    if tp + fp:
        precision = tp / (tp + fp)
    else:
        precision = 1.0 if not expected_pairs else 0.0

    if tp + fn:
        recall = tp / (tp + fn)
    else:
        recall = 1.0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )

    missed = [
        d for i, (_, _, d) in enumerate(expected_pairs)
        if i not in matched_expected
    ]
    false_positives = [
        f for i, (_, _, f) in enumerate(predicted_pairs)
        if i not in matched_predicted
    ]

    return {
        "score": round(f1, 6),
        "detail": {
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
            "matched": matches,
            "missed": missed,
            "false_positives": false_positives,
            "parse_error": None,
        },
    }
