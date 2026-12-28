import copy
import unittest

from evaluate import evaluate
from simulate import CASES, simulate


class QueuedCancellationTest(unittest.TestCase):
    def test_all_frozen_cases(self):
        import json
        from pathlib import Path
        expected = json.loads((Path(__file__).parent / "expected-v1.json").read_text())["cases"]
        for case in CASES:
            with self.subTest(case=case):
                actual = evaluate(simulate(case))
                for key, value in expected[case].items():
                    self.assertEqual(value, actual[key])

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
