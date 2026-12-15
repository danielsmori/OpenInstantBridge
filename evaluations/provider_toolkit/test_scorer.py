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

    def window_fixture(self, overlapping=False, second_alert=False, incomplete_pending=False):
        observations, expectations, feeds = copy.deepcopy(self.observations), copy.deepcopy(self.expectations), copy.deepcopy(self.alerts)
        observations["cases"] = [next(c for c in observations["cases"] if c["case_id"] == "missed")]
        expectations["units"] = [next(u for u in expectations["units"] if u["case_id"] == "missed")]
        feeds["feeds"] = [next(f for f in feeds["feeds"] if f["case_id"] == "missed")]
        case = observations["cases"][0]
        pending_event = copy.deepcopy(next(e for e in case["events"] if e["event_type"] == "posting"))
        pending_event["event_id"] += ".pending"
        pending_event["phase"] = "pending"
        pending_event["complete"] = not incomplete_pending
        case["events"].append(pending_event)
        terminal = expectations["units"][0]
        pending = copy.deepcopy(terminal)
        pending["trigger_phase"] = "pending"
        pending["window_end_phase"] = "terminal" if overlapping else "pending"
        expectations["units"].append(pending)
        feed = feeds["feeds"][0]
        feed["alerts"] = [{"alert_id": "terminal-alert", "correlation_key": "missed",
                           "operation": "S1", "check": "missing_posting", "phase": "terminal",
                           "origin": "project_synthetic_control", "time": {"basis": "simulated_tick", "value": 11},
                           "source_ref": "evaluations/provider_toolkit/control.py"}]
        if second_alert:
            another = copy.deepcopy(feed["alerts"][0])
            another["alert_id"] = "terminal-alert-2"
            feed["alerts"].append(another)
        return observations, expectations, feeds

    def test_terminal_alert_is_not_consumed_as_late_by_pending_window(self):
        result = score(*self.window_fixture())
        rows = {r["trigger_phase"]: r for r in result["assessment_units"]}
        self.assertEqual(rows["pending"]["classification"], "FN")
        self.assertEqual(rows["terminal"]["classification"], "TP")
        self.assertEqual(result["late"], [])

    def test_overlapping_windows_use_maximum_one_to_one_match(self):
        one = score(*self.window_fixture(overlapping=True))
        rows = {r["trigger_phase"]: r for r in one["assessment_units"]}
        self.assertEqual(rows["pending"]["classification"], "FN")
        self.assertEqual(rows["terminal"]["classification"], "TP")
        two = score(*self.window_fixture(overlapping=True, second_alert=True))
        self.assertEqual(two["metrics"]["all"]["TP"], 2)
        self.assertEqual(two["metrics"]["all"]["FN"], 0)
        self.assertEqual(two["duplicates"], [])
        three_inputs = self.window_fixture(overlapping=True, second_alert=True)
        extra = copy.deepcopy(three_inputs[2]["feeds"][0]["alerts"][0])
        extra["alert_id"] = "terminal-alert-3"
        three_inputs[2]["feeds"][0]["alerts"].append(extra)
        three = score(*three_inputs)
        self.assertEqual(three["metrics"]["all"]["TP"], 2)
        self.assertEqual(len(three["duplicates"]), 1)

    def test_matching_is_independent_of_unit_event_and_alert_order(self):
        data = self.window_fixture(overlapping=True, second_alert=True)
        baseline = score(*data)
        reversed_data = copy.deepcopy(data)
        reversed_data[0]["cases"][0]["events"].reverse()
        reversed_data[1]["units"].reverse()
        reversed_data[2]["feeds"][0]["alerts"].reverse()
        self.assertEqual(score(*reversed_data), baseline)

    def test_incomplete_pending_observation_cannot_steal_terminal_alert(self):
        result = score(*self.window_fixture(incomplete_pending=True))
        rows = {r["trigger_phase"]: r for r in result["assessment_units"]}
        self.assertEqual(rows["pending"]["classification"], "undetermined")
        self.assertEqual(rows["terminal"]["classification"], "TP")
        self.assertEqual(result["late"], [])
    def test_incompatible_time_basis_has_no_delay(self):
        feeds = copy.deepcopy(self.alerts)
        feeds["feeds"][1]["alerts"][0]["time"] = {"basis": "wall_utc", "value": "2026-11-15T00:00:00Z"}
        result = score(self.observations, self.expectations, feeds)
        row = next(r for r in result["assessment_units"] if r["case_id"] == "extra")
        self.assertEqual(row["classification"], "TP")
        self.assertIsNone(row["delay"]["value"])
        self.assertEqual(row["delay"]["reason"], "incompatible_or_unavailable_time_basis")

    def test_unmatched_case_and_duplicate_event_fail(self):
        expected = copy.deepcopy(self.expectations)
        expected["units"][0]["case_id"] = "nonexistent"
        with self.assertRaises(InputError):
            score(self.observations, expected, self.alerts)
        observed = copy.deepcopy(self.observations)
        observed["cases"][0]["events"].append(copy.deepcopy(observed["cases"][0]["events"][0]))
        with self.assertRaises(InputError):
            score(observed, self.expectations, self.alerts)


if __name__ == "__main__":
    unittest.main()
