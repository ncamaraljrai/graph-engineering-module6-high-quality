import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agents.critique_schema import Issue
from agents.gates_multiagent import gate_critic, gate_generator
from agents.multiagent_schema import GeneratorArtifact, CriticArtifact
from agents.review_panel import jaccard, merge_panel
from agents.offline_multiagent_roles import panel_review


CODE = "def divide(a, b):\n    return a / b\n"


class MultiAgentContractTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="m5-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
        (self.root / "trace.json").write_text("{}", encoding="utf-8")

    def test_generator_requires_nontrivial_assumptions(self):
        a = GeneratorArtifact(
            output='{"findings":[]}',
            assumptions=[],
            unresolved=[],
            trace_id="trace.json",
        )
        errors = gate_generator(
            project_root=self.root, task_input=CODE, artifact=a
        )
        self.assertTrue(any("assumptions" in e for e in errors))

    def test_generator_line_reference_gate(self):
        a = GeneratorArtifact(
            output='{"findings":[{"line":99,"category":"x","severity":"high","rationale":"x"}]}',
            assumptions=["Input trust is not verified."],
            unresolved=[],
            trace_id="trace.json",
        )
        errors = gate_generator(
            project_root=self.root, task_input=CODE, artifact=a
        )
        self.assertTrue(any("invalid line" in e for e in errors))

    def test_blocking_defect_forces_non_accept(self):
        c = CriticArtifact(
            defects=[Issue(
                location="line 2", observation="bad", rubric_criterion="RQ6",
                severity="blocking"
            )],
            decision="accept",
            rationale="x",
            trace_id="trace.json",
        )
        self.assertNotEqual(c.decision, "accept")
        self.assertEqual(
            gate_critic(project_root=self.root, task_input=CODE, artifact=c),
            []
        )

    def test_jaccard(self):
        self.assertEqual(jaccard({1,2}, {2,3}), 1/3)

    def test_panel_merge_is_deterministic(self):
        case = {
            "id":"item-x",
            "input":{"code":"TOKEN = 'abc123'","file_name":"x.py"},
            "expected":{"defects":[]},
        }
        # write traces into project root
        arts = [
            panel_review(project_root=self.root, case=case, role=r)
            for r in ["correctness","security","robustness"]
        ]
        merged1 = merge_panel(arts).model_dump()
        merged2 = merge_panel(arts).model_dump()
        self.assertEqual(merged1, merged2)


if __name__ == "__main__":
    unittest.main()
