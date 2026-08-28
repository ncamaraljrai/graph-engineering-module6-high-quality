import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agents.workflow.chain import GatedChain
from agents.workflow.gates import gate_parse_to_risk, gate_risk_to_review
from agents.workflow.router import OfflineRouter
from agents.workflow.schemas import ParseInput
from agents.workflow.stages import identify_risk_areas, parse_source
from agents.workflow.orchestrator import SEED_ID, make_workers, synthesize


CASE_SECURITY = {
    "id": "item-005",
    "input": {"file_name":"q.py", "code":"def q(user):\n    return f\"SELECT * FROM t WHERE id={user}\""},
    "expected": {"defects":[{"line":2,"category":"sql_injection","severity":"critical"}]},
}


class WorkflowModule6Tests(unittest.TestCase):
    def test_parse_gate_passes_valid_parse(self):
        p = parse_source(ParseInput(**CASE_SECURITY["input"]))
        self.assertTrue(gate_parse_to_risk(CASE_SECURITY["input"]["code"], p).passed)

    def test_semantic_risk_gate_catches_controlled_omission(self):
        p = parse_source(ParseInput(**CASE_SECURITY["input"]))
        r = identify_risk_areas(
            p, case_id="item-005", inject_controlled_faults=True
        )
        v = gate_risk_to_review(CASE_SECURITY["input"]["code"], p, r)
        self.assertFalse(v.passed)
        self.assertTrue(any(x.startswith("semantic:") for x in v.violations))

    def test_gated_chain_rescues_omitted_security_area(self):
        td = Path(tempfile.mkdtemp(prefix="m6-chain-"))
        self.addCleanup(lambda: shutil.rmtree(td, ignore_errors=True))
        c = GatedChain(mode="gated", out_root=td)
        r = c.run(CASE_SECURITY, inject_controlled_faults=True)
        cats = {x["category"] for x in json.loads(r["output"])["findings"]}
        self.assertIn("sql_injection", cats)
        self.assertGreater(r["fallbacks"], 0)

    def test_ungated_chain_allows_silent_late_failure(self):
        td = Path(tempfile.mkdtemp(prefix="m6-chain-"))
        self.addCleanup(lambda: shutil.rmtree(td, ignore_errors=True))
        c = GatedChain(mode="ungated", out_root=td)
        r = c.run(CASE_SECURITY, inject_controlled_faults=True)
        cats = {x["category"] for x in json.loads(r["output"])["findings"]}
        self.assertNotIn("sql_injection", cats)
        self.assertTrue(r["gate_would_fire"])
        self.assertTrue(r["confident_output"])

    def test_router_has_other_fallback_for_low_confidence(self):
        case = {
            "id":"x",
            "input":{"file_name":"x.py","code":"def f(x):\n    y = x\n    z = y\n    return z\n    # extra"},
            "expected":{"defects":[]},
        }
        r = OfflineRouter()
        raw = r.decide(case)
        applied = r.apply_threshold(raw)
        self.assertEqual(applied.route, "other")

    def test_artifact_mode_preserves_seed_at_20(self):
        root = Path(".").resolve()
        handoffs, _ = make_workers(20, mode="artifact", run_index=0, trace_root=root)
        self.assertTrue(synthesize(handoffs, mode="artifact")["seed_survived"])

    def test_transcript_mode_can_silently_drop_seed(self):
        root = Path(".").resolve()
        observed = []
        for i in range(3):
            handoffs, _ = make_workers(20, mode="transcript", run_index=i, trace_root=root)
            result = synthesize(handoffs, mode="transcript")
            observed.append(result["seed_survived"])
            self.assertFalse(result["context_error"])
        self.assertTrue(any(not x for x in observed))


if __name__ == "__main__":
    unittest.main()
