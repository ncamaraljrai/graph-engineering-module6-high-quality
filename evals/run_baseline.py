"""Run the frozen zero-shot baseline exactly once per dataset item."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import time
from pathlib import Path

from agents.llm import MODEL, UsageLedger, call
from evals.score import score_item

DATASET_VERSION = "code-review-v1"


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{n}: {exc}") from exc
    return rows


def prompt_hash(template: str) -> str:
    return hashlib.sha256(template.encode("utf-8")).hexdigest()[:16]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", default="evals/dataset.jsonl")
    p.add_argument("--prompt", default="evals/prompt_baseline.txt")
    p.add_argument("--run-name", required=True, help="e.g. run1 or run2")
    p.add_argument("--effort", default="low")
    p.add_argument("--max-tokens", type=int, default=1200)
    args = p.parse_args()

    dataset_path = Path(args.dataset)
    prompt_path = Path(args.prompt)
    cases = load_jsonl(dataset_path)
    template = prompt_path.read_text(encoding="utf-8")

    out_dir = Path("runs/baseline") / args.run_name
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger = UsageLedger()
    scores = []
    latencies = []
    started = time.perf_counter()

    for index, item in enumerate(cases, 1):
        prompt = (
            template
            .replace("{file_name}", item["input"]["file_name"])
            .replace("{code}", item["input"]["code"])
        )
        print(f"[{index:02d}/{len(cases):02d}] {item['id']}", flush=True)

        # EXACTLY ONE model call per measurement item.
        output, usage = call(
            prompt,
            max_tokens=args.max_tokens,
            effort=args.effort,
        )
        ledger.add(usage)
        result = score_item(item["expected"], output)
        scores.append(result["score"])
        latencies.append(usage.latency_ms)

        artifact = {
            "id": item["id"],
            "difficulty": item["difficulty"],
            "input": item["input"],
            "expected": item["expected"],
            "notes": item["notes"],
            "model": MODEL,
            "effort": args.effort,
            "raw_output": output,
            "score": result["score"],
            "score_detail": result["detail"],
            "usage": usage.to_dict(),
        }
        (out_dir / f"{item['id']}.json").write_text(
            json.dumps(artifact, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    wall_clock_s = time.perf_counter() - started
    summary = {
        "run_name": args.run_name,
        "dataset_version": DATASET_VERSION,
        "dataset_path": str(dataset_path),
        "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "prompt_path": str(prompt_path),
        "prompt_sha256": hashlib.sha256(prompt_path.read_bytes()).hexdigest(),
        "prompt_hash_short": prompt_hash(template),
        "model": MODEL,
        "effort": args.effort,
        "n_items": len(cases),
        "mean_score": round(statistics.mean(scores), 6),
        "median_score": round(statistics.median(scores), 6),
        "per_item_scores": {
            item["id"]: score for item, score in zip(cases, scores)
        },
        "total_input_tokens": ledger.input_tokens,
        "total_output_tokens": ledger.output_tokens,
        "total_cost_usd": round(ledger.cost_usd, 8),
        "wall_clock_seconds": round(wall_clock_s, 3),
        "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "raw_artifact_directory": str(out_dir),
    }

    summary_path = Path("runs/baseline") / f"summary-{args.run_name}.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\nmean score: {summary['mean_score']:.3f}")
    print(f"total cost: ${summary['total_cost_usd']:.6f}")
    print(f"summary: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
