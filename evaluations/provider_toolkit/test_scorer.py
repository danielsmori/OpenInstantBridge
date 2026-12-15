import copy
import unittest

from control import build
from scorer import score
from model import InputError


class ScorerTests(unittest.TestCase):
    def setUp(self):
        self.observations, self.expectations, self.alerts = build()

    def test_independent_control_classifications_and_denominators(self):
        result = score(self.observations, self.expectations, self.alerts)
        self.assertEqual({k: result["metrics"]["all"][k]
                          for k in ("TP", "FN", "FP", "TN", "excluded")},
                         {"TP": 2, "FN": 2, "FP": 1, "TN": 1, "excluded": 0})
        self.assertEqual(result["metrics"]["all"]["recall"]["display"], "2/4")
        self.assertEqual(len(result["duplicates"]), 1)
        self.assertEqual(len(result["late"]), 1)

    def test_missing_and_partial_feeds_are_not_zero_alerts(self):
        feeds = copy.deepcopy(self.alerts)
        feeds["feeds"][0]["status"] = "missing"
        result = score(self.observations, self.expectations, feeds)
        self.assertEqual(result["metrics"]["all"]["excluded"], 1)
        feeds["feeds"][1]["status"] = "incomplete"
        result = score(self.observations, self.expectations, feeds)
        self.assertEqual(result["metrics"]["all"]["excluded"], 2)

    def test_incomplete_financial_observation_is_undetermined(self):
        observations = copy.deepcopy(self.observations)
        observations["cases"][4]["events"][1]["complete"] = False
        result = score(observations, self.expectations, self.alerts)
        row = next(r for r in result["assessment_units"] if r["case_id"] == "clean")
        self.assertEqual(row["classification"], "undetermined")
        clean = next(c for c in result["cases"] if c["case_id"] == "clean")
        self.assertEqual(clean["financial_effect"]["verdict"], "undetermined")

    def test_expected_label_cannot_override_observation(self):
        expected = copy.deepcopy(self.expectations)
        expected["units"][0]["expected"] = "clean"
        with self.assertRaises(InputError):
            score(self.observations, expected, self.alerts)

    def test_unmatched_alert_is_not_counted_as_detection(self):
        feeds = copy.deepcopy(self.alerts)
        feeds["feeds"][1]["alerts"][0]["correlation_key"] = "wrong"
        result = score(self.observations, self.expectations, feeds)
        self.assertEqual(result["metrics"]["all"]["TP"], 1)
        self.assertEqual(len(result["unmatched"]), 1)


if __name__ == "__main__":
    unittest.main()
