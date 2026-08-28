"""Lab 1.1 verification plus low-vs-high effort comparison."""

from __future__ import annotations

import json
from pathlib import Path

from agents.llm import MODEL, UsageLedger, call, count_tokens

PROMPT = "In one sentence, state what an agentic workflow is."


def main() -> int:
    print("model:", MODEL)
    print("prompt tokens:", count_tokens(PROMPT))

    rows = []
    for effort in ("low", "high"):
        ledger = UsageLedger()
        text, usage = call(PROMPT, max_tokens=200, effort=effort)
        ledger.add(usage)
        row = {
            "effort": effort,
            "response": text,
            **ledger.summary(),
            "latency_ms": round(usage.latency_ms, 1),
        }
        rows.append(row)

        print(f"\n--- {effort} effort response ---")
        print(text)
        print(f"--- {effort} effort usage ---")
        print(json.dumps(row, indent=2, ensure_ascii=False))

    out = Path("runs/setup")
    out.mkdir(parents=True, exist_ok=True)
    (out / "effort-comparison.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    low, high = rows
    better_placeholder = (
        "REVIEW MANUALLY: compare the two one-sentence answers and state "
        "whether the additional high-effort cost bought material quality."
    )
    note = f"""# Lab 1.1 — Effort comparison

Model: `{MODEL}`

| Effort | Input tokens | Output tokens | Cost (USD) | Latency ms |
|---|---:|---:|---:|---:|
| low | {low['input_tokens']} | {low['output_tokens']} | {low['cost_usd']:.8f} | {low['latency_ms']:.1f} |
| high | {high['input_tokens']} | {high['output_tokens']} | {high['cost_usd']:.8f} | {high['latency_ms']:.1f} |

## Low-effort answer
{low['response']}

## High-effort answer
{high['response']}

## Did higher effort materially help?
{better_placeholder}
"""
    (out / "effort-comparison.md").write_text(note, encoding="utf-8")
    print("\nwrote runs/setup/effort-comparison.json")
    print("wrote runs/setup/effort-comparison.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
