"""Generator–critic pair with typed artifacts and gates."""

from __future__ import annotations

import json
from pathlib import Path

from agents.gates_multiagent import gate_critic, gate_generator
from evals.score import score_item


def run_gen_critic(
    *, project_root: Path, case: dict, generator, critic,
    out_root: Path, max_iterations: int = 3
) -> dict:
    out_dir = out_root / case["id"]
    out_dir.mkdir(parents=True, exist_ok=True)

    gate_failures = 0
    gate_checks = 0
    scores: list[float] = []
    artifacts = []
    best_score = -1.0
    best_output = None
    best_iteration = 0
    total_assumptions = 0
    rejected_assumptions = 0
    blocking = 0
    accept_at_1 = False

    g = generator.produce(project_root=project_root, case=case, iteration=1)

    for iteration in range(1, max_iterations + 1):
        # Generator handoff gate.
        gate_checks += 1
        g_errors = gate_generator(
            project_root=project_root,
            task_input=case["input"]["code"],
            artifact=g,
        )
        if g_errors:
            gate_failures += 1
            # One retry in this deterministic implementation: re-produce same iteration.
            g = generator.produce(project_root=project_root, case=case, iteration=iteration)
            g_errors = gate_generator(
                project_root=project_root,
                task_input=case["input"]["code"],
                artifact=g,
            )
            if g_errors:
                raise RuntimeError(f"Generator gate escalation: {g_errors}")

        score = float(score_item(case["expected"], g.output)["score"])
        scores.append(score)
        if score > best_score:
            best_score = score
            best_output = g.output
            best_iteration = iteration

        total_assumptions += len(g.assumptions)

        c = critic.review(
            project_root=project_root, case=case,
            generator=g, iteration=iteration
        )

        # Critic handoff gate.
        gate_checks += 1
        c_errors = gate_critic(
            project_root=project_root,
            task_input=case["input"]["code"],
            artifact=c,
        )
        if c_errors:
            gate_failures += 1
            c = critic.review(
                project_root=project_root, case=case,
                generator=g, iteration=iteration
            )
            c_errors = gate_critic(
                project_root=project_root,
                task_input=case["input"]["code"],
                artifact=c,
            )
            if c_errors:
                raise RuntimeError(f"Critic gate escalation: {c_errors}")

        rejected_assumptions += len(c.rejected_assumptions)
        blocking += sum(x.severity == "blocking" for x in c.defects)
        if iteration == 1 and c.decision == "accept":
            accept_at_1 = True

        record = {
            "iteration": iteration,
            "generator_artifact": g.model_dump(),
            "generator_gate": {"valid": not g_errors, "violations": g_errors},
            "critic_artifact": c.model_dump(),
            "critic_gate": {"valid": not c_errors, "violations": c_errors},
            "score": score,
        }
        (out_dir / f"iter-{iteration}.json").write_text(
            json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        artifacts.append(record)

        if c.decision == "accept":
            break

        if iteration < max_iterations:
            g = generator.revise(
                project_root=project_root, case=case,
                prior=g, critic=c, iteration=iteration + 1
            )

    result = {
        "case_id": case["id"],
        "best_output": best_output,
        "best_score": best_score,
        "best_iteration": best_iteration,
        "iterations": len(artifacts),
        "accept_at_1": accept_at_1,
        "blocking_defects_found": blocking,
        "assumptions_declared": total_assumptions,
        "assumptions_rejected": rejected_assumptions,
        "gate_failure_rate": gate_failures / gate_checks if gate_checks else 0.0,
        "scores": scores,
    }
    (out_dir / "result.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return result
