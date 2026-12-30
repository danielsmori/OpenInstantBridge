import json
import unittest
from pathlib import Path

from simulate import CASES
from fps import benchmark, score, timeline, simulate, normalize, griffin_export, reconcile


def final(d):
    return reconcile(normalize(d), d["cutoff"])["i1"]


class Tests(unittest.TestCase):
    def test_matrix(self):
        result = benchmark()
        self.assertEqual(result, json.loads(Path(__file__).with_name("report.json").read_text()))
        for case in result["cases"].values():
            self.assertTrue(case["uk"]["match"] and case["uk"]["amounts_match"])

    def test_both_formats(self):
        for n in CASES:
            d = simulate(n)
            g = normalize(griffin_export(d))
            self.assertEqual(timeline(normalize(d)), timeline(g))
            self.assertIn("payment-url", g["events"][-1 if n == 5 else 0]["raw"])

    def test_early(self):
        d = normalize(simulate(1))
        self.assertEqual(reconcile(d, 5)["i1"]["ledger_credit"], 0)
        self.assertEqual(reconcile(d, 7)["i1"]["customer_delta"], 0)
        self.assertEqual(reconcile(d, 8)["i1"]["customer_delta"], 0)

    def test_timeout(self):
        d = normalize(simulate(5))
        self.assertEqual(reconcile(d, 3)["i1"]["submission"], {"p1":"unknown"})
        self.assertEqual(reconcile(d, 6)["i1"]["submission"], {"p1":"accepted"})

    def test_receiver(self):
        d = normalize(simulate(9))
        self.assertEqual(reconcile(d, 17)["i1"]["availability"], "unknown")
        self.assertEqual(reconcile(d, 18)["i1"]["availability"], "posted")

    def test_order(self):
        d = simulate(10)
        d["events"].reverse()
        self.assertEqual(final(d)["submission"], {"p1":"delivered"})

    def test_cutoff(self):
        d = normalize(simulate(12))
        self.assertEqual(reconcile(d, 19)["i1"]["verdict"], "pending")
        self.assertEqual(reconcile(d, 20)["i1"]["verdict"], "missing_credit")

    def test_offset(self):
        d = simulate(3)
        d["events"].append(dict(d["events"][1], entry="extra", event="extra"))
        r = final(d)
        self.assertEqual((r["customer_delta"], r["debit_error"], r["credit_error"]), (0,10000,10000))

    def test_entry_replay(self):
        d = simulate(1)
        d["events"].append(dict(d["events"][-2], event="another"))
        self.assertEqual(final(d)["ledger_credit"], 10000)

    def test_invalid(self):
        for field, value in (("currency","USD"), ("pence",1.5), ("observed",21), ("entry","")):
            d = simulate(1)
            d["events"][0][field] = value
            self.assertRaises(ValueError, normalize, d)
        d = simulate(2)
        d["events"][4]["pence"] = 1
        self.assertRaises(ValueError, normalize, d)

    def test_no_guess(self):
        d = simulate(1)
        d["events"][3]["original"] = "unknown"
        self.assertEqual(final(d)["verdict"], "unlinked")

    def test_independent_truth(self):
        r = score(normalize(simulate(3)), [5, {"i1":["restored",0,0]}])
        self.assertFalse(r["uk"]["match"])
        self.assertFalse(r["uk"]["amounts_match"])
        self.assertIsNone(r["uk"]["seconds"])

    def test_partial_principal(self):
        r = final(simulate(13))
        self.assertEqual((r["verdict"], r["customer_delta"], r["credit_error"]),
                         ("partially_restored", -6250, 0))

    def test_split_postings(self):
        d = normalize(simulate(14))
        self.assertEqual(reconcile(d, 8)["i1"]["verdict"], "pending")
        self.assertEqual(reconcile(d, 9)["i1"]["verdict"], "restored")
        self.assertEqual(reconcile(d, 20)["i1"]["customer_delta"], 0)

    def test_split_returns_and_replays(self):
        d = simulate(15)
        for e in list(d["events"]):
            if e["state"] == "credit":
                d["events"].append(dict(e, event="again"+e["event"], observed=12))
        data = normalize(d)
        self.assertEqual(reconcile(data, 7)["i1"]["verdict"], "partially_restored")
        self.assertEqual(reconcile(data, 9)["i1"]["verdict"], "pending")
        r = final(d)
        self.assertEqual((r["verdict"], r["cash_credit"], r["ledger_credit"]),
                         ("restored", 10000, 10000))

    def test_split_short_and_excess(self):
        for delta, label in [(-1, "missing_credit"), (1, "excess_credit")]:
            for n in (13, 14, 15):
                with self.subTest(n=n, delta=delta):
                    d = simulate(n)
                    d["events"][-1]["pence"] += delta
                    r = final(d)
                    self.assertEqual((r["verdict"], r["credit_error"]), (label, delta))

    def test_split_cash_cap(self):
        d = simulate(15)
        d["events"][-2]["pence"] += 1
        d["events"][-1]["pence"] += 1
        r = final(d)
        self.assertEqual((r["verdict"], r["credit_error"]), ("cash_mismatch", 1))

    def test_split_incomplete_or_unlinked(self):
        d = simulate(15)
        d["events"][-2]["original"] = None
        self.assertEqual(final(d)["verdict"], "unlinked")
        d["complete"]["ledger"] = False
        self.assertEqual(final(d)["verdict"], "incomplete")
        self.assertIsNone(final(d)["credit_error"])

    def test_incomplete_cash(self):
        d = simulate(1)
        d["complete"]["cash"] = False
        self.assertEqual(final(d)["verdict"], "incomplete")
        self.assertIsNone(final(d)["credit_error"])

    def test_offsetting_allocations(self):
        d = normalize(simulate(16))
        self.assertEqual(reconcile(d, 11)["i1"]["verdict"], "pending")
        r = reconcile(d, 20)["i1"]
        self.assertEqual((r["customer_delta"], r["credit_error"]), (0, 0))
        self.assertEqual(r["verdict"], "allocation_mismatch")
        self.assertEqual({k:v["error"] for k,v in r["legs"].items()}, {"x4":-1000, "x6":1000})
        wrong = [5, {"i1":["allocation_mismatch",0,0,{"x4":1000,"x6":-1000}]}]
        self.assertFalse(score(d, wrong)["uk"]["amounts_match"])

    def test_leg_split_replay_and_order(self):
        d = simulate(17)
        d["events"].append(dict(d["events"][-1], event="again", observed=15))
        d["events"].reverse()
        r = final(d)
        self.assertEqual(r["verdict"], "restored")
        self.assertEqual(r["legs"]["x6"], dict(cash=6000, ledger=6000, entries=["x7","x8"], error=0))

    def test_unknown_allocation(self):
        for ref in ("absent", "x999"):
            d = simulate(18)
            d["events"][-1]["refund_leg"] = ref
            r = final(d)
            self.assertEqual(r["verdict"], "allocation_unknown")
            self.assertEqual(r["unassigned_entries"], ["x7"])
            self.assertTrue(all(v["error"] is None for v in r["legs"].values()))

    def test_conflicting_replay_leg(self):
        d = simulate(15)
        d["events"].append(dict(d["events"][-1], event="again", refund_leg="x4"))
        self.assertRaises(ValueError, normalize, d)

    def test_wrong_leg_same_total(self):
        d = simulate(15)
        d["events"][-1]["refund_leg"] = "x4"
        r = final(d)
        self.assertEqual(r["verdict"], "allocation_mismatch")
        self.assertEqual(r["legs"]["x6"]["error"], -6000)

    def test_incomplete_allocation(self):
        d = simulate(16)
        d["complete"]["cash"] = False
        r = final(d)
        self.assertEqual(r["verdict"], "incomplete")
        self.assertTrue(all(v["error"] is None for v in r["legs"].values()))

    def test_residual_at_cutoff(self):
        d = normalize(simulate(18))
        self.assertEqual(reconcile(d, 19)["i1"]["verdict"], "pending")
        r = reconcile(d, 20)["i1"]
        self.assertEqual(r["inferred_entries"], {"x7":"x6"})
        self.assertEqual(r["verdict"], "allocation_unknown")
        self.assertEqual(r["legs"]["x6"]["ledger"], 0)

    def test_unique_split_reordered_replay(self):
        d = simulate(20)
        d["events"].append(dict(d["events"][-1], event="again", observed=14))
        d["events"].reverse()
        self.assertEqual(final(d)["verdict"], "allocation_unknown")
        self.assertEqual(final(d)["inferred_entries"], {"x6":"x5", "x7":"x4", "x8":"x5"})

    def test_multiple_assignments(self):
        for n in (19, 21):
            r = final(simulate(n))
            self.assertEqual(r["verdict"], "allocation_unknown")
            self.assertFalse(r["inferred_entries"])
            self.assertTrue(all(v["error"] is None for v in r["legs"].values()))

    def test_no_exact_fit(self):
        d = simulate(19)
        d["events"][-1]["pence"] += 1
        d["events"][-2]["pence"] -= 1
        self.assertEqual(final(d)["verdict"], "allocation_unknown")

    def test_no_inference_incomplete_or_invalid(self):
        d = simulate(20)
        d["complete"]["ledger"] = False
        self.assertFalse(final(d)["inferred_entries"])
        d["complete"]["ledger"] = True
        d["events"][-1]["refund_leg"] = "unknown"
        self.assertFalse(final(d)["inferred_entries"])

    def test_search_limit_after_first_solution(self):
        from reconcile import unique_assignment
        legs = {"a":dict(cash=6, ledger=0), "b":dict(cash=4, ledger=0)}
        rows = [dict(entry="one", pence=6), dict(entry="two", pence=4)]
        self.assertIsNone(unique_assignment(legs, rows, budget=3))
        self.assertEqual(unique_assignment(legs, rows), {"one":"a", "two":"b"})
