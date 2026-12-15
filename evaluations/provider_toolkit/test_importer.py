import copy
import tempfile
import unittest
from pathlib import Path

from import_generic import convert
from make_samples import make
from model import InputError, read_json
from scorer import score


class ImporterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        make(self.folder)
        self.export = read_json(self.folder / "mock-provider-export.json")
        self.mapping = read_json(self.folder / "mock-provider-mapping.json")

    def test_equivalent_records_score_identically(self):
        imported = convert(self.export, self.mapping)
        project = read_json(self.folder / "project-observations.json")
        expected = read_json(self.folder / "sample-expectations.json")
        alerts = read_json(self.folder / "sample-alerts.json")
        self.assertEqual(score(imported, expected, alerts), score(project, expected, alerts))

    def test_partial_export_preserves_other_findings(self):
        imported = convert(read_json(self.folder / "partial-provider-export.json"), self.mapping)
        result = score(imported, read_json(self.folder / "sample-expectations.json"),
                       read_json(self.folder / "sample-alerts.json"))
        self.assertEqual(result["cases"][0]["financial_effect"]["verdict"], "undetermined")
        balance = next(r for r in result["assessment_units"] if r["check"] == "final_balance")
        self.assertEqual(balance["classification"], "undetermined")
        self.assertIn("terminal bridge and core balances", balance["missing"])
        self.assertTrue(any(r["observed"] != "undetermined" for r in result["assessment_units"]
                            if r["check"] != "final_balance"))

    def test_rejects_sensitive_unknown_field_without_echo(self):
        export = copy.deepcopy(self.export)
        sentinel = "SECRET-CUSTOMER-ACCOUNT-98111"
        export["records"][0]["raw_account_number"] = sentinel
        with self.assertRaises(InputError) as caught:
            convert(export, self.mapping)
        self.assertNotIn(sentinel, str(caught.exception))

    def test_rejects_missing_currency_and_duplicate_event(self):
        export = copy.deepcopy(self.export)
        del export["records"][0][self.mapping["fields"]["currency"]]
        with self.assertRaises(InputError):
            convert(export, self.mapping)
        export = copy.deepcopy(self.export)
        export["records"].append(copy.deepcopy(export["records"][0]))
        with self.assertRaises(InputError):
            convert(export, self.mapping)


if __name__ == "__main__":
    unittest.main()
