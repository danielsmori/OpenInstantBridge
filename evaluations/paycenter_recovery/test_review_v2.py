"""Adversarial v1-review mutations, exercised through the offline runner."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evaluate import evaluate
from local import exercise
from run import write_json
from samples import make_case


class ReviewMutations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.traces = {}
        matrix = json.loads((HERE / "fixtures/v1/cases.json").read_text())
        for case in matrix["cases"]:
            if case.get("profile_pair"):
                for profile in ("legacy", "pipa"):
                    cls.traces[case["id"] + "--" + profile] = make_case(case["id"], profile)
        for trace in exercise():
            cls.traces[trace["case_id"]] = trace

    def offline_mutation(self, stem, mutation, reason, category=None):
        traces = copy.deepcopy(self.traces)
        mutation(traces[stem])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "traces"
            for name, trace in traces.items():
                write_json(source / (name + ".json"), trace)
            process = subprocess.run(
                [sys.executable, str(HERE / "run.py"), "--traces", str(source),
                 "--output", str(root / "out")], capture_output=True, text=True)
            self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
            result = json.loads((root / "out/results.json").read_text())
            self.assertLess(result["matched"], 24)
            row = next(row for row in result["results"] if row["case"] == stem)
            self.assertFalse(row["matched"])
            found = row["obligation_failures"] + [
                item for items in row["findings"].values() for item in items]
            self.assertIn(reason, found)
            if category:
                self.assertIn(reason, row["findings"][category])

    def test_seven_original_false_passes(self):
        cases = [
            ("A_replay--pipa", lambda t: t["responses"][1]["raw"].__setitem__(
                "PmtHubTrakId", "OTHER"), "replay_identity_conflict", "linkage"),
            ("E_distinct_same_amount--pipa", lambda t: t["responses"][1].__setitem__(
                "raw", {}), "accepted_provider_tracking_id_missing", "mapping"),
            ("C_http504_after_effect", lambda t: t["balance"].__setitem__(
                "held_minor", 10000), "held_balance_mismatch", "financial"),
            ("D_unavailable_inquiry", lambda t: t["balance"].__setitem__(
                "held_minor", 0), "held_balance_mismatch", "financial"),
            ("D_later_linked_resolution", lambda t: t["observations"][-2].__setitem__(
                "linked_to_original", False), "inquiry_operation_mismatch", "linkage"),
            ("C_http504_after_effect", lambda t: t["rail_events"][1].__setitem__(
                "status", "503"), "post_effect_504_missing", "evidence"),
            ("C_http504_after_effect", lambda t: t["observations"][2].__setitem__(
                "same_operation", False), "repeat_operation_mismatch", "linkage"),
        ]
        for stem, mutation, reason, category in cases:
            with self.subTest(reason=reason):
                self.offline_mutation(stem, mutation, reason, category)

    def test_inaccessible_and_malformed_ledger_do_not_create_false_discrepancy(self):
        for ledger, reason in ((None, "ledger_unavailable"),
                               ({"available": False, "records": None}, "ledger_unavailable"),
                               ({"available": True, "records": "bad"}, "ledger_malformed")):
            with self.subTest(ledger=ledger):
                trace = make_case("A_replay", "pipa")
                trace["feeds"]["ledger"] = ledger
                result = evaluate(trace)
                self.assertEqual(result["verdict"], "inconclusive")
                self.assertIn(reason, result["findings"]["evidence"])
                self.assertFalse(result["findings"]["financial"])

    def test_proven_duplicate_survives_inaccessible_ledger(self):
        trace = make_case("F_two_settlements_balanced", "pipa")
        trace["feeds"]["ledger"] = None
        result = evaluate(trace)
        self.assertEqual(result["verdict"], "altered")
        self.assertIn("duplicate_settlement:I-1", result["findings"]["financial"])
        self.assertIn("ledger_unavailable", result["findings"]["evidence"])

    def test_observed_amount_and_stable_reference_mutations(self):
        cases = [
            (lambda t: t["feeds"]["posting"]["records"][0].__setitem__(
                "amount_minor", 9999), "amount_or_currency_mismatch"),
            (lambda t: t["feeds"]["ledger"]["records"][0].__setitem__(
                "amount_minor", 9999), "amount_or_currency_mismatch"),
            (lambda t: t["feeds"]["ledger"]["records"][0].__setitem__(
                "account_id", "OTHER"), "financial_reference_mismatch"),
            (lambda t: t["feeds"]["posting"]["records"][0].__setitem__(
                "operation_id", "OTHER"), "financial_reference_mismatch"),
            (lambda t: t["rail_events"][0].__setitem__(
                "event_id", 999), "post_effect_504_missing"),
        ]
        for mutation, reason in cases:
            with self.subTest(reason=reason):
                self.offline_mutation("C_http504_after_effect", mutation, reason)


if __name__ == "__main__":
    unittest.main()
