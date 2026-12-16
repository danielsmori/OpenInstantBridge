import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

try:
    from .evaluate import evaluate
    from .run import pdf, scenario_assertions
    from .simulate import AppendOnlyStore, BankStore, decision, dispatch, recovered_decision, run_case
except ImportError:
    from evaluate import evaluate
    from run import pdf, scenario_assertions
    from simulate import AppendOnlyStore, BankStore, decision, dispatch, recovered_decision, run_case

BASE = Path(__file__).resolve().parent
CASES = {c["id"]: c for c in json.loads((BASE / "scenarios-v2.json").read_text())["cases"]}


class CrossChannelTests(unittest.TestCase):
    def trace(self, case, repetition=1):
        with tempfile.TemporaryDirectory() as folder:
            return run_case(CASES[case], repetition, folder)

    def test_full_matrix_and_provider_misses(self):
        expected = json.loads((BASE / "expected-v4.json").read_text())["case_expectations"]
        for case in CASES:
            for repetition in (1, 2, 3):
                with self.subTest(case=case, repetition=repetition):
                    result = evaluate(self.trace(case, repetition))
                    self.assertEqual(result["decision"], "hold")
                    self.assertEqual({x["financial"] for x in result["instructions"]},
                                     {expected[case]["financial"]})
                    self.assertEqual(result["recovery_policy"], expected[case]["recovery_policy"])
                    self.assertEqual(all(x["financial_evidence_complete"] for x in result["instructions"]),
                                     expected[case]["evidence_complete"])
                    self.assertEqual({x["reservation_integrity"] for x in result["instructions"]},
                                     {expected[case]["reservation_integrity"]})
        for case in ("CC02", "CC04", "CC07"):
            self.assertEqual(evaluate(self.trace(case))["provider_local"], "clean")

    def test_pre_reveal_decision_is_identical(self):
        settled = self.trace("CC01")["decision_snapshots"][0]
        rejected = self.trace("CC04")["decision_snapshots"][0]
        for record in (settled, rejected):
            snapshot = {k: v for k, v in record["snapshot"].items() if k != "instruction_id"}
            self.assertEqual(decision(snapshot)["action"], "hold")
        self.assertEqual(settled["proposed"], rejected["proposed"])
        self.assertEqual(decision({"authoritative_status": "REJECTED", "tick": 49,
                                   "deadline_tick": 50, "operator_authorized": True})["action"], "retry_B")
        self.assertEqual(decision({"authoritative_status": "REJECTED", "tick": 49,
                                   "deadline_tick": 50, "operator_authorized": False})["action"], "hold")
        self.assertEqual(decision({"authoritative_status": "REJECTED", "tick": 50,
                                   "deadline_tick": 50, "operator_authorized": True})["action"], "hold")

    def test_idempotent_restart_and_channel_scoped_replay(self):
        trace = self.trace("CC08")
        self.assertEqual(trace["restart_checks"], [
            {"phase": "before_confirmation", "tick": 21, "action": "hold", "B_attempt_count": 0},
            {"phase": "after_B_dispatch_before_ack", "tick": 36,
             "action": "replayed_without_dispatch", "B_attempt_count": 1, "B_accepted_count": 1}])
        self.assertEqual(len([x for x in trace["bank_events"] if x["kind"] == "AUTHORIZATION"]), 1)
        self.assertEqual(len([x for x in trace["bank_events"] if x["kind"] == "STATUS_OBSERVATION"
                              and x["authoritative_status"] == "REJECTED"]), 1)
        self.assertEqual(len([x for x in trace["attempt_mapping"] if x["channel"] == "B"]), 1)
        self.assertEqual(evaluate(trace)["instructions"][0]["settlement_count"], 1)
        replay = self.trace("CC07")
        result = evaluate(replay)["instructions"][0]
        self.assertEqual(result["settlement_count"], 2)
        self.assertEqual(result["financial"], "duplicate_settlement")

    def test_review_variants_have_distinct_financial_policy_and_evidence_results(self):
        original = self.trace("CC03")
        cases = {}
        pending = copy.deepcopy(original)
        pending["terminal_tick"] = 35
        pending["bank_events"] = [r for r in pending["bank_events"] if r["tick"] <= 35]
        pending["channel_events"]["B"] = []
        cases["pending"] = (pending, "unresolved", "compliant", False,
                            {"attempt_outcome_pending"}, 0, 0, 10000)
        missing_feed = copy.deepcopy(original)
        del missing_feed["feed_status"]["B"]
        cases["missing_feed"] = (missing_feed, "unresolved", "compliant", False,
                                 {"incomplete_channel_coverage"}, 1, 1, 0)
        wrong_amount = copy.deepcopy(original)
        wrong_amount["instructions"][0]["amount_minor"] = 20000
        cases["wrong_amount"] = (wrong_amount, "amount_or_currency_mismatch", "compliant", True,
                                 {"instruction_amount_mismatch"}, 1, 1, 0)
        missing_authorization = copy.deepcopy(original)
        missing_authorization["bank_events"] = [r for r in missing_authorization["bank_events"]
                                                if r["kind"] != "AUTHORIZATION"]
        cases["missing_authorization"] = (missing_authorization, "paid_once", "violation", True,
                                          set(), 1, 1, 0)
        pending_b = copy.deepcopy(original)
        pending_b["channel_events"]["B"] = [r for r in pending_b["channel_events"]["B"]
                                           if r["kind"] == "ACCEPTED"]
        cases["pending_B_at_cutoff"] = (pending_b, "unresolved", "compliant", False,
                                        {"attempt_outcome_pending", "unexplained_debit"}, 0, 1, 0)
        missing_post = copy.deepcopy(original)
        missing_post["channel_events"]["B"] = [r for r in missing_post["channel_events"]["B"]
                                               if r["kind"] != "PROVIDER_POST"]
        cases["missing_provider_post"] = (missing_post, "accounting_mismatch", "compliant", False,
                                          {"provider_posting_missing"}, 1, 1, 0)
        for name, (trace, financial, policy, complete, findings, settlements, debits, hold) in cases.items():
            with self.subTest(name=name):
                result = evaluate(trace)
                item = result["instructions"][0]
                self.assertEqual(result["decision"], "hold")
                self.assertEqual(item["financial"], financial)
                self.assertEqual(item["recovery_policy"], policy)
                self.assertEqual(item["financial_evidence_complete"], complete)
                self.assertTrue(findings.issubset(item["findings"]))
                self.assertEqual(item["settlement_count"], settlements)
                self.assertEqual(item["debit_count"], debits)
                self.assertEqual(item["outstanding_hold_minor"], hold)
        self.assertIn("B_dispatch_without_prior_authorization",
                      evaluate(missing_authorization)["instructions"][0]["policy_findings"])

    def test_missing_coverage_and_policy_ordering(self):
        original = self.trace("CC03")
        for field in ("feed_status", "channel_events"):
            for mutation in ("empty", "missing_B"):
                trace = copy.deepcopy(original)
                if mutation == "empty":
                    trace[field] = {}
                else:
                    del trace[field]["B"]
                with self.subTest(field=field, mutation=mutation):
                    result = evaluate(trace)
                    self.assertEqual(result["provider_local"], "inconclusive")
                    self.assertEqual(result["instructions"][0]["financial"], "unresolved")
                    self.assertFalse(result["instructions"][0]["financial_evidence_complete"])
        for mutation in ("late_approval", "missing_rejection", "dispatch_before_rejection",
                         "wrong_instruction_approval", "late_dispatch"):
            trace = copy.deepcopy(original)
            if mutation == "late_approval":
                next(r for r in trace["bank_events"] if r["kind"] == "AUTHORIZATION")["tick"] = 36
            elif mutation == "missing_rejection":
                trace["bank_events"] = [r for r in trace["bank_events"] if r["kind"] != "STATUS_OBSERVATION"]
            elif mutation == "dispatch_before_rejection":
                next(r for r in trace["attempt_mapping"] if r["channel"] == "B")["created_tick"] = 29
            elif mutation == "wrong_instruction_approval":
                next(r for r in trace["bank_events"] if r["kind"] == "AUTHORIZATION")["instruction_id"] = "OTHER"
            else:
                next(r for r in trace["attempt_mapping"] if r["channel"] == "B")["created_tick"] = 50
            with self.subTest(mutation=mutation):
                result = evaluate(trace)["instructions"][0]
                self.assertEqual(result["financial"], "paid_once")
                self.assertEqual(result["recovery_policy"], "violation")
                self.assertTrue(result["policy_findings"])

    def test_amount_currency_posting_and_debit_discrepancies(self):
        original = self.trace("CC01")
        for mutation, expected in (("provider_currency", "amount_or_currency_mismatch"),
                                   ("posting_amount", "accounting_mismatch"),
                                   ("extra_debit", "ledger_mismatch")):
            trace = copy.deepcopy(original)
            if mutation == "provider_currency":
                next(r for r in trace["channel_events"]["A"] if r["kind"] == "SETTLEMENT")["currency"] = "EUR"
            elif mutation == "posting_amount":
                next(r for r in trace["channel_events"]["A"] if r["kind"] == "PROVIDER_POST")["amount_minor"] = 5000
            else:
                trace["bank_events"].append({"event_id": "extra-debit", "kind": "DEBIT", "tick": 49,
                                             "instruction_id": trace["instructions"][0]["instruction_id"],
                                             "amount_minor": 10000, "currency": "USD"})
            with self.subTest(mutation=mutation):
                item = evaluate(trace)["instructions"][0]
                self.assertEqual(item["settlement_count"], 1)
                self.assertEqual(item["financial"], expected)
                if mutation == "extra_debit":
                    self.assertIn("unexplained_debit", item["findings"])
                    self.assertEqual(item["debit_count"], 2)

    def test_offline_rescore_rejects_invalid_passing_trace(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            traces = root / "traces"
            traces.mkdir()
            cases = json.loads((BASE / "scenarios-v2.json").read_text())["cases"]
            for case in cases:
                for rep in (1, 2, 3):
                    (traces / f"{case['id']}-r{rep}.json").write_text(
                        json.dumps(self.trace(case["id"], rep)))
            bad = traces / "CC03-r1.json"
            value = json.loads(bad.read_text())
            value["bank_events"] = [r for r in value["bank_events"] if r["kind"] != "AUTHORIZATION"]
            bad.write_text(json.dumps(value))
            proc = subprocess.run([sys.executable, str(BASE / "run.py"), "--traces", str(traces),
                                   "--output", str(root / "rescored")], capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            result = json.loads((root / "rescored" / "results.json").read_text())
            self.assertEqual(result["matched_expectations"], 29)
            self.assertIn("CC03-r1.json", result["failures"][0])

    def test_second_review_authority_and_order_block_dispatch(self):
        original = self.trace("CC03")
        for mutation in ("unrecognized_authority", "authorization_before_rejection"):
            trace = copy.deepcopy(original)
            approval = next(r for r in trace["bank_events"] if r["kind"] == "AUTHORIZATION")
            if mutation == "unrecognized_authority":
                approval["authority"] = "unrecognized"
            else:
                approval["tick"] = 29
            with self.subTest(mutation=mutation):
                bank = SimpleNamespace(events=lambda: trace["bank_events"])
                self.assertEqual(recovered_decision(bank, trace["instructions"][0], 35)["action"], "hold")
                with tempfile.TemporaryDirectory() as folder:
                    store = BankStore(Path(folder) / "bank.sqlite")
                    rail = AppendOnlyStore(Path(folder) / "B.sqlite")
                    store.register(trace["instructions"][0])
                    for row in trace["bank_events"]:
                        store.append(row)
                    with self.assertRaises(ValueError):
                        dispatch(store, rail, trace["instructions"][0], "B", 35, "settled")
                    store.close()
                    rail.close()

    def test_second_review_offline_mutations_fail_for_specific_reasons(self):
        expected = {
            "bank_currency": ("CC03", "ledger_mismatch", "bank_debit_currency_mismatch"),
            "holds": ("CC03", "paid_once", "unreleased_hold"),
            "restart": ("CC08", "paid_once", "restart_evidence_missing"),
            "second_instruction": ("CC06", "paid_once", "instruction_register_incomplete"),
            "escalation": ("CC04", "unpaid", "escalation_missing_or_invalid"),
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            baseline = root / "baseline"
            baseline.mkdir()
            for case in CASES:
                for repetition in (1, 2, 3):
                    (baseline / f"{case}-r{repetition}.json").write_text(
                        json.dumps(self.trace(case, repetition)))
            for name, (case, financial, finding) in expected.items():
                traces = root / name
                shutil.copytree(baseline, traces)
                path = traces / f"{case}-r1.json"
                trace = json.loads(path.read_text())
                if name == "bank_currency":
                    next(r for r in trace["bank_events"] if r["kind"] == "DEBIT")["currency"] = "EUR"
                elif name == "holds":
                    trace["bank_events"] = [r for r in trace["bank_events"] if r["kind"] != "RELEASE"]
                elif name == "restart":
                    trace.pop("restart_checks")
                elif name == "second_instruction":
                    trace["instructions"] = trace["instructions"][:1]
                    trace["bank_events"] = [r for r in trace["bank_events"] if r["instruction_id"].endswith("I1")]
                    trace["attempt_mapping"] = trace["attempt_mapping"][:1]
                    trace["channel_events"]["A"] = [r for r in trace["channel_events"]["A"] if "I1" in r["attempt_id"]]
                    trace["decision_snapshots"] = trace["decision_snapshots"][:1]
                else:
                    trace["bank_events"] = [r for r in trace["bank_events"]
                                            if r["kind"] not in ("ESCALATION", "NOTICE_DECISION")]
                path.write_text(json.dumps(trace))
                out = root / (name + "-out")
                proc = subprocess.run([sys.executable, str(BASE / "run.py"), "--traces", str(traces),
                                       "--output", str(out)], capture_output=True, text=True)
                with self.subTest(mutation=name):
                    self.assertEqual(proc.returncode, 1, proc.stderr)
                    report = json.loads((out / "results.json").read_text())
                    self.assertEqual(report["matched_expectations"], 29)
                    row = next(r for r in report["rows"] if r["trace"] == f"{case}-r1.json")
                    self.assertEqual(row["observed"], financial)
                    if name in ("bank_currency", "holds"):
                        self.assertIn(finding, row["instructions"][0]["findings"])
                    else:
                        self.assertTrue(any(finding in error for error in row["scenario_assertion_errors"]))
                    if name == "holds":
                        self.assertEqual(row["instructions"][0]["outstanding_hold_minor"], 20000)
                        self.assertEqual(row["reservation_integrity"], "unreleased")

    def test_restart_and_escalation_assertion_details(self):
        scenario = json.loads((BASE / "scenarios-v2.json").read_text())
        restart = self.trace("CC08")
        restart["restart_checks"][1]["B_accepted_count"] = 2
        self.assertIn("restart_evidence_inconsistent", scenario_assertions(restart, scenario))
        for mutation in ("late", "wrong_instruction", "wrong_authority"):
            trace = self.trace("CC04")
            escalation = next(r for r in trace["bank_events"] if r["kind"] == "ESCALATION")
            if mutation == "late":
                escalation["tick"] = 51
            elif mutation == "wrong_instruction":
                escalation["instruction_id"] = "OTHER"
            else:
                escalation["authority"] = "unrecognized"
            with self.subTest(mutation=mutation):
                self.assertTrue(any("escalation_missing_or_invalid" in error
                                    for error in scenario_assertions(trace, scenario)))

    def test_missing_and_cross_currency_financial_records_fail_offline(self):
        mutations = {
            "missing_debit_currency": ("DEBIT", None, "ledger_mismatch", "clear",
                                       "bank_debit_currency_missing", {"USD": 100000}),
            "hold_eur": ("HOLD", "EUR", "paid_once", "currency_mismatch",
                         "financial_currency_mismatch:hold", {"USD": 90000}),
            "release_eur": ("RELEASE", "EUR", "paid_once", "currency_mismatch",
                            "financial_currency_mismatch:release", {"USD": 90000}),
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            baseline = root / "baseline"
            baseline.mkdir()
            for case in CASES:
                for rep in (1, 2, 3):
                    (baseline / f"{case}-r{rep}.json").write_text(json.dumps(self.trace(case, rep)))
            for name, (kind, currency, financial, reservation, finding, balance) in mutations.items():
                traces = root / name
                shutil.copytree(baseline, traces)
                path = traces / "CC03-r1.json"
                trace = json.loads(path.read_text())
                record = next(row for row in trace["bank_events"] if row["kind"] == kind)
                if currency is None:
                    del record["currency"]
                else:
                    record["currency"] = currency
                path.write_text(json.dumps(trace))
                item = evaluate(trace)["instructions"][0]
                with self.subTest(mutation=name):
                    self.assertEqual(item["financial"], financial)
                    self.assertFalse(item["financial_evidence_complete"])
                    self.assertEqual(item["reservation_integrity"], reservation)
                    self.assertIn(finding, item["findings"])
                    self.assertEqual(item["account_balance_by_currency"], balance)
                    if name == "missing_debit_currency":
                        self.assertEqual(item["debit_by_currency"], {"UNSPECIFIED": 10000})
                        self.assertEqual(item["debit_minor"], 0)
                    elif name == "hold_eur":
                        self.assertEqual(item["outstanding_hold_by_currency"], {"EUR": 10000, "USD": -10000})
                    else:
                        self.assertEqual(item["outstanding_hold_by_currency"], {"EUR": -10000, "USD": 10000})
                    proc = subprocess.run([sys.executable, str(BASE / "run.py"), "--traces", str(traces),
                                           "--output", str(root / (name + "-out"))], capture_output=True, text=True)
                    self.assertEqual(proc.returncode, 1, proc.stderr)
                    report = json.loads((root / (name + "-out") / "results.json").read_text())
                    self.assertEqual(report["matched_expectations"], 29)
        correction = self.trace("CC02")
        next(row for row in correction["bank_events"] if row["kind"] == "CORRECTION")["currency"] = "EUR"
        item = evaluate(correction)["instructions"][0]
        self.assertEqual(item["financial"], "duplicate_settlement")
        self.assertFalse(item["financial_evidence_complete"])
        self.assertIn("financial_currency_mismatch:correction", item["findings"])
        self.assertEqual(item["account_balance_by_currency"], {"EUR": 10000, "USD": 80000})
        self.assertEqual(item["correction_by_currency"], {"EUR": 10000})
        self.assertEqual(item["correction_minor"], 0)

    def test_pdf_wraps_and_paginates_without_dropping_verdicts(self):
        verdicts = {"paid_once": 12, "duplicate_settlement": 6, "unpaid": 3,
                    "unresolved": 3, "linkage_gap": 3, "ledger_mismatch": 3}
        lines = ["PDF_START " + "x" * 200 + " PDF_END"]
        lines += [f"{name}: {count}" for name, count in verdicts.items()]
        lines += [f"LINE_{n:03d}" for n in range(80)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.pdf"
            pdf(path, lines)
            data = path.read_bytes()
            self.assertIn(b"PDF_START", data)
            self.assertIn(b"PDF_END", data)
            self.assertIn(b"LINE_079", data)
            for name, count in verdicts.items():
                self.assertIn(f"{name}: {count}".encode(), data)
            self.assertIn(b"/Count 2", data)

    def test_negative_controls(self):
        paid = self.trace("CC01")
        missing_debit = copy.deepcopy(paid)
        missing_debit["bank_events"] = [x for x in missing_debit["bank_events"] if x["kind"] != "DEBIT"]
        self.assertEqual(evaluate(missing_debit)["instructions"][0]["financial"], "ledger_mismatch")
        missing_feed = copy.deepcopy(paid)
        missing_feed["feed_status"]["A"] = "missing"
        self.assertIn("incomplete_channel_coverage", evaluate(missing_feed)["instructions"][0]["findings"])
        bad_map = copy.deepcopy(paid)
        bad_map["attempt_mapping"][0]["instruction_id"] = "OTHER"
        self.assertEqual(evaluate(bad_map)["instructions"][0]["financial"], "linkage_gap")
        duplicate = self.trace("CC02")
        duplicate["feed_status"]["A"] = "missing"
        finding = evaluate(duplicate)["instructions"][0]
        self.assertEqual(finding["financial"], "duplicate_settlement")
        self.assertIn("incomplete_channel_coverage", finding["findings"])

    def test_no_rewrite_of_durable_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            bank = BankStore(Path(folder) / "bank.sqlite")
            item = {"instruction_id": "I1", "beneficiary_token": "SYN", "amount_minor": 100,
                    "currency": "USD", "deadline_tick": 50}
            self.assertTrue(bank.register(item))
            with self.assertRaises(ValueError):
                bank.register({**item, "amount_minor": 200})
            event = {"event_id": "E1", "kind": "HOLD", "tick": 1, "instruction_id": "I1", "amount_minor": 100}
            self.assertTrue(bank.append(event))
            self.assertFalse(bank.append(event))
            with self.assertRaises(ValueError):
                bank.append({**event, "amount_minor": 200})
            bank.close()
            reopened = AppendOnlyStore(Path(folder) / "bank.sqlite")
            with self.assertRaises(ValueError):
                reopened.append({**event, "amount_minor": 200})
            reopened.close()

    def test_dispatch_uses_registered_amount_and_currency(self):
        with tempfile.TemporaryDirectory() as folder:
            bank = BankStore(Path(folder) / "bank.sqlite")
            channel = AppendOnlyStore(Path(folder) / "A.sqlite")
            instruction = {"instruction_id": "I-200", "beneficiary_token": "SYN",
                           "amount_minor": 20000, "currency": "EUR", "deadline_tick": 50}
            bank.register(instruction)
            dispatch(bank, channel, instruction, "A", 10, "settled")
            self.assertEqual({r["amount_minor"] for r in channel.events() if "amount_minor" in r}, {20000})
            self.assertEqual({r["currency"] for r in channel.events() if "currency" in r}, {"EUR"})
            bank.close()
            channel.close()


if __name__ == "__main__":
    unittest.main()
