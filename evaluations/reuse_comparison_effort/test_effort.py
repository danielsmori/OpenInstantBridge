"""Mutation, order and deterministic reproduction checks for synthetic comparison."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from ingest import normalize
from run import FIX, digest, run
from score_shared import supplement
from verify_saved import check


class IngressTests(unittest.TestCase):
    def source(self, name):
        return json.loads((FIX / f"{name}.json").read_text())

    def test_semantic_parity_and_order_independence(self):
        expected = normalize(self.source("alpha"))
        self.assertEqual(expected, normalize(self.source("beta-v1")))
        self.assertEqual(expected, normalize(self.source("beta-v2")))
        alpha = self.source("alpha")
        alpha["records"].reverse()
        self.assertEqual(expected, normalize(alpha))
        beta = self.source("beta-v1")
        for feed in ("accounts", "rail", "postings"):
            beta[feed].reverse()
        self.assertEqual(expected, normalize(beta))

    def test_negative_controls(self):
        for name in ("negative-personal-field", "negative-money-unit", "negative-duplicate-id"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                normalize(self.source(name))

    def test_missing_observations_stay_undetermined(self):
        rows = normalize(self.source("alpha"))
        incomplete = next(row for row in rows if row["case"] == "incomplete")
        self.assertIsNone(incomplete["core"])
        self.assertIsNone(incomplete["posting"])
        self.assertEqual(supplement([incomplete])["incomplete"]["duplicate_settlement"], "undetermined")

    def test_balanced_duplicate_and_ambiguous_reference(self):
        rows = normalize(self.source("beta-v2"))
        values = supplement(rows)
        self.assertEqual(values["balanced_double_settlement"]["duplicate_settlement"], "issue")
        self.assertEqual(values["ambiguous_reference"]["reference"], "ambiguous")
        altered = copy.deepcopy(self.source("beta-v1"))
        altered["rail"][0]["original_ids"] = ["one", "two"]
        self.assertEqual(supplement(normalize(altered))["ambiguous_reference"]["reference"], "ambiguous")

    def test_broken_split_feed_and_money_precision(self):
        beta = self.source("beta-v1")
        beta["postings"].pop()
        with self.assertRaisesRegex(ValueError, "split feed"):
            normalize(beta)
        migrated = self.source("beta-v2")
        migrated["records"][0]["transaction"]["balances"]["core_micro"] = 1000000001
        with self.assertRaisesRegex(ValueError, "precision"):
            normalize(migrated)

    def test_deterministic_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            first, second = Path(temp) / "first", Path(temp) / "second"
            self.assertEqual(run(first, repetitions=1)["matched"], 36)
            self.assertEqual(run(second, repetitions=1)["matched"], 36)
            for line in (first / "SHA256SUMS").read_text().splitlines():
                _, name = line.split()
                self.assertEqual(digest(first / name), digest(second / name), name)

    def test_offline_recheck_rejects_altered_report_even_with_new_hash(self):
        original = FIX.parent / "evidence/v2"
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "saved"
            shutil.copytree(original, folder)
            self.assertEqual(check(folder), 36)
            path = folder / "alpha-A-raw.json"
            report = json.loads(path.read_text())
            report["cases"][0]["observed_checks"]["extra_submission"] = "issue"
            path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
            manifest = folder / "SHA256SUMS"
            lines = manifest.read_text().splitlines()
            lines = [(hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name)
                     if line.endswith("  " + path.name) else line for line in lines]
            manifest.write_text("\n".join(lines) + "\n")
            with self.assertRaisesRegex(ValueError, "native checks contradict observations"):
                check(folder)


if __name__ == "__main__":
    unittest.main()
