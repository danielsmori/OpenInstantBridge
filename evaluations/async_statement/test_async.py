import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evaluate import deadline, evaluate
from run import run, write_json
from simulate import make_case

CONFIG = json.loads((HERE / "protocol-v1.json").read_text())


class CalendarAndAsOfTests(unittest.TestCase):
    def test_holiday_and_cutoff_are_configured(self):
        from datetime import date
        self.assertEqual(deadline(date(2026, 12, 24), 1, CONFIG).isoformat(),
                         "2026-12-28T16:00:00-05:00")
        changed = copy.deepcopy(CONFIG)
        changed["holidays"] = []
        self.assertEqual(deadline(date(2026, 12, 24), 1, changed).isoformat(),
                         "2026-12-25T16:00:00-05:00")

    def test_all_frozen_as_of_expectations(self):
        counts = {}
        for case in CONFIG["cases"]:
            trace = make_case(case["id"])
            for snapshot in case["snapshots"]:
                with self.subTest(case=case["id"], as_of=snapshot["as_of"]):
                    result = evaluate(trace, CONFIG, snapshot["as_of"])
                    self.assertEqual((result["verdict"], result["reason"]),
                                     (snapshot["verdict"], snapshot["reason"]))
                    counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1
        self.assertEqual(counts, {"reconciled": 5, "timing_difference": 2,
                                  "blocked": 2, "unavailable": 3, "discrepancy": 3})

    def test_no_future_posting_closing_or_queue_event_leaks(self):
        first = next(c for c in CONFIG["cases"] if c["id"] == "R01_settled_before_posting")
        early = evaluate(make_case(first["id"]), CONFIG, first["snapshots"][0]["as_of"])
        self.assertEqual(early["visible"]["statement"]["records"], [])
        self.assertEqual(early["visible"]["closing"]["records"], [])
        self.assertEqual(early["reason"], "posting_window_open")
        late_case = next(c for c in CONFIG["cases"] if c["id"] == "R03_closing_late")
        before = evaluate(make_case(late_case["id"]), CONFIG,
                          late_case["snapshots"][0]["as_of"])
        after = evaluate(make_case(late_case["id"]), CONFIG,
                         late_case["snapshots"][1]["as_of"])
        self.assertEqual(before["visible"]["closing"]["records"], [])
        self.assertEqual(len(after["visible"]["closing"]["records"]), 1)
        queue_case = next(c for c in CONFIG["cases"] if c["id"] == "R05_queued_retry_succeeds")
        queued = evaluate(make_case(queue_case["id"]), CONFIG,
                          queue_case["snapshots"][0]["as_of"])
        self.assertEqual([r["kind"] for r in queued["visible"]["queue"]["records"]],
                         ["queued", "replacement_requested", "replacement_blocked"])

    def test_complete_header_only_feed_differs_from_incomplete(self):
        case = next(c for c in CONFIG["cases"] if c["id"] == "R04_missing_post_complete_feed")
        trace = make_case(case["id"])
        as_of = case["snapshots"][0]["as_of"]
        self.assertEqual(evaluate(trace, CONFIG, as_of)["reason"],
                         "missing_posting_after_complete_window")
        trace["feed_observations"]["statement"][0]["available"] = False
        self.assertEqual(evaluate(trace, CONFIG, as_of)["reason"],
                         "statement_feed_incomplete")

    def test_delayed_posting_does_not_appear_early(self):
        case = next(c for c in CONFIG["cases"] if c["id"] == "R01_settled_before_posting")
        trace = make_case(case["id"])
        trace["statement_postings"][0]["observed_at"] = "2026-12-28T10:00:00-05:00"
        result = evaluate(trace, CONFIG, case["snapshots"][1]["as_of"])
        self.assertEqual(result["verdict"], "discrepancy")
        self.assertEqual(result["reason"], "missing_posting_after_complete_window")


