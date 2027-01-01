"""Assert every isolated review mutation through scorer and offline CLI."""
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
ARCHIVE = HERE / "evidence/v1/traces"


def mutate(trace, label):
    if label == "missing_approval_submission":
        del trace["queue_events"][4:6]
    elif label == "late_failure_observation":
        trace["queue_events"][3]["observed_at"] = "2026-12-22T13:00:00-05:00"
    elif label == "early_replacement_settlement":
        trace["settlements"][0]["settled_at"] = "2026-12-22T12:05:00-05:00"
    elif label == "retry_after_expiry":
        trace["queue_events"][0]["queued_until"] = "2026-12-22T10:30:00-05:00"
    elif label == "unrelated_block":
        trace["queue_events"][2]["instruction_id"] = "OTHER"
    elif label == "missing_retry_completion":
        del trace["queue_events"][3:]
    elif label == "wrong_debit_account":
        trace["ledger_events"][1]["account_id"] = "OTHER"
    elif label == "wrong_debit_currency":
        trace["ledger_events"][1]["currency"] = "EUR"
    elif label == "one_cent_hold":
        trace["ledger_events"][0]["amount_minor"] = 1
    elif label == "instruction_vs_debit_amount":
        trace["instructions"][0]["amount_minor"] = 12000
        trace["settlements"][0]["amount_minor"] = 12000
    elif label == "partial_statement_closing":
        trace["feed_observations"]["statement"][0]["complete_through"] = "2026-12-23T12:00:00-05:00"
        trace["closing_balances"][0]["amount_minor"] = 89900
    elif label == "premature_closing":
        trace["closing_balances"][0]["observed_at"] = "2026-12-23T08:00:00-05:00"


PROBES = (
    ("R06_queue_expires_authorized_replacement", "missing_approval_submission", "replacement_evidence_missing"),
    ("R06_queue_expires_authorized_replacement", "late_failure_observation", "unauthorized_replacement"),
    ("R06_queue_expires_authorized_replacement", "early_replacement_settlement", "replacement_evidence_missing"),
    ("R05_queued_retry_succeeds", "retry_after_expiry", "retry_outside_queue_interval"),
    ("R05_queued_retry_succeeds", "unrelated_block", "queue_identity_invalid"),
    ("R05_queued_retry_succeeds", "missing_retry_completion", "queue_finality_missing"),
    ("R01_settled_before_posting", "wrong_debit_account", "ledger_reference_mismatch"),
    ("R01_settled_before_posting", "wrong_debit_currency", "ledger_reference_mismatch"),
    ("R01_settled_before_posting", "one_cent_hold", "ledger_amount_mismatch"),
    ("R01_settled_before_posting", "instruction_vs_debit_amount", "ledger_amount_mismatch"),
    ("R01_settled_before_posting", "partial_statement_closing", "statement_feed_incomplete"),
    ("R01_settled_before_posting", "premature_closing", "closing_period_not_final"),
)


class ReviewProbes(unittest.TestCase):
    def test_all_twelve_score_and_fail_cli(self):
        originals = {path.stem: json.loads(path.read_text()) for path in ARCHIVE.glob("*.json")}
        self.assertEqual(len(originals), 10)
        for stem, label, reason in PROBES:
            with self.subTest(label=label):
                traces = copy.deepcopy(originals)
                mutate(traces[stem], label)
                as_of = CASES[stem]["snapshots"][-1]["as_of"]
                scored = evaluate(traces[stem], CONFIG, as_of)
                self.assertNotEqual(scored["verdict"], "reconciled")
                self.assertIn(reason, [scored["reason"], *scored["additional_findings"]])
                with tempfile.TemporaryDirectory() as temp:
                    folder = Path(temp)
                    for name, trace in traces.items():
                        write_json(folder / "traces" / (name + ".json"), trace)
                    process = subprocess.run([sys.executable, str(HERE / "run.py"),
                        "--traces", str(folder / "traces"), "--output", str(folder / "out")],
                        capture_output=True, text=True)
                    self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
                    result = json.loads((folder / "out/results.json").read_text())
                    self.assertLess(result["matched"], 15)
                    rows = [row for row in result["results"] if row["case"] == stem]
                    self.assertTrue(any(reason in [row["observed_reason"],
                        *row["additional_findings"]] and not row["matched"] for row in rows))


if __name__ == "__main__":
    unittest.main()
