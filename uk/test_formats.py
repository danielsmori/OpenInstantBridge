import unittest

from adapter import normalize
from fps import timeline
from simulate import CASES, simulate, starling_export, griffin_export


class Profiles(unittest.TestCase):
    def test_parity(self):
        for n in CASES:
            data = simulate(n)
            expected = timeline(normalize(data))
            for export in (starling_export, griffin_export):
                with self.subTest(case=n, export=export):
                    self.assertEqual(timeline(normalize(export(data))), expected)

    def test_settled_only(self):
        for change in (dict(status="PENDING"), dict(direction="unknown"),
                       dict(feedItemUid="  "), dict(amount=dict(currency="GBP", minorUnits=-1))):
            d = starling_export(simulate(1))
            d["events"][0].update(change)
            self.assertRaises(ValueError, normalize, d)
