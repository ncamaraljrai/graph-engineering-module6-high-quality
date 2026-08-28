"""Offline dataset validation: zero model calls."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


def load(path: str) -> list[dict]:
    rows = []
    seen = set()
    for lineno, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        d = json.loads(line)
        cid = d["id"]
        if cid in seen:
            raise ValueError(f"{path}:{lineno}: duplicate id {cid}")
        seen.add(cid)
        rows.append(d)
    return rows


def main() -> int:
    measurement = load("evals/dataset.jsonl")
    dev = load("evals/devset.jsonl")

    errors = []
    if not (20 <= len(measurement) <= 30):
        errors.append(f"measurement set must have 20-30 items, got {len(measurement)}")
    if len(dev) != 5:
        errors.append(f"devset must have exactly 5 items, got {len(dev)}")

    overlap = set(x["id"] for x in measurement) & set(x["id"] for x in dev)
    if overlap:
        errors.append(f"measurement/dev ids overlap: {sorted(overlap)}")

    difficulty = Counter(x.get("difficulty") for x in measurement)
    if set(difficulty) != {"easy", "medium", "hard"}:
        errors.append(f"need easy/medium/hard coverage, got {dict(difficulty)}")

    for item in measurement + dev:
        for key in ("id", "difficulty", "input", "expected", "notes"):
            if key not in item:
                errors.append(f"{item.get('id','?')}: missing {key}")
        if not item.get("expected", {}).get("defects"):
            errors.append(f"{item.get('id','?')}: expected.defects is empty")
        code = item.get("input", {}).get("code", "")
        n_lines = len(code.splitlines())
        for defect in item.get("expected", {}).get("defects", []):
            line = defect.get("line", 0)
            if not (1 <= line <= n_lines):
                errors.append(
                    f"{item['id']}: defect line {line} outside 1..{n_lines}"
                )

    print(f"measurement items: {len(measurement)}")
    print(f"dev items:         {len(dev)}")
    print(f"difficulty:        {dict(difficulty)}")
    if errors:
        for e in errors:
            print("ERROR", e)
        return 1
    print("dataset validation: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
