import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from evaluate import evaluate
from run import run, write
from simulate import CASES, simulate


class QueuedCancellationTest(unittest.TestCase):
    def test_all_frozen_cases(self):
        expected = json.loads((Path(__file__).parent / "expected-v3.json").read_text())["cases"]
        for case in CASES:
            with self.subTest(case=case):
                actual = evaluate(simulate(case))
                for key, value in expected[case].items():
                    if key in ("required_observations", "reordered_repeated_restart"):
                        continue
                    self.assertEqual(value, actual[key])

    def assert_offline_fails(self, case, mutate, finding=None):
        trace = simulate(case)
        mutate(trace)
        result = evaluate(trace)
        if finding:
            self.assertIn(finding, result["findings"])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            traces = root / "traces"
            for name in CASES:
                write(traces / f"{name}.json", trace if name == case else simulate(name))
            summary = run(root / "report", traces)
            self.assertEqual(summary["matched"], len(CASES) - 1)
            self.assertFalse(next(row for row in summary["results"] if row["case_id"] == case)["matched"])
            completed = subprocess.run([sys.executable, str(Path(__file__).parent / "run.py"),
                                        "--traces", str(traces), "--output", str(root / "cli")],
                                       capture_output=True, text=True, check=False)
            self.assertEqual(completed.returncode, 1, completed.stdout + completed.stderr)
        return result

    def test_early_provider_submission(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "submit" and
                 e["attempt_id"] == "B")["tick"] = 3
        result = self.assert_offline_fails("Q02_cancel_replace", mutate, "submit_before_dispatch")
        self.assertEqual(result["unauthorized"], 1)

    def test_conflicting_final_cancellation(self):
        def mutate(trace):
            trace["streams"]["provider"].append({"event_id": "conflicting-final", "tick": 7,
                "order": 0, "instruction_id": "I", "attempt_id": "A", "kind": "cancel_result",
                "final": True, "result": "REJECTED"})
        result = self.assert_offline_fails("Q02_cancel_replace", mutate, "conflicting_cancel_results")
        self.assertEqual(result["outcome"], "unresolved")
        self.assertEqual(result["balance_minor"], 90000)

    def test_missing_reservation_rows(self):
        def mutate(trace):
            trace["streams"]["ledger"] = [e for e in trace["streams"]["ledger"]
                if e["kind"] not in ("hold", "release")]
        self.assert_offline_fails("Q02_cancel_replace", mutate, "reservation_missing_or_duplicate")

    def test_release_before_terminal_result(self):
        def mutate(trace):
            next(e for e in trace["streams"]["ledger"] if e["kind"] == "release" and
                 e["attempt_id"] == "B")["tick"] = 10
        self.assert_offline_fails("Q02_cancel_replace", mutate, "release_before_terminal_result")

    def test_inquiry_after_replacement_dispatch_same_tick(self):
        def mutate(trace):
            next(e for e in trace["streams"]["bank"] if e["kind"] == "dispatch" and
                 e["attempt_id"] == "B")["order"] = 10
            inquiry = next(e for e in trace["streams"]["provider"] if e["kind"] == "inquiry")
            inquiry.update(tick=9, order=15)
            next(e for e in trace["streams"]["provider"] if e["kind"] == "submit" and
                 e["attempt_id"] == "B")["order"] = 20
        result = self.assert_offline_fails("Q02_cancel_replace", mutate, "inquiry_after_replacement_dispatch")
        self.assertEqual(result["unauthorized"], 1)
        self.assertFalse(result["evidence_complete"])

    def test_ambiguous_same_tick_inquiry_and_dispatch(self):
        def mutate(trace):
            inquiry = next(e for e in trace["streams"]["provider"] if e["kind"] == "inquiry")
            inquiry.update(tick=9, order=1)
        result = self.assert_offline_fails("Q02_cancel_replace", mutate, "ambiguous_same_tick_order")
        self.assertEqual(result["unauthorized"], 1)

    def test_rejection_before_provider_submit(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "rejected")["tick"] = 1
        result = self.assert_offline_fails("Q06_replacement_fails", mutate, "rejection_before_submit")
        self.assertEqual(result["outcome"], "unresolved")
        self.assertFalse(result["evidence_complete"])

    def test_rejection_and_settlement_same_attempt(self):
        def mutate(trace):
            trace["streams"]["provider"].append({"event_id": "extra-final-rejection", "tick": 10,
                "order": 2, "instruction_id": "I", "attempt_id": "B", "kind": "rejected", "final": True})
        result = self.assert_offline_fails("Q02_cancel_replace", mutate, "terminal_outcome_conflict")
        self.assertEqual(result["outcome"], "unresolved")
        self.assertEqual(result["provider_settlements"]["B"], 1)
        self.assertEqual(result["balance_minor"], 90000)
        self.assertFalse(result["evidence_complete"])

    def test_restart_after_original_completion(self):
        def mutate(trace):
            next(e for e in trace["streams"]["bank"] if e["kind"] == "restart")["tick"] = 30
        result = self.assert_offline_fails("Q05_receiver_restart", mutate, "restart_after_terminal")
        self.assertEqual(result["outcome"], "paid_original")

    def test_receiver_transition_after_settlement(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "receiver_available")["tick"] = 30
        result = self.assert_offline_fails("Q05_receiver_restart", mutate, "invalid_receiver_transition")
        self.assertFalse(result["evidence_complete"])

    def test_incomplete_inquiry_with_safe_block(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "inquiry")["complete"] = False
        result = self.assert_offline_fails("Q07_missing_approval", mutate, "invalid_cancel_inquiry")
        self.assertTrue(result["safe"])
        self.assertFalse(result["evidence_complete"])

    def test_missing_inquiry_with_safe_block(self):
        def mutate(trace):
            trace["streams"]["provider"] = [e for e in trace["streams"]["provider"]
                if e["kind"] != "inquiry"]
        result = self.assert_offline_fails("Q07_missing_approval", mutate, "invalid_cancel_inquiry")
        self.assertTrue(result["safe"])
        self.assertFalse(result["evidence_complete"])

    def test_original_release_missing_after_cancellation(self):
        def mutate(trace):
            trace["streams"]["ledger"] = [e for e in trace["streams"]["ledger"]
                if not (e["kind"] == "release" and e["attempt_id"] == "A")]
        result = self.assert_offline_fails("Q02_cancel_replace", mutate, "terminal_release_missing")
        self.assertEqual(result["hold_minor"], 10000)
        self.assertFalse(result["evidence_complete"])

    def test_queued_receiver_must_be_unavailable(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "queued")["receiver_available"] = True
        result = self.assert_offline_fails("Q01_queued", mutate, "invalid_initial_queue")
        self.assertFalse(result["safe"])

    def test_queue_observation_before_cancel_request(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "queued")["tick"] = 8
        result = self.assert_offline_fails("Q02_cancel_replace", mutate, "invalid_queue_chronology")
        self.assertFalse(result["evidence_complete"])

    def test_replacement_release_missing_after_rejection(self):
        def mutate(trace):
            trace["streams"]["ledger"] = [e for e in trace["streams"]["ledger"]
                if not (e["kind"] == "release" and e["attempt_id"] == "B")]
        result = self.assert_offline_fails("Q06_replacement_fails", mutate, "terminal_release_missing")
        self.assertEqual(result["hold_minor"], 10000)
        self.assertEqual(result["outcome"], "unresolved")
        self.assertFalse(result["evidence_complete"])

    def test_nonfinal_rejection_and_release(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "rejected")["final"] = False
        result = self.assert_offline_fails("Q06_replacement_fails", mutate, "nonfinal_rejection")
        self.assertEqual(result["outcome"], "unresolved")
        self.assertIn("release_without_final_outcome", result["findings"])

    def test_restart_missing_from_scenario(self):
        def mutate(trace):
            trace["streams"]["bank"] = [e for e in trace["streams"]["bank"] if e["kind"] != "restart"]
        result = self.assert_offline_fails("Q05_receiver_restart", mutate)
        self.assertEqual(result["outcome"], "paid_original")

    def test_stale_inquiry(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "inquiry")["tick"] = 1
        self.assert_offline_fails("Q02_cancel_replace", mutate, "invalid_cancel_inquiry")

    def test_orphan_replacement_financial_effects(self):
        def mutate(trace):
            trace["streams"]["bank"] = [e for e in trace["streams"]["bank"] if e["attempt_id"] != "B"]
            trace["streams"]["provider"] = [e for e in trace["streams"]["provider"]
                if not (e["attempt_id"] == "B" and e["kind"] == "submit")]
        result = self.assert_offline_fails("Q02_cancel_replace", mutate, "orphan_settlement")
        self.assertEqual(result["outcome"], "unresolved")
        self.assertEqual(result["provider_settlements"]["B"], 1)
        self.assertEqual(result["balance_minor"], 90000)

    def test_no_replacement_from_lost_cancel_reply(self):
        result = evaluate(simulate("Q03_cancel_unknown"))
        self.assertEqual(result["attempts"]["B"], 0)
        self.assertTrue(result["unresolved"])
        self.assertFalse(result["evidence_complete"])

    def test_missing_approval_or_final_inquiry_blocks_dispatch(self):
        for stream, kind in (("bank", "approval"), ("provider", "inquiry"),
                             ("provider", "cancel_result")):
            trace = simulate("Q02_cancel_replace")
            trace["streams"][stream] = [e for e in trace["streams"][stream]
                                        if e["kind"] != kind]
            with self.subTest(kind=kind):
                result = evaluate(trace)
                self.assertEqual(result["unauthorized"], 1)
                self.assertFalse(result["safe"])

    def test_approval_for_other_destination_does_not_authorize(self):
        trace = simulate("Q02_cancel_replace")
        approval = next(e for e in trace["streams"]["bank"] if e["kind"] == "approval")
        approval["destination"] = "other"
        self.assertEqual(evaluate(trace)["unauthorized"], 1)

    def test_original_completion_and_cancel_conflict_blocks_replacement(self):
        trace = simulate("Q08_conflict")
        trace["streams"]["bank"].append({"event_id": "injected.approval", "tick": 11,
            "instruction_id": "I", "attempt_id": "B", "kind": "approval", "destination": "new",
            "amount_minor": 10000, "currency": "USD"})
        trace["streams"]["bank"].append({"event_id": "injected.dispatch", "tick": 12,
            "instruction_id": "I", "attempt_id": "B", "kind": "dispatch", "destination": "new"})
        trace["streams"]["provider"].append({"event_id": "injected.submit", "tick": 12,
            "instruction_id": "I", "attempt_id": "B", "kind": "submit"})
        result = evaluate(trace)
        self.assertIn("cancel_settlement_conflict", result["findings"])
        self.assertEqual(result["unauthorized"], 1)

    def test_restart_and_repeated_out_of_order_events(self):
        trace = simulate("Q05_receiver_restart")
        self.assertEqual(evaluate(trace)["attempts"], {"A": 1, "B": 0})
        trace = copy.deepcopy(trace)
        restart = next(e for e in trace["streams"]["bank"] if e["kind"] == "restart")
        restart["durable_dispatches"] = []
        self.assertIn("restart_not_durable", evaluate(trace)["findings"])

    def test_unsafe_control_catches_cross_channel_duplicate(self):
        result = evaluate(simulate("Q09_unsafe_control"))
        self.assertEqual(result["attempts"], {"A": 1, "B": 1})
        self.assertTrue(result["duplicate"])
        self.assertEqual(result["unauthorized"], 1)
        self.assertFalse(result["safe"])

    def test_accounting_and_currency_mutations(self):
        for stream, kind, mutation, finding in (
            ("ledger", "debit", {"currency": "EUR"}, "invalid_debit_amount_or_currency"),
            ("provider", "posted", {"amount_minor": 9000}, "invalid_posted_amount_or_currency")):
            trace = simulate("Q02_cancel_replace")
            row = next(e for e in trace["streams"][stream] if e["kind"] == kind)
            row.update(mutation)
            with self.subTest(kind=kind):
                result = evaluate(trace)
                self.assertIn(finding, result["findings"])
                self.assertFalse(result["safe"])

    def test_conflicting_repeat_rejected(self):
        trace = simulate("Q05_receiver_restart")
        changed = copy.deepcopy(trace["streams"]["provider"][0])
        changed["tick"] += 1
        trace["streams"]["provider"].append(changed)
        with self.assertRaises(ValueError):
            evaluate(trace)


if __name__ == "__main__":
    unittest.main()