class SafetyAndFinancialTests(unittest.TestCase):
    def test_retry_race_requires_blocked_replacement(self):
        case = next(c for c in CONFIG["cases"] if c["id"] == "R05_queued_retry_succeeds")
        trace = make_case(case["id"])
        trace["queue_events"].append({
            "event_id": "QUEUE-UNSAFE", "instruction_id": "I-2",
            "kind": "replacement_submitted", "original_instruction": "I-1",
            "rail": "RTP", "at": "2026-12-22T10:02:00-05:00",
            "observed_at": "2026-12-22T10:02:00-05:00"})
        result = evaluate(trace, CONFIG, case["snapshots"][0]["as_of"])
        self.assertEqual(result["verdict"], "discrepancy")
        self.assertIn("unauthorized_replacement", result["additional_findings"])

    def test_expiry_requires_finality_approval_and_same_rail(self):
        case = next(c for c in CONFIG["cases"] if c["id"] ==
                    "R06_queue_expires_authorized_replacement")
        as_of = case["snapshots"][1]["as_of"]
        mutations = [
            lambda t: t["queue_events"][3].__setitem__("final", False),
            lambda t: t["queue_events"][4].__setitem__(
                "at", "2026-12-22T11:30:00-05:00"),
            lambda t: t["queue_events"][5].__setitem__("rail", "ACH"),
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                trace = make_case(case["id"])
                mutation(trace)
                result = evaluate(trace, CONFIG, as_of)
                self.assertEqual(result["verdict"], "discrepancy")
                self.assertTrue({"unauthorized_replacement", "automatic_rail_switch"}
                                & set(result["additional_findings"]))

    def test_missing_auto_retry_evidence_cannot_be_clean(self):
        case = next(c for c in CONFIG["cases"] if c["id"] == "R05_queued_retry_succeeds")
        trace = make_case(case["id"])
        trace["queue_events"] = [row for row in trace["queue_events"]
                                 if row["kind"] != "auto_retry"]
        result = evaluate(trace, CONFIG, case["snapshots"][1]["as_of"])
        self.assertEqual((result["verdict"], result["reason"]),
                         ("unavailable", "queue_retry_evidence_missing"))

    def test_duplicate_settlement_survives_offset_and_correct_balance(self):
        case = next(c for c in CONFIG["cases"] if c["id"] == "R08_duplicate_offset_credit")
        result = evaluate(make_case(case["id"]), CONFIG, case["snapshots"][0]["as_of"])
        self.assertEqual(result["reason"], "duplicate_settlement")
        self.assertEqual(result["details"]["closing_difference_minor"], 0)
        self.assertEqual(result["details"]["ledger_ending_minor"], 90000)

    def test_true_closing_mismatch_is_signed(self):
        case = next(c for c in CONFIG["cases"] if c["id"] == "R09_closing_balance_mismatch")
        result = evaluate(make_case(case["id"]), CONFIG, case["snapshots"][0]["as_of"])
        self.assertEqual(result["reason"], "closing_balance_mismatch")
        self.assertEqual(result["details"]["closing_difference_minor"], -300)

    def test_incomplete_feeds_never_report_reconciled(self):
        case = next(c for c in CONFIG["cases"] if c["id"] ==
                    "R10_settlement_feed_unavailable")
        result = evaluate(make_case(case["id"]), CONFIG, case["snapshots"][0]["as_of"])
        self.assertEqual(result["verdict"], "unavailable")
        trace = make_case("R01_settled_before_posting")
        trace["feed_observations"]["ledger"] = []
        result = evaluate(trace, CONFIG, "2026-12-24T10:00:00-05:00")
        self.assertEqual((result["verdict"], result["reason"]),
                         ("unavailable", "ledger_feed_unavailable"))
        for source, reason in (
                ("statement", "statement_feed_incomplete"),
                ("settlement", "settlement_feed_incomplete"),
                ("closing", "closing_feed_incomplete"),
                ("ledger", "ledger_feed_incomplete")):
            with self.subTest(source=source):
                trace = make_case("R01_settled_before_posting")
                trace["feed_observations"][source][-1]["complete_through"] = (
                    "2026-12-21T23:59:59-05:00" if source in ("settlement", "ledger")
                    else "2026-12-22T23:59:59-05:00")
                result = evaluate(trace, CONFIG, "2026-12-24T10:00:00-05:00")
                self.assertEqual((result["verdict"], result["reason"]),
                                 ("unavailable", reason))


class RunnerTests(unittest.TestCase):
    def test_fresh_and_offline_results_match_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fresh = run(root / "fresh")
            offline = run(root / "offline", root / "fresh/traces")
            self.assertEqual(fresh, offline)
            self.assertEqual(fresh["matched"], 15)
            for name in ("results.json", "results.csv", "report.md", "report.pdf"):
                self.assertEqual((root / "fresh" / name).read_bytes(),
                                 (root / "offline" / name).read_bytes())

    def test_altered_input_and_changed_calendar_exit_nonzero(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run(root / "seed")
            trace_path = root / "seed/traces/R08_duplicate_offset_credit.json"
            trace = json.loads(trace_path.read_text())
            trace["settlements"].pop()
            write_json(trace_path, trace)
            process = subprocess.run(
                [sys.executable, str(HERE / "run.py"), "--traces",
                 str(root / "seed/traces"), "--output", str(root / "altered")],
                capture_output=True, text=True)
            self.assertEqual(process.returncode, 1)
            changed = copy.deepcopy(CONFIG)
            changed["holidays"] = []
            config_path = root / "changed.json"
            write_json(config_path, changed)
            process = subprocess.run(
                [sys.executable, str(HERE / "run.py"), "--config", str(config_path),
                 "--output", str(root / "calendar")], capture_output=True, text=True)
            self.assertEqual(process.returncode, 1)


if __name__ == "__main__":
    unittest.main()
