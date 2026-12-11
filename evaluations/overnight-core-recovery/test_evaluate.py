"""Negative controls for the strict trace verifier; uses only committed evidence."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "evidence" / "raw"
FIXTURE = ROOT / "fixture.json"
EVALUATOR = ROOT / "evaluate.py"


class VerifierGateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.raw = Path(self.temp.name) / "raw"
        shutil.copytree(SOURCE, self.raw)
        self.output = Path(self.temp.name) / "assessment.json"

    def run_gate(self):
        return subprocess.run(
            [sys.executable, str(EVALUATOR), str(FIXTURE), str(self.raw), str(self.output)],
            capture_output=True, text=True, check=False)

    def test_original_traces_and_separate_incomplete_control(self):
        run = self.run_gate()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        result = json.loads(self.output.read_text())
        self.assertEqual(result["totals"], {
            "routing": {"expected": 36},
            "balance": {"agree": 30, "mismatch": 6},
            "evidence": {"complete": 36},
        })
        control = json.loads(self.output.with_name("completeness-control.json").read_text())
        self.assertEqual(control["assessment"]["routing"]["verdict"], "undetermined")
        self.assertEqual(control["assessment"]["evidence"]["overall"], "incomplete")

    def test_missing_trace_fails(self):
        (self.raw / "capped-offline_unknown-1.json").unlink()
        self.assertNotEqual(self.run_gate().returncode, 0)

    def test_duplicate_trace_fails(self):
        shutil.copy2(self.raw / "capped-offline_unknown-1.json", self.raw / "duplicate.json")
        self.assertNotEqual(self.run_gate().returncode, 0)

    def test_incomplete_trace_fails(self):
        path = self.raw / "capped-offline_unknown-1.json"
        trace = json.loads(path.read_text())
        next(x for x in trace["steps"] if x["sequence"] == "send_2").pop("rail_attempts")
        path.write_text(json.dumps(trace))
        self.assertNotEqual(self.run_gate().returncode, 0)

    def test_unexpected_balance_result_fails(self):
        path = self.raw / "capped-offline_unknown-1.json"
        trace = json.loads(path.read_text())
        trace["steps"][-1]["bridge_available_minor"] = trace["steps"][-1]["core_available_minor"]
        path.write_text(json.dumps(trace))
        self.assertNotEqual(self.run_gate().returncode, 0)

    def test_missing_terminal_recovery_makes_balance_undetermined(self):
        path = self.raw / "capped-offline_unknown-1.json"
        trace = json.loads(path.read_text())
        self.assertEqual(trace["steps"][-1]["sequence"], "second_auto_recovery")
        preceding = trace["steps"][-2]
        self.assertIsNotNone(preceding["bridge_available_minor"])
        self.assertIsNotNone(preceding["core_available_minor"])
        trace["steps"].pop()
        path.write_text(json.dumps(trace))

        run = self.run_gate()
        self.assertNotEqual(run.returncode, 0)
        result = json.loads(self.output.read_text())["results"]["capped-offline_unknown-1"]
        self.assertEqual(result["routing"]["verdict"], "expected")
        self.assertEqual(result["balance"]["terminal_observation"], "second_auto_recovery")
        self.assertEqual(result["balance"]["evidence"], "incomplete")
        self.assertEqual(result["balance"]["verdict"], "undetermined")
        self.assertIsNone(result["balance"]["bridge_minus_core_minor"])
        self.assertIn("second_auto_recovery", result["balance"]["missing"])

    def test_out_of_order_recovery_makes_balance_undetermined(self):
        path = self.raw / "capped-offline_unknown-1.json"
        trace = json.loads(path.read_text())
        trace["steps"][-2], trace["steps"][-3] = trace["steps"][-3], trace["steps"][-2]
        path.write_text(json.dumps(trace))

        run = self.run_gate()
        self.assertNotEqual(run.returncode, 0)
        result = json.loads(self.output.read_text())["results"]["capped-offline_unknown-1"]
        self.assertEqual(result["balance"]["verdict"], "undetermined")
        self.assertIn("ordered recovery observations", result["balance"]["missing"])

    def test_unavailable_terminal_core_balance_is_undetermined(self):
        path = self.raw / "capped-offline_unknown-1.json"
        trace = json.loads(path.read_text())
        trace["steps"][-1].pop("core_available_minor")
        path.write_text(json.dumps(trace))

        run = self.run_gate()
        self.assertNotEqual(run.returncode, 0)
        result = json.loads(self.output.read_text())["results"]["capped-offline_unknown-1"]
        self.assertEqual(result["routing"]["verdict"], "expected")
        self.assertEqual(result["balance"]["verdict"], "undetermined")
        self.assertEqual(result["balance"]["evidence"], "incomplete")
        self.assertIsNone(result["balance"]["synthetic_core_final_minor"])
        self.assertIsNone(result["balance"]["bridge_minus_core_minor"])


if __name__ == "__main__":
    unittest.main()
