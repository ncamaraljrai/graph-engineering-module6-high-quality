import unittest

from agents.plan_schema import Plan, Step
from agents.plan_validator import ValidationConfig, topological_order, validate_plan


def valid_plan():
    return Plan(
        objective="Review code",
        steps=[
            Step(id="s1", description="lint", tool="run_linter",
                 depends_on=[], requires=["code"], produces="lint_findings",
                 success_criterion="findings array exists"),
            Step(id="s2", description="verify", tool=None,
                 depends_on=["s1"], requires=["lint_findings"],
                 produces="verified_findings",
                 success_criterion="all line references are valid"),
        ],
        completion_criterion="verified_findings can be serialized as review JSON",
    )


class PlanValidatorTests(unittest.TestCase):
    def test_valid_plan(self):
        self.assertEqual(validate_plan(valid_plan()), [])

    def test_dangling_dependency(self):
        p = valid_plan()
        p.steps[1].depends_on = ["nope"]
        self.assertTrue(any(x.startswith("dangling_dependency") for x in validate_plan(p)))

    def test_cycle(self):
        p = valid_plan()
        p.steps[0].depends_on = ["s2"]
        self.assertTrue(any(x.startswith("cycle") for x in validate_plan(p)))

    def test_forward_dependency(self):
        p = valid_plan()
        p.steps[0].depends_on = ["s2"]
        self.assertTrue(any(x.startswith("forward_dependency") for x in validate_plan(p)))

    def test_unknown_tool(self):
        p = valid_plan()
        p.steps[0].tool = "magic"
        self.assertTrue(any(x.startswith("unknown_tool") for x in validate_plan(p)))

    def test_unsatisfied_required_input(self):
        p = valid_plan()
        p.steps[0].requires = ["churn_score"]
        self.assertTrue(any(x.startswith("unsatisfied_input") for x in validate_plan(p)))

    def test_step_bound(self):
        p = valid_plan()
        for n in range(3, 8):
            p.steps.append(
                Step(id=f"s{n}", description="extra", tool=None,
                     depends_on=["s2"], requires=["verified_findings"],
                     produces=f"x{n}", success_criterion="artifact exists")
            )
        self.assertTrue(any(x.startswith("step_bound") for x in validate_plan(p)))

    def test_vague_completion(self):
        p = valid_plan()
        p.completion_criterion = "done"
        self.assertTrue(any(x.startswith("completion_criterion") for x in validate_plan(p)))

    def test_topological_order(self):
        self.assertEqual(topological_order(valid_plan()), ["s1", "s2"])


if __name__ == "__main__":
    unittest.main()
