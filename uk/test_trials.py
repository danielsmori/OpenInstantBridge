import json
from pathlib import Path
import unittest

from trials import run


class Trials(unittest.TestCase):
    def test_published_seed(self):
        self.assertEqual(run(), json.loads(Path(__file__).with_name("trials.json").read_text()))

    def test_new_seed(self):
        r = run(909, 5)
        self.assertEqual(r["failures"]["amounts"], 0)
        self.assertEqual(r["failures"]["permutation"], 0)
        self.assertEqual(r["passes"]["concurrent"]["uk"], 5)
        self.assertEqual(r["passes"]["misallocated"]["uk"], 5)
        self.assertEqual(r["passes"]["hidden_swap"]["uk"], 0)
