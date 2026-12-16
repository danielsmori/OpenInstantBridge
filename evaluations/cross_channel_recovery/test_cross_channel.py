import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    from .evaluate import evaluate
    from .simulate import AppendOnlyStore, BankStore, decision, dispatch, run_case
except ImportError:
    from evaluate import evaluate
    from simulate import AppendOnlyStore, BankStore, decision, dispatch, run_case

BASE = Path(__file__).resolve().parent
CASES = {c["id"]: c for c in json.loads((BASE / "scenarios-v1.json").read_text())["cases"]}


class CrossChannelTests(unittest.TestCase):
    def trace(self, case, repetition=1):
        with tempfile.TemporaryDirectory() as folder:
            return run_case(CASES[case], repetition, folder)

    def test_full_matrix_and_provider_misses(self):
        expected = json.loads((BASE / "expected-v2.json").read_text())["case_expectations"]
        for case in CASES:
            for repetition in (1, 2, 3):
                with self.subTest(case=case, repetition=repetition):
                    result = evaluate(self.trace(case, repetition))
                    self.assertEqual(result["decision"], "hold")
                    self.assertEqual({x["financial"] for x in result["instructions"]},
                                     {expected[case]["financial"]})
                    self.assertEqual(result["recovery_policy"], expected[case]["recovery_policy"])
                    self.assertEqual(all(x["financial_evidence_complete"] for x in result["instructions"]),
                                     expected[case]["evidence_complete"])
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
        self.assertEqual(trace["restart_checks"], [
            {"phase": "before_confirmation", "tick": 21, "action": "hold", "B_attempt_count": 0},
            {"phase": "after_B_dispatch_before_ack", "tick": 36,
             "action": "replayed_without_dispatch", "B_attempt_count": 1, "B_accepted_count": 1}])
        self.assertEqual(len([x for x in trace["bank_events"] if x["kind"] == "AUTHORIZATION"]), 1)
        self.assertEqual(len([x for x in trace["bank_events"] if x["kind"] == "STATUS_OBSERVATION"
                              and x["authoritative_status"] == "REJECTED"]), 1)
        self.assertEqual(len([x for x in trace["attempt_mapping"] if x["channel"] == "B"]), 1)
        self.assertEqual(evaluate(trace)["instructions"][0]["settlement_count"], 1)
        replay = self.trace("CC07")
        result = evaluate(replay)["instructions"][0]
        self.assertEqual(result["settlement_count"], 2)
        self.assertEqual(result["financial"], "duplicate_settlement")

    def test_review_variants_have_distinct_financial_policy_and_evidence_results(self):
        original = self.trace("CC03")
        cases = {}
        pending = copy.deepcopy(original)
        pending["terminal_tick"] = 35
        pending["bank_events"] = [r for r in pending["bank_events"] if r["tick"] <= 35]
        pending["channel_events"]["B"] = []
        cases["pending"] = (pending, "unresolved", "compliant", False,
                            {"attempt_outcome_pending"}, 0, 0, 10000)
        missing_feed = copy.deepcopy(original)
        del missing_feed["feed_status"]["B"]
        cases["missing_feed"] = (missing_feed, "unresolved", "compliant", False,
                                 {"incomplete_channel_coverage"}, 1, 1, 0)
        wrong_amount = copy.deepcopy(original)
        wrong_amount["instructions"][0]["amount_minor"] = 20000
        cases["wrong_amount"] = (wrong_amount, "amount_or_currency_mismatch", "compliant", True,
                                 {"instruction_amount_mismatch"}, 1, 1, 0)
        missing_authorization = copy.deepcopy(original)
        missing_authorization["bank_events"] = [r for r in missing_authorization["bank_events"]
                                                if r["kind"] != "AUTHORIZATION"]
        cases["missing_authorization"] = (missing_authorization, "paid_once", "violation", True,
                                          set(), 1, 1, 0)
        pending_b = copy.deepcopy(original)
        pending_b["channel_events"]["B"] = [r for r in pending_b["channel_events"]["B"]
                                           if r["kind"] == "ACCEPTED"]
        cases["pending_B_at_cutoff"] = (pending_b, "unresolved", "compliant", False,
                                        {"attempt_outcome_pending", "unexplained_debit"}, 0, 1, 0)
        missing_post = copy.deepcopy(original)
        missing_post["channel_events"]["B"] = [r for r in missing_post["channel_events"]["B"]
                                               if r["kind"] != "PROVIDER_POST"]
        cases["missing_provider_post"] = (missing_post, "accounting_mismatch", "compliant", False,
                                          {"provider_posting_missing"}, 1, 1, 0)
        for name, (trace, financial, policy, complete, findings, settlements, debits, hold) in cases.items():
            with self.subTest(name=name):
                result = evaluate(trace)
                item = result["instructions"][0]
                self.assertEqual(result["decision"], "hold")
                self.assertEqual(item["financial"], financial)
                self.assertEqual(item["recovery_policy"], policy)
                self.assertEqual(item["financial_evidence_complete"], complete)
                self.assertTrue(findings.issubset(item["findings"]))
                self.assertEqual(item["settlement_count"], settlements)
                self.assertEqual(item["debit_count"], debits)
                self.assertEqual(item["outstanding_hold_minor"], hold)
        self.assertIn("B_dispatch_without_prior_authorization",
                      evaluate(missing_authorization)["instructions"][0]["policy_findings"])

    def test_missing_coverage_and_policy_ordering(self):
        original = self.trace("CC03")
        for field in ("feed_status", "channel_events"):
            for mutation in ("empty", "missing_B"):
                trace = copy.deepcopy(original)
                if mutation == "empty":
                    trace[field] = {}
                else:
                    del trace[field]["B"]
                with self.subTest(field=field, mutation=mutation):
                    result = evaluate(trace)
                    self.assertEqual(result["provider_local"], "inconclusive")
                    self.assertEqual(result["instructions"][0]["financial"], "unresolved")
                    self.assertFalse(result["instructions"][0]["financial_evidence_complete"])
        for mutation in ("late_approval", "missing_rejection", "dispatch_before_rejection",
                         "wrong_instruction_approval", "late_dispatch"):
            trace = copy.deepcopy(original)
            if mutation == "late_approval":
                next(r for r in trace["bank_events"] if r["kind"] == "AUTHORIZATION")["tick"] = 36
            elif mutation == "missing_rejection":
                trace["bank_events"] = [r for r in trace["bank_events"] if r["kind"] != "STATUS_OBSERVATION"]
            elif mutation == "dispatch_before_rejection":
                next(r for r in trace["attempt_mapping"] if r["channel"] == "B")["created_tick"] = 29
            elif mutation == "wrong_instruction_approval":
                next(r for r in trace["bank_events"] if r["kind"] == "AUTHORIZATION")["instruction_id"] = "OTHER"
            else:
                next(r for r in trace["attempt_mapping"] if r["channel"] == "B")["created_tick"] = 50
            with self.subTest(mutation=mutation):
                result = evaluate(trace)["instructions"][0]
                self.assertEqual(result["financial"], "paid_once")
                self.assertEqual(result["recovery_policy"], "violation")
                self.assertTrue(result["policy_findings"])

    def test_amount_currency_posting_and_debit_discrepancies(self):
        original = self.trace("CC01")
        for mutation, expected in (("provider_currency", "amount_or_currency_mismatch"),
                                   ("posting_amount", "accounting_mismatch"),
                                   ("extra_debit", "ledger_mismatch")):
            trace = copy.deepcopy(original)
            if mutation == "provider_currency":
                next(r for r in trace["channel_events"]["A"] if r["kind"] == "SETTLEMENT")["currency"] = "EUR"
            elif mutation == "posting_amount":
                next(r for r in trace["channel_events"]["A"] if r["kind"] == "PROVIDER_POST")["amount_minor"] = 5000
            else:
                trace["bank_events"].append({"event_id": "extra-debit", "kind": "DEBIT", "tick": 49,
                                             "instruction_id": trace["instructions"][0]["instruction_id"],
                                             "amount_minor": 10000, "currency": "USD"})
            with self.subTest(mutation=mutation):
                item = evaluate(trace)["instructions"][0]
                self.assertEqual(item["settlement_count"], 1)
                self.assertEqual(item["financial"], expected)
                if mutation == "extra_debit":
                    self.assertIn("unexplained_debit", item["findings"])
                    self.assertEqual(item["debit_count"], 2)

    def test_offline_rescore_rejects_invalid_passing_trace(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            traces = root / "traces"
            traces.mkdir()
            cases = json.loads((BASE / "scenarios-v1.json").read_text())["cases"]
            for case in cases:
                for rep in (1, 2, 3):
                    (traces / f"{case['id']}-r{rep}.json").write_text(
                        json.dumps(self.trace(case["id"], rep)))
            bad = traces / "CC03-r1.json"
            value = json.loads(bad.read_text())
            value["bank_events"] = [r for r in value["bank_events"] if r["kind"] != "AUTHORIZATION"]
            bad.write_text(json.dumps(value))
            proc = subprocess.run([sys.executable, str(BASE / "run.py"), "--traces", str(traces),
                                   "--output", str(root / "rescored")], capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            result = json.loads((root / "rescored" / "results.json").read_text())
            self.assertEqual(result["matched_expectations"], 29)
            self.assertIn("CC03-r1.json", result["failures"][0])

    def test_negative_controls(self):
        paid = self.trace("CC01")
        missing_debit = copy.deepcopy(paid)
        missing_debit["bank_events"] = [x for x in missing_debit["bank_events"] if x["kind"] != "DEBIT"]
        self.assertEqual(evaluate(missing_debit)["instructions"][0]["financial"], "ledger_mismatch")
        missing_feed = copy.deepcopy(paid)
        missing_feed["feed_status"]["A"] = "missing"
        self.assertIn("incomplete_channel_coverage", evaluate(missing_feed)["instructions"][0]["findings"])
        bad_map = copy.deepcopy(paid)
        bad_map["attempt_mapping"][0]["instruction_id"] = "OTHER"
        self.assertEqual(evaluate(bad_map)["instructions"][0]["financial"], "linkage_gap")
        duplicate = self.trace("CC02")
        duplicate["feed_status"]["A"] = "missing"
        finding = evaluate(duplicate)["instructions"][0]
        self.assertEqual(finding["financial"], "duplicate_settlement")
        self.assertIn("incomplete_channel_coverage", finding["findings"])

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

    def test_dispatch_uses_registered_amount_and_currency(self):
        with tempfile.TemporaryDirectory() as folder:
            bank = BankStore(Path(folder) / "bank.sqlite")
            channel = AppendOnlyStore(Path(folder) / "A.sqlite")
            instruction = {"instruction_id": "I-200", "beneficiary_token": "SYN",
                           "amount_minor": 20000, "currency": "EUR", "deadline_tick": 50}
            bank.register(instruction)
            dispatch(bank, channel, instruction, "A", 10, "settled")
            self.assertEqual({r["amount_minor"] for r in channel.events() if "amount_minor" in r}, {20000})
            self.assertEqual({r["currency"] for r in channel.events() if "currency" in r}, {"EUR"})
            bank.close()
            channel.close()


if __name__ == "__main__":
    unittest.main()
