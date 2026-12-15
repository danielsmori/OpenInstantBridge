"""Regression gates for the published before/after recovery evidence."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class ComparisonTest(unittest.TestCase):
    def test_preserved_before_and_corrected_after_have_same_36_scenarios(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "comparison.md"
            run = subprocess.run(
                [sys.executable, str(ROOT / "compare.py"),
                 str(ROOT / "evidence" / "raw"),
                 str(ROOT / "evidence" / "after" / "raw"), str(report)],
                capture_output=True, text=True, check=False)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            counts = json.loads(run.stdout)
            self.assertEqual(counts["scenario_count"], 36)
            self.assertEqual(counts["before"]["balance"], {"agree": 30, "mismatch": 6})
            self.assertEqual(counts["after"]["balance"], {"agree": 36})
            self.assertEqual(counts["before"]["routing"], {"expected": 36})
            self.assertEqual(counts["after"]["routing"], {"expected": 36})
            self.assertEqual(report.read_text().count("| capped-offline_unknown-"), 3)

    def test_missing_core_observation_is_reported_undetermined(self):
        with tempfile.TemporaryDirectory() as directory:
            after = Path(directory) / "after"
            shutil.copytree(ROOT / "evidence" / "after" / "raw", after)
            path = after / "capped-offline_unknown-1.json"
            trace = json.loads(path.read_text())
            trace["steps"][-1].pop("core_available_minor")
            path.write_text(json.dumps(trace))
            report = Path(directory) / "comparison.md"
            run = subprocess.run(
                [sys.executable, str(ROOT / "compare.py"),
                 str(ROOT / "evidence" / "raw"), str(after), str(report)],
                capture_output=True, text=True, check=False)
            self.assertNotEqual(run.returncode, 0)
            row = next(line for line in report.read_text().splitlines()
                       if line.startswith("| capped-offline_unknown-1 |"))
            self.assertIn("undetermined", row)
            self.assertIn("complete → incomplete", row)


if __name__ == "__main__":
    unittest.main()
