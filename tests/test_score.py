import json
import unittest

from evals.score import score_item


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.expected = {
            "defects": [
                {"line": 2, "category": "index_error", "severity": "high"},
                {"line": 4, "category": "resource_leak", "severity": "medium"},
            ]
        }

    def test_perfect(self):
        out = json.dumps({
            "findings": [
                {"line": 2, "category": "off_by_one", "severity": "high", "rationale": "x"},
                {"line": 4, "category": "resource_leak", "severity": "medium", "rationale": "x"},
            ]
        })
        self.assertEqual(score_item(self.expected, out)["score"], 1.0)

    def test_one_missed(self):
        out = json.dumps({
            "findings": [
                {"line": 2, "category": "index_error", "severity": "high", "rationale": "x"}
            ]
        })
        result = score_item(self.expected, out)
        self.assertAlmostEqual(result["detail"]["recall"], 0.5)
        self.assertAlmostEqual(result["score"], 2/3, places=5)

    def test_false_positive(self):
        out = json.dumps({
            "findings": [
                {"line": 2, "category": "index_error", "severity": "high", "rationale": "x"},
                {"line": 9, "category": "sql_injection", "severity": "high", "rationale": "x"},
            ]
        })
        result = score_item(self.expected, out)
        self.assertAlmostEqual(result["detail"]["precision"], 0.5)

    def test_invalid_json_scores_zero(self):
        self.assertEqual(score_item(self.expected, "not json")["score"], 0.0)


if __name__ == "__main__":
    unittest.main()
