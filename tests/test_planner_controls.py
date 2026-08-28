import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agents.demo_planning_backend import DemoPlanningBackend
from agents.planner import PlanningAgent, PlannerConfig
from evals.run_planning_demo import OBJECTIVE


CASE = {
    "id": "item-999",
    "difficulty": "hard",
    "input": {
        "file_name": "preview.py",
        "code": "import requests\n\ndef preview(url):\n    return requests.get(url).text",
    },
    "expected": {
        "defects": [{"line": 4, "category": "ssrf", "severity": "critical"}]
    },
}


class PlannerControlTests(unittest.TestCase):
    def run_agent(self, strategy="preserving", threshold=2, policy="first-only"):
        td = tempfile.mkdtemp(prefix="m4-test-")
        self.addCleanup(lambda: shutil.rmtree(td, ignore_errors=True))
        backend = DemoPlanningBackend(
            inject_invalid_initial=False,
            failure_policy={CASE["id"]: policy},
        )
        agent = PlanningAgent(
            backend,
            config=PlannerConfig(
                max_replans=5, failure_threshold=threshold,
                replan_strategy=strategy, max_total_steps=10
            ),
            out_root=td,
        )
        return agent.run(CASE, OBJECTIVE)

    def test_preserving_does_not_repeat_successful_scope_step(self):
        r = self.run_agent("preserving", 2, "first-only")
        self.assertEqual(r["execution_history"].count("s0"), 1)

    def test_naive_repeats_successful_scope_step(self):
        r = self.run_agent("naive", 2, "first-only")
        self.assertEqual(r["execution_history"].count("s0"), 2)
        self.assertGreater(r["metrics"]["duplicated_step_executions"], 0)

    def test_two_strikes_escalates_persistent_failure(self):
        r = self.run_agent("preserving", 2, "persistent")
        self.assertEqual(r["failure_counts"].get("s1"), 2)
        self.assertGreaterEqual(r["metrics"]["escalations"], 1)
        out = json.loads(r["output"])
        self.assertTrue(out["incomplete"])
        self.assertTrue(out["missing"])
        self.assertTrue(out["next_action"])

    def test_one_strike_loses_transient_recovery(self):
        r = self.run_agent("preserving", 1, "transient")
        out = json.loads(r["output"])
        self.assertTrue(out["incomplete"])

    def test_two_strikes_recovers_transient_failure(self):
        r = self.run_agent("preserving", 2, "transient")
        out = json.loads(r["output"])
        self.assertFalse(out.get("incomplete", False))

    def test_artifacts_are_bounded(self):
        r = self.run_agent("preserving", 2, "none")
        self.assertTrue(all(len(a["produced_value"]) <= 1200 for a in r["artifacts"]))


if __name__ == "__main__":
    unittest.main()
