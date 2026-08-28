import json
import unittest
from agents.gates import check
from agents.critique_schema import Critique, Issue

CODE = "def f(x):\n    return 1/x\n"

class GateTests(unittest.TestCase):
    def test_valid_draft_passes(self):
        draft = json.dumps({"findings":[{
            "line":2,"category":"division_by_zero","severity":"high",
            "rationale":"x == 0 raises ZeroDivisionError"
        }]})
        self.assertEqual(check(CODE, draft), [])

    def test_bad_line_fails(self):
        draft = json.dumps({"findings":[{
            "line":99,"category":"division_by_zero","severity":"high",
            "rationale":"bad line"
        }]})
        self.assertTrue(any("valid-line-reference" in x for x in check(CODE, draft)))

    def test_duplicate_fails(self):
        f = {"line":2,"category":"division by zero","severity":"high","rationale":"x"}
        draft = json.dumps({"findings":[f, dict(f)]})
        self.assertTrue(any("duplicate" in x for x in check(CODE, draft)))

    def test_blocking_forces_unsatisfactory(self):
        c = Critique(
            satisfactory=True,
            issues=[Issue(
                location="line 2", observation="wrong",
                rubric_criterion="RQ6", severity="blocking"
            )],
            revision_instructions=["fix"]
        )
        self.assertFalse(c.satisfactory)

if __name__ == "__main__":
    unittest.main()
