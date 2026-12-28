import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from evaluate import evaluate
from ordering import exact_typed
from run import check_scenario_contract, run, write
from simulate import CASES, simulate


class QueuedCancellationTest(unittest.TestCase):
    def run_trace_matrix(self, changed_trace):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            traces = root / "traces"
            for case in CASES:
                write(traces / f"{case}.json", changed_trace if case == changed_trace["case_id"]
                      else simulate(case))
            return subprocess.run([sys.executable, str(Path(__file__).parent / "run.py"),
                                   "--traces", str(traces), "--output", str(root / "out")],
                                  capture_output=True, text=True, check=False)

    def test_typed_duplicate_conflicts_in_both_orders(self):
        variants = (
            ("Q04_original_first", "cancel_result", "final", 1),
            ("Q02_cancel_replace", "inquiry", "settlement", 0),
            ("Q02_cancel_replace", "settled", "amount_minor", 10000.0),
        )
        for case, kind, field, value in variants:
            for first in (True, False):
                trace = simulate(case)
                source = "provider"
                rows = trace["streams"][source]
                position = next(i for i, event in enumerate(rows) if event["kind"] == kind and
                                (kind != "settled" or event["attempt_id"] == "B"))
                changed = copy.deepcopy(rows[position])
                changed[field] = value
                rows.insert(position if first else position + 1, changed)
                with self.subTest(case=case, kind=kind, field=field, first=first):
                    with self.assertRaisesRegex(ValueError, "conflicting duplicate event"):
                        evaluate(trace)
                    completed = self.run_trace_matrix(trace)
                    self.assertEqual(completed.returncode, 1)
                    self.assertIn("conflicting duplicate event", completed.stderr)

    def test_nested_typed_duplicate_conflict(self):
        self.assertFalse(exact_typed({"flags": [True, {"count": 1}]},
                                     {"flags": [1, {"count": 1.0}]}))
        for first in (True, False):
            trace = simulate("Q04_original_first")
            rows = trace["streams"]["provider"]
            position = next(i for i, event in enumerate(rows) if event["kind"] == "cancel_result")
            rows[position]["diagnostic"] = {"flags": [True, {"count": 1}]}
            changed = copy.deepcopy(rows[position])
            changed["diagnostic"] = {"flags": [1, {"count": 1.0}]}
            rows.insert(position if first else position + 1, changed)
            with self.subTest(first=first):
                with self.assertRaisesRegex(ValueError, "conflicting duplicate event"):
                    evaluate(trace)
                completed = self.run_trace_matrix(trace)
                self.assertEqual(completed.returncode, 1)
                self.assertIn("conflicting duplicate event", completed.stderr)

    def test_identical_duplicate_ignores_json_object_key_order(self):
        for first in (True, False):
            trace = simulate("Q04_original_first")
            rows = trace["streams"]["provider"]
            position = next(i for i, event in enumerate(rows) if event["kind"] == "cancel_result")
            reordered = dict(reversed(list(rows[position].items())))
            rows.insert(position if first else position + 1, reordered)
            with self.subTest(first=first):
                self.assertEqual(evaluate(trace), evaluate(simulate("Q04_original_first")))
                completed = self.run_trace_matrix(trace)
                self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
                self.assertIn("9/9 matched", completed.stdout)

    def test_all_frozen_cases(self):
        expected = json.loads((Path(__file__).parent / "expected-v4.json").read_text())["cases"]
        for case in CASES:
            with self.subTest(case=case):
                actual = evaluate(simulate(case))
                for key, value in expected[case].items():
                    if key in ("required_observations", "reordered_repeated_restart", "scenario"):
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

    def scenario_failures(self, trace):
        expected = json.loads((Path(__file__).parent / "expected-v4.json").read_text())["cases"]
        case = expected[trace["case_id"]]
        return check_scenario_contract(trace, case["scenario"], case["reordered_repeated_restart"])

    def test_complete_inquiry_conflicts_with_observed_settlement(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "inquiry").update(
                queue="cancelled", settlement=False, posting=False)
        trace = simulate("Q04_original_first")
        mutate(trace)
        result = self.assert_offline_fails("Q04_original_first", mutate, "inquiry_observation_conflict")
        self.assertEqual(result["outcome"], "unresolved")
        self.assertEqual(result["balance_minor"], 90000)
        self.assertFalse(result["evidence_complete"])
        self.assertIn("provider:inquiry:A:typed_fields_mismatch", self.scenario_failures(trace))

    def test_restart_scenario_requires_cancellation_lifecycle(self):
        def mutate(trace):
            trace["streams"]["bank"] = [e for e in trace["streams"]["bank"]
                if e["kind"] != "cancel_request"]
            trace["streams"]["provider"] = [e for e in trace["streams"]["provider"]
                if e["kind"] != "cancel_result"]
        trace = simulate("Q05_receiver_restart")
        mutate(trace)
        result = self.assert_offline_fails("Q05_receiver_restart", mutate)
        self.assertEqual(result["outcome"], "paid_original")
        self.assertIn("bank:cancel_request:A:required_count_mismatch", self.scenario_failures(trace))

    def test_blocked_no_approval_scenario_forbids_approval(self):
        def mutate(trace):
            trace["streams"]["bank"].append({"event_id": "unexpected-approval", "tick": 7,
                "order": 50, "instruction_id": "I", "attempt_id": "B", "kind": "approval",
                "destination": "new", "amount_minor": 10000, "currency": "USD"})
        trace = simulate("Q07_missing_approval")
        mutate(trace)
        result = self.assert_offline_fails("Q07_missing_approval", mutate)
        self.assertEqual(result["outcome"], "unpaid")
        self.assertIn("bank:approval:B:forbidden_observation", self.scenario_failures(trace))

    def test_noninteger_order_is_invalid_before_scoring(self):
        def mutate(trace):
            for source, kind, value in (("ledger", "hold", "0"), ("bank", "dispatch", "10"),
                                        ("provider", "submit", "2")):
                next(e for e in trace["streams"][source] if e["kind"] == kind and
                     e["attempt_id"] == "B")["order"] = value
        trace = simulate("Q02_cancel_replace")
        mutate(trace)
        self.assertEqual(trace["schema"], "queued-cancel-trace-v1")
        with self.assertRaisesRegex(ValueError, "invalid event tick or order"):
            evaluate(trace)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            traces = root / "traces"
            for case in CASES:
                write(traces / f"{case}.json", trace if case == trace["case_id"] else simulate(case))
            completed = subprocess.run([sys.executable, str(Path(__file__).parent / "run.py"),
                                        "--traces", str(traces), "--output", str(root / "out")],
                                       capture_output=True, text=True, check=False)
            self.assertEqual(completed.returncode, 1)
            self.assertIn("invalid event tick or order", completed.stderr)

    def test_invalid_tick_and_order_domains(self):
        for field, value in (("tick", True), ("tick", 1.5), ("tick", -1),
                             ("order", False), ("order", 2.0), ("order", -1),
                             ("order", None)):
            trace = simulate("Q02_cancel_replace")
            next(e for e in trace["streams"]["bank"] if e["kind"] == "dispatch" and
                 e["attempt_id"] == "B")[field] = value
            with self.subTest(field=field, value=value), self.assertRaisesRegex(
                    ValueError, "invalid event tick or order"):
                evaluate(trace)

    def test_original_first_requires_definitive_rejection_scenario(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "cancel_result")["final"] = False
        trace = simulate("Q04_original_first")
        mutate(trace)
        result = self.assert_offline_fails("Q04_original_first", mutate)
        self.assertEqual(result["outcome"], "paid_original")
        self.assertIn("provider:cancel_result:A:typed_fields_mismatch", self.scenario_failures(trace))

    def test_lost_reply_requires_unknown_incomplete_inquiry(self):
        def mutate(trace):
            next(e for e in trace["streams"]["provider"] if e["kind"] == "inquiry").update(
                complete=True, queue="settled", settlement=True, posting=True)
        trace = simulate("Q03_cancel_unknown")
        mutate(trace)
        result = self.assert_offline_fails("Q03_cancel_unknown", mutate, "inquiry_observation_conflict")
        self.assertEqual(result["outcome"], "unresolved")
        self.assertIn("provider:inquiry:A:typed_fields_mismatch", self.scenario_failures(trace))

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
        trace["streams"]["bank"].append({"event_id": "injected.approval", "tick": 11, "order": 0,
            "instruction_id": "I", "attempt_id": "B", "kind": "approval", "destination": "new",
            "amount_minor": 10000, "currency": "USD"})
        trace["streams"]["bank"].append({"event_id": "injected.dispatch", "tick": 12, "order": 1,
            "instruction_id": "I", "attempt_id": "B", "kind": "dispatch", "destination": "new"})
        trace["streams"]["provider"].append({"event_id": "injected.submit", "tick": 12, "order": 2,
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
