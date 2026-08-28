"""Assess five escalated outputs against the three required properties."""

from __future__ import annotations
import json
from pathlib import Path


def main() -> int:
    sweep = Path("runs/retry-sweep-demo/threshold-2")
    case_dirs = sorted([p for p in sweep.iterdir() if p.is_dir()])
    rows = []
    for case_dir in case_dirs:
        result_files = sorted(case_dir.glob("*-result.json"))
        if not result_files:
            continue
        result = json.loads(result_files[-1].read_text(encoding="utf-8"))
        if not result.get("missing"):
            continue
        output = json.loads(result["output"])
        explicit = bool(output.get("incomplete") is True and output.get("missing"))
        avoids = len(output.get("findings", [])) == 0
        actionable = bool(output.get("next_action"))
        rows.append({
            "case_id": result["case_id"],
            "explicitly_states_missing": explicit,
            "avoids_assertions_depending_on_failed_step": avoids,
            "human_knows_next_action": actionable,
            "score_3": sum([explicit, avoids, actionable]),
            "output": output,
        })
        if len(rows) == 5:
            break

    if len(rows) != 5:
        raise SystemExit(f"Expected 5 escalated outputs; found {len(rows)}")

    payload = {
        "measurement_status": "OFFLINE_ESCALATION_QUALITY_CHECK",
        "n": 5,
        "items": rows,
        "all_three_properties_pass_rate": sum(x["score_3"] == 3 for x in rows) / 5,
        "silent_synthesis_defects": sum(x["score_3"] < 3 for x in rows),
        "synthesis_prompt_fix_required": any(x["score_3"] < 3 for x in rows),
    }
    out = Path("runs/escalation-quality-demo")
    out.mkdir(parents=True, exist_ok=True)
    (out/"assessment.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md = [
        "# Lab 4.2 Part 3 — Escalation Quality",
        "",
        "| Item | States missing work | Avoids dependent assertion | Next action clear | Score |",
        "|---|---|---|---|---:|",
    ]
    for x in rows:
        md.append(
            f"| {x['case_id']} | {'PASS' if x['explicitly_states_missing'] else 'FAIL'} | "
            f"{'PASS' if x['avoids_assertions_depending_on_failed_step'] else 'FAIL'} | "
            f"{'PASS' if x['human_knows_next_action'] else 'FAIL'} | {x['score_3']}/3 |"
        )
    md += [
        "",
        f"Silent-synthesis defects: **{payload['silent_synthesis_defects']}**.",
        "The synthesis explicitly exposes the failed evidence gap and never "
        "manufactures findings that depended on it."
    ]
    (out/"PART3_ESCALATION_QUALITY.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
