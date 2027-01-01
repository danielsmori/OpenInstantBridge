"""V3 event chronology, required identities, and stated policy controls."""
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

CONFIG = json.loads((HERE / "protocol-v1.json").read_text())
CASES = {case["id"]: case for case in CONFIG["cases"]}
TRACES = {path.stem: json.loads(path.read_text())
          for path in (HERE / "evidence/v2/traces").glob("*.json")}
R01 = "R01_settled_before_posting"
R05 = "R05_queued_retry_succeeds"
R06 = "R06_queue_expires_authorized_replacement"


def check_offline(test, stem, trace, expected_reason, accepted=False):
    as_of = CASES[stem]["snapshots"][-1]["as_of"]
    score = evaluate(trace, CONFIG, as_of)
    if accepted:
        test.assertEqual(score["verdict"], "reconciled", score)
    else:
        test.assertNotEqual(score["verdict"], "reconciled", score)
        test.assertIn(expected_reason, [score["reason"], *score["additional_findings"]])
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for name, original in TRACES.items():
            write_json(folder / "traces" / (name + ".json"), trace if name == stem else original)
        process = subprocess.run([sys.executable, str(HERE / "run.py"),
                                  "--traces", str(folder / "traces"),
                                  "--output", str(folder / "out")],
                                 capture_output=True, text=True)
        result = json.loads((folder / "out/results.json").read_text())
        test.assertEqual(process.returncode, 0 if accepted else 1,
                         process.stdout + process.stderr)
        if accepted:
            test.assertEqual(result["matched"], 15)
        else:
            test.assertLess(result["matched"], 15)
            affected = [row for row in result["results"] if row["case"] == stem]
            test.assertTrue(any(not row["matched"] and expected_reason in
                                [row["observed_reason"], *row["additional_findings"]]
                                for row in affected))


class V3Review(unittest.TestCase):
    def test_retry_settlement_completion_order(self):
        for value in ("2026-12-22T10:30:00-05:00", "2026-12-22T11:15:00-05:00"):
            with self.subTest(settlement=value):
                trace = copy.deepcopy(TRACES[R05])
                trace["settlements"][0]["settled_at"] = value
                if value.endswith("11:15:00-05:00"):
                    trace["settlements"][0]["observed_at"] = value
                check_offline(self, R05, trace, "retry_settlement_completion_order_invalid")

    def test_required_identifiers(self):
        locations = ((R01, "ledger_events", 1, "event_id", "ledger_event_id_missing"),
                     (R01, "settlements", 0, "settlement_id", "settlement_id_missing"),
                     (R01, "statement_postings", 0, "posting_id", "statement_posting_id_missing"),
                     (R01, "closing_balances", 0, "closing_id", "closing_id_missing"),
                     (R05, "queue_events", 0, "event_id", "queue_event_id_missing"))
        for stem, stream, index, key, reason in locations:
            for value in ("absent", None, "", "  ", 7, False, ["id"]):
                with self.subTest(stream=stream, value=value):
                    trace = copy.deepcopy(TRACES[stem])
                    if value == "absent":
                        del trace[stream][index][key]
                    else:
                        trace[stream][index][key] = value
                    check_offline(self, stem, trace, reason)

    def test_valid_timing_and_policy(self):
        # Settlement may share the retry instant and be observed later.
        trace = copy.deepcopy(TRACES[R05])
        trace["settlements"][0]["settled_at"] = "2026-12-22T11:00:00-05:00"
        check_offline(self, R05, trace, None, accepted=True)

        # Approval occurred before submit; its downstream export arrived later.
        trace = copy.deepcopy(TRACES[R06])
        trace["queue_events"][4]["observed_at"] = "2026-12-22T13:00:00-05:00"
        check_offline(self, R06, trace, None, accepted=True)

        # Release and replacement reservation may share the same instant.
        trace = copy.deepcopy(TRACES[R06])
        trace["ledger_events"][1]["occurred_at"] = "2026-12-22T12:35:00-05:00"
        trace["ledger_events"][1]["observed_at"] = "2026-12-22T12:35:00-05:00"
        check_offline(self, R06, trace, None, accepted=True)

        # Hold and debit may share the same instant.
        trace = copy.deepcopy(TRACES[R01])
        trace["ledger_events"][0]["occurred_at"] = trace["ledger_events"][1]["occurred_at"]
        trace["ledger_events"][0]["observed_at"] = trace["ledger_events"][1]["observed_at"]
        check_offline(self, R01, trace, None, accepted=True)

    def test_invalid_timing_and_early_authority(self):
        trace = copy.deepcopy(TRACES[R06])
        trace["ledger_events"][1]["occurred_at"] = "2026-12-22T13:00:00-05:00"
        trace["ledger_events"][1]["observed_at"] = "2026-12-22T13:00:00-05:00"
        check_offline(self, R06, trace, "original_hold_released_after_replacement")
        trace = copy.deepcopy(TRACES[R01])
        trace["ledger_events"][0]["occurred_at"] = "2026-12-22T12:00:00-05:00"
        trace["ledger_events"][0]["observed_at"] = "2026-12-22T12:00:00-05:00"
        check_offline(self, R01, trace, "hold_after_debit")
        trace = copy.deepcopy(TRACES[R06])
        trace["queue_events"][4]["at"] = "2026-12-22T12:00:00-05:00"
        check_offline(self, R06, trace, "unauthorized_replacement")


if __name__ == "__main__":
    unittest.main()
