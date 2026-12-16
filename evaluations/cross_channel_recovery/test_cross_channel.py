import copy
import json
import tempfile
import unittest
from pathlib import Path

try:
    from .evaluate import evaluate
    from .simulate import AppendOnlyStore, BankStore, decision, run_case
except ImportError:
    from evaluate import evaluate
    from simulate import AppendOnlyStore, BankStore, decision, run_case

BASE = Path(__file__).resolve().parent
CASES = {c["id"]: c for c in json.loads((BASE / "scenarios-v1.json").read_text())["cases"]}


class CrossChannelTests(unittest.TestCase):
    def trace(self, case, repetition=1):
        with tempfile.TemporaryDirectory() as folder:
            return run_case(CASES[case], repetition, folder)

    def test_full_matrix_and_provider_misses(self):
        expected = json.loads((BASE / "expected-v1.json").read_text())["case_expectations"]
        for case in CASES:
            for repetition in (1, 2, 3):
                with self.subTest(case=case, repetition=repetition):
                    result = evaluate(self.trace(case, repetition))
                    self.assertEqual(result["decision"], "hold")
                    self.assertEqual({x["financial"] for x in result["instructions"]},
                                     {expected[case]["financial"]})
        for case in ("CC02", "CC04", "CC07"):
            self.assertEqual(evaluate(self.trace(case))["provider_local"], "clean")

    def test_pre_reveal_decision_is_identical(self):
        settled = self.trace("CC01")["decision_snapshots"][0]
        rejected = self.trace("CC04")["decision_snapshots"][0]
        for record in (settled, rejected):
            snapshot = {k: v for k, v in record["snapshot"].items() if k != "instruction_id"}
            self.assertEqual(decision(snapshot)["action"], "hold")
        self.assertEqual(settled["proposed"], rejected["proposed"])
        self.assertEqual(decision({"authoritative_status": "REJECTED", "tick": 49,
                                   "deadline_tick": 50, "operator_authorized": True})["action"], "retry_B")
        self.assertEqual(decision({"authoritative_status": "REJECTED", "tick": 49,
                                   "deadline_tick": 50, "operator_authorized": False})["action"], "hold")
        self.assertEqual(decision({"authoritative_status": "REJECTED", "tick": 50,
                                   "deadline_tick": 50, "operator_authorized": True})["action"], "hold")

    def test_idempotent_restart_and_channel_scoped_replay(self):
        trace = self.trace("CC08")
        self.assertEqual(len([x for x in trace["bank_events"] if x["kind"] == "AUTHORIZATION"]), 1)
        self.assertEqual(len([x for x in trace["bank_events"] if x["kind"] == "STATUS_OBSERVATION"
                              and x["authoritative_status"] == "REJECTED"]), 1)
        self.assertEqual(len([x for x in trace["attempt_mapping"] if x["channel"] == "B"]), 1)
        self.assertEqual(evaluate(trace)["instructions"][0]["settlement_count"], 1)
        replay = self.trace("CC07")
        result = evaluate(replay)["instructions"][0]
        self.assertEqual(result["settlement_count"], 2)
        self.assertEqual(result["financial"], "duplicate_settlement")

    def test_negative_controls(self):
        paid = self.trace("CC01")
        missing_debit = copy.deepcopy(paid)
        missing_debit["bank_events"] = [x for x in missing_debit["bank_events"] if x["kind"] != "DEBIT"]
        self.assertEqual(evaluate(missing_debit)["instructions"][0]["financial"], "ledger_mismatch")
        missing_feed = copy.deepcopy(paid)
        missing_feed["feed_status"]["A"] = "missing"
        self.assertIn("incomplete_channel_feed", evaluate(missing_feed)["instructions"][0]["findings"])
        bad_map = copy.deepcopy(paid)
        bad_map["attempt_mapping"][0]["instruction_id"] = "OTHER"
        self.assertEqual(evaluate(bad_map)["instructions"][0]["financial"], "linkage_gap")
        duplicate = self.trace("CC02")
        duplicate["feed_status"]["A"] = "missing"
        finding = evaluate(duplicate)["instructions"][0]
        self.assertEqual(finding["financial"], "duplicate_settlement")
        self.assertIn("incomplete_channel_feed", finding["findings"])

    def test_no_rewrite_of_durable_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            bank = BankStore(Path(folder) / "bank.sqlite")
            item = {"instruction_id": "I1", "beneficiary_token": "SYN", "amount_minor": 100,
                    "currency": "USD", "deadline_tick": 50}
            self.assertTrue(bank.register(item))
            with self.assertRaises(ValueError):
                bank.register({**item, "amount_minor": 200})
            event = {"event_id": "E1", "kind": "HOLD", "tick": 1, "instruction_id": "I1", "amount_minor": 100}
            self.assertTrue(bank.append(event))
            self.assertFalse(bank.append(event))
            with self.assertRaises(ValueError):
                bank.append({**event, "amount_minor": 200})
            bank.close()
            reopened = AppendOnlyStore(Path(folder) / "bank.sqlite")
            with self.assertRaises(ValueError):
                reopened.append({**event, "amount_minor": 200})
            reopened.close()


if __name__ == "__main__":
    unittest.main()
