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
        self.assertEqual(r["hidden_swap_replay"], dict(
            cases=5, unresolved_without_links=5, false_restorations=0,
            detected_with_register=5, signed_errors_verified=5))

    def test_hidden_swap_needs_evidence(self):
        from random import Random
        from trials import author
        from adapter import normalize
        from reconcile import reconcile
        raw, _ = author(Random(186), "hidden_swap")
        row = reconcile(normalize(raw), 20)["i1"]
        self.assertEqual(row["verdict"], "allocation_unknown")
        self.assertTrue(all(leg["error"] is None for leg in row["legs"].values()))
        self.assertEqual(sorted(row["unassigned_entries"]), ["x5", "x7"])
        raw["allocation_register"] = [
            dict(entry="x5", cash_entry="x4", observed=19),
            dict(entry="x7", cash_entry="x6", observed=19)]
        self.assertEqual(reconcile(normalize(raw), 18)["i1"]["verdict"], "pending")
        row = reconcile(normalize(raw), 20)["i1"]
        self.assertEqual(row["verdict"], "allocation_mismatch")
        self.assertGreater(row["legs"]["x4"]["error"], 0)
        self.assertEqual(row["legs"]["x4"]["error"], -row["legs"]["x6"]["error"])
        raw["allocation_register"].reverse()
        for link, key in zip(raw["allocation_register"], ["x4", "x6"]):
            link["cash_entry"] = key
        self.assertEqual(reconcile(normalize(raw), 20)["i1"]["verdict"], "restored")

    def test_conflicting_register(self):
        from simulate import simulate
        from adapter import normalize
        from reconcile import reconcile
        raw = simulate(15)
        raw["allocation_register"] = [dict(entry="x5", cash_entry="x6", observed=18)]
        self.assertEqual(reconcile(normalize(raw), 20)["i1"]["verdict"], "allocation_unknown")

    def test_register_scope_replay_and_observation(self):
        from simulate import simulate, griffin_export, starling_export
        from adapter import normalize
        from fps import timeline
        raw = simulate(18)
        link = dict(entry="x7", cash_entry="x6", observed=19)
        raw["allocation_register"] = [link, link.copy()]
        for export in (lambda x: x, griffin_export, starling_export):
            frames = timeline(normalize(export(raw)))
            self.assertEqual(frames[-2]["second"], 19)
            self.assertEqual(frames[-1]["detail"]["i1"]["register_links"], {"x7":["x6"]})
            self.assertEqual(frames[-1]["uk"]["i1"], "restored")
        raw["allocation_register"].append(dict(link, cash_entry="x4"))
        self.assertEqual(timeline(normalize(raw))[-1]["uk"]["i1"], "allocation_unknown")
        for invalid in (dict(observed=21), dict(entry="x2"), dict(cash_entry=" ")):
            raw["allocation_register"] = [{**link, **invalid}]
            self.assertRaises(ValueError, normalize, raw)

    def test_paired_evidence_counts(self):
        r = run()
        self.assertEqual(r["uk_outcomes"], dict(exact_labels=440, withheld_unresolved=40, other_misses=0))
        self.assertEqual(r["hidden_swap_replay"], dict(
            cases=40, unresolved_without_links=40, false_restorations=0,
            detected_with_register=40, signed_errors_verified=40))
