import unittest
import tempfile
from pathlib import Path

from report import build_report
from report_generic import build as build_generic_report
from make_samples import make
from model import read_json


class ReportTests(unittest.TestCase):
    def test_historical_report_reconciles_all_paired_runs(self):
        report = build_report()
        self.assertEqual(len(report["paired_runs"]), 36)
        self.assertEqual(report["routing"], {"before_expected": 36, "after_expected": 36})
        self.assertEqual(report["actual_financial_effect"]["before_agree"], 30)
        self.assertEqual(report["actual_financial_effect"]["after_agree"], 36)
        mismatches = [r for r in report["paired_runs"] if r["before"]["verdict"] == "mismatch"]
        self.assertEqual(len(mismatches), 6)
        self.assertEqual({r["before"]["bridge_minus_core_minor"] for r in mismatches}, {30000})
        self.assertEqual(report["alert_quality"]["before"]["excluded"], 369)
        self.assertTrue(any(r["before"]["core_minor"] < 0 for r in report["paired_runs"]))

    def test_generic_and_partial_reports_use_same_normalized_results(self):
        with tempfile.TemporaryDirectory() as directory:
            make(directory)
            folder = Path(directory)
            expected = read_json(folder / "sample-expectations.json")
            alerts = read_json(folder / "sample-alerts.json")
            from import_generic import convert
            mapping = read_json(folder / "mock-provider-mapping.json")
            project = read_json(folder / "project-observations.json")
            mock = convert(read_json(folder / "mock-provider-export.json"), mapping)
            partial = convert(read_json(folder / "partial-provider-export.json"), mapping)
            self.assertEqual(build_generic_report(project, expected, alerts),
                             build_generic_report(mock, expected, alerts))
            limited = build_generic_report(partial, expected, alerts)
            self.assertEqual(limited["cases"][0]["financial_effect"]["verdict"], "undetermined")
            self.assertEqual(limited["responsible_party"], "unavailable; assign with the institution")


if __name__ == "__main__":
    unittest.main()
