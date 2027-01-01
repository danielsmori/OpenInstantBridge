"""Six independent v2 false-pass mutations through evaluator and offline CLI."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evaluate import evaluate
from run import write_json


class LocalConsistencyMutations(unittest.TestCase):
    def test_related_cases_share_consistency_rules(self):
        archive = HERE / "evidence/v2/traces"
        checks = (
            ("D_unavailable_inquiry", lambda t: t["rail_events"][0].__setitem__("status", "REJECTED"),
             "settlement_rail_status_conflict"),
            ("D_unrelated_inquiry", lambda t: t["observations"][-1].__setitem__("status", "REJECTED"),
             "independent_rail_status_conflict"),
            ("D_later_linked_resolution", lambda t: t["observations"][2].__setitem__("state", "SETTLED"),
             "pre_inquiry_state_inconsistent"),
            ("D_unavailable_inquiry", lambda t: t["observations"][3].__setitem__("replacement_blocked", False),
             "replacement_decision_conflict"),
        )
        for stem, mutate, reason in checks:
            with self.subTest(stem=stem, reason=reason):
                trace = json.loads((archive / (stem + ".json")).read_text())
                mutate(trace)
                result = evaluate(trace)
                self.assertNotEqual(result["verdict"], "clean")
                self.assertIn(reason, [item for group in result["findings"].values() for item in group])

    def test_later_inquiry_cannot_precede_first_inquiry(self):
        path = HERE / "evidence/v2/traces/D_later_linked_resolution.json"
        trace = json.loads(path.read_text())
        trace["observations"][4], trace["observations"][6] = (
            trace["observations"][6], trace["observations"][4])
        result = evaluate(trace)
        self.assertIn("later_inquiry_order_invalid", result["findings"]["evidence"])
        self.assertNotEqual(result["verdict"], "clean")

    def test_six_single_field_mutations(self):
        cases = (
            ("C_http504_after_effect", lambda t: t["rail_events"][0].__setitem__("status", "REJECTED"),
             "settlement_rail_status_conflict", "evidence"),
            ("C_http504_after_effect", lambda t: t["observations"][-1].__setitem__("status", "REJECTED"),
             "independent_rail_status_conflict", "evidence"),
            ("C_http504_after_effect", lambda t: t["observations"][3].__setitem__("replacement_blocked", False),
             "replacement_decision_conflict", "policy"),
            ("C_http504_after_effect", lambda t: t["instructions"][0].__setitem__("account_id", "OTHER"),
             "instruction_reference_mismatch", "linkage"),
            ("C_http504_after_effect", lambda t: t["observations"][2].__setitem__("state", "SETTLED"),
             "pre_inquiry_state_inconsistent", "evidence"),
            ("D_later_linked_resolution", lambda t: t["observations"][4].__setitem__("state", "SETTLED"),
             "premature_first_inquiry_finality", "evidence"),
        )
        archive = HERE / "evidence/v2/traces"
        original = {path.stem: json.loads(path.read_text()) for path in archive.glob("*.json")}
        self.assertEqual(len(original), 24)
        for stem, mutate, reason, category in cases:
            with self.subTest(stem=stem, reason=reason):
                traces = copy.deepcopy(original)
                mutate(traces[stem])
                scored = evaluate(traces[stem])
                self.assertNotEqual(scored["verdict"], "clean")
                self.assertIn(reason, scored["findings"][category])
                with tempfile.TemporaryDirectory() as temp:
                    folder = Path(temp)
                    for name, trace in traces.items():
                        write_json(folder / "traces" / (name + ".json"), trace)
                    process = subprocess.run([sys.executable, str(HERE / "run.py"),
                        "--traces", str(folder / "traces"), "--output", str(folder / "out")],
                        capture_output=True, text=True)
                    self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
                    results = json.loads((folder / "out/results.json").read_text())
                    self.assertLess(results["matched"], 24)
                    row = next(item for item in results["results"] if item["case"] == stem)
                    self.assertFalse(row["matched"])
                    self.assertIn(reason, row["findings"][category])


if __name__ == "__main__":
    unittest.main()
