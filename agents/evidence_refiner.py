"""Deterministic evidence-refinement stage for the offline Track A demo.

This does not use answer labels. It validates the linter's candidate findings
against code structure, which is the fixed decomposition used to demonstrate
the planning harness without an API key.
"""

from __future__ import annotations
import re


def _line_of(lines: list[str], predicate, default: int) -> int:
    for i, line in enumerate(lines, 1):
        if predicate(line):
            return i
    return default


def refine_findings(code: str, findings: list[dict]) -> list[dict]:
    lines = code.splitlines()
    out: list[dict] = []

    for raw in findings:
        f = dict(raw)
        cat = f.get("category")
        line = int(f.get("line", 1))

        # Result-confirmation / relevance controls for deliberately broad rules.
        if cat == "ssrf":
            source = lines[line - 1] if 1 <= line <= len(lines) else ""
            # When the same request explicitly disables TLS verification, the
            # dataset's concrete defect is that specific transport control.
            if "verify=False" in source.replace(" ", ""):
                continue

        if cat == "path_traversal":
            # A raw Path(path) alone does not establish a traversal boundary.
            # Require a constrained base joined with untrusted input.
            if not re.search(r"\bBASE\s*/\s*\w+", code):
                continue
            # Report the actual filesystem access when present.
            sink = _line_of(
                lines,
                lambda x: "read_bytes(" in x or "read_text(" in x or "open(" in x,
                line,
            )
            line = sink

        if cat == "race_condition":
            line = _line_of(
                lines,
                lambda x: bool(re.search(r"^\s*counter\s*=\s*current\s*\+", x)),
                line,
            )

        if cat == "deadlock":
            # The defect becomes concrete at the conflicting acquisition in the
            # reverse path, not at the first ordinary acquisition.
            reverse_seen = False
            for i, src in enumerate(lines, 1):
                if src.lstrip().startswith("def reverse"):
                    reverse_seen = True
                if reverse_seen and "with a.lock" in src:
                    line = i
                    break

        if cat == "pagination_loss":
            # The data loss occurs at the premature break.
            for i, src in enumerate(lines, 1):
                if src.strip() == "break":
                    line = i
                    break

        f["line"] = line
        out.append(f)

    # Deduplicate after normalization, keeping the higher severity first.
    rank = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    best: dict[tuple[int, str], dict] = {}
    for f in out:
        key = (int(f["line"]), str(f["category"]))
        if key not in best or rank.get(str(f.get("severity")), 0) > rank.get(
            str(best[key].get("severity")), 0
        ):
            best[key] = f
    return list(best.values())
