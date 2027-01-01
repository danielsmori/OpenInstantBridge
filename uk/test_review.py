import unittest

from adapter import normalize
from fps import timeline
from simulate import griffin_export, simulate


def last(data):
    return timeline(normalize(data))[-1]


class Review(unittest.TestCase):
    def test_one_penny_receiver(self):
        data = simulate(9)
        data["events"][-1]["pence"] = 1
        self.assertEqual(last(data)["uk"]["i1"], "availability_unknown")

    def test_blank_join(self):
        for export in (lambda x: x, griffin_export):
            with self.subTest(export=export):
                data = simulate(1)
                data["events"][0]["scheme"] = data["events"][3]["original"] = "  "
                self.assertRaises(ValueError, normalize, export(data))

    def test_duplicate_with_unmatched_cash(self):
        data = simulate(6)
        data["events"].append(dict(simulate(4)["events"][-1], event="unmatched", entry="return"))
        frame = last(data)
        row = frame["detail"]["i1"]
        self.assertEqual(row["verdict"], "duplicate_debit")
        self.assertIn("unlinked", row["findings"])
        self.assertEqual(row["debit_error"], 10000)
        self.assertEqual(frame["account"]["unmatched_pence"], 10000)

    def test_receiver_replay_conflict_and_identity(self):
        data = simulate(9)
        r = data["events"][-1]
        data["events"].append(dict(r, observed=19))
        self.assertEqual(last(data)["uk"]["i1"], "available")
        for change in (dict(pence=1), dict(scheme=None), dict(scheme="other"),
                       dict(attempt="new", payment="other"), dict(pence=10001), {}):
            data["events"][-1] = dict(r, event="other", **change)
            self.assertEqual(last(data)["detail"]["i1"]["availability"], "unknown")

    def test_scheme_padding_and_missing(self):
        for export in (lambda x: x, griffin_export):
            data = simulate(1)
            for value, outcome in (("abc  ", "restored"), (None, "unlinked")):
                data["events"][0]["scheme"] = data["events"][3]["original"] = value
                normalized = normalize(export(data))
                self.assertEqual(normalized["events"][0]["scheme"], value)
                self.assertEqual(timeline(normalized)[-1]["uk"]["i1"], outcome)

    def test_account_total_once(self):
        frame = last(simulate(4))
        self.assertEqual(frame["account"]["unmatched_pence"], 10000)
        self.assertEqual(len(frame["detail"]), 2)
        self.assertTrue(all("unmatched_pence" not in r for r in frame["detail"].values()))
