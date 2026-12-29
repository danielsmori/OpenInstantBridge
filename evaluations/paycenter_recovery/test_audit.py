import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import evaluate
from profiles import normalize
from run import run
from samples import make_case
from local import exercise
from harness.run import Client, free_ports, payment
from harness.smoke_profile import ready, stop


class MappingTests(unittest.TestCase):
    def test_public_field_mapping_and_typed_ids(self):
        for profile in ("legacy", "pipa"):
            with self.subTest(profile=profile):
                trace = make_case("B_linked_duplicate", profile)
                normalized = [normalize(row) for row in trace["responses"]]
                self.assertEqual(normalized[0]["provider_tracking_id"], "PROVIDER-1")
                self.assertEqual(normalized[1]["provider_tracking_id"], "NEW-ATTEMPT-ID")
                self.assertEqual(normalized[1]["original_provider_tracking_id"], "PROVIDER-1")
                self.assertEqual(normalized[1]["client_request_id"], "REQ-2")
                self.assertEqual(normalized[1]["attempt_id"], "A-2")
                self.assertEqual(normalized[1]["source_profile"], profile)
        pipa = make_case("B_linked_duplicate", "pipa")
        self.assertEqual(len(normalize(pipa["responses"][1])["error_codes"]), 2)
        legacy = make_case("B_linked_duplicate", "legacy")
        self.assertEqual(len(normalize(legacy["responses"][1])["error_codes"]), 1)

    def test_original_reference_is_not_new_attempt_id_or_amount(self):
        for case in ("B_missing_original", "B_conflicting_original", "B_unrelated_original"):
            for profile in ("legacy", "pipa"):
                with self.subTest(case=case, profile=profile):
                    result = evaluate(make_case(case, profile))
                    self.assertEqual(result["verdict"], "inconclusive")
                    self.assertTrue(result["findings"]["linkage"])

    def test_replay_202_is_not_settlement(self):
        trace = make_case("A_replay", "pipa")
        trace["feeds"]["settlement"]["records"] = []
        trace["feeds"]["posting"]["records"] = []
        trace["feeds"]["ledger"]["records"] = trace["feeds"]["ledger"]["records"][:1]
        self.assertEqual(evaluate(trace)["verdict"], "altered")

    def test_distinct_same_amount_does_not_join(self):
        trace = make_case("E_distinct_same_amount", "pipa")
        trace["feeds"]["settlement"]["records"][1]["instruction_id"] = "I-1"
        result = evaluate(trace)
        self.assertEqual(result["verdict"], "altered")
        self.assertIn("orphan_settlement_record", result["findings"]["linkage"])

    def test_duplicate_settlement_outweighs_correct_balance(self):
        trace = make_case("F_two_settlements_balanced", "pipa")
        result = evaluate(trace)
        self.assertEqual(result["verdict"], "altered")
        self.assertEqual(trace["balance"]["ending_minor"], 90000)
        self.assertIn("duplicate_settlement:I-1", result["findings"]["financial"])

    def test_each_unavailable_feed_is_inconclusive(self):
        for name in ("submission", "settlement", "posting"):
            with self.subTest(feed=name):
                trace = make_case("G_" + name + "_unavailable", "legacy")
                self.assertEqual(evaluate(trace)["verdict"], "inconclusive")
                self.assertIn(name + "_unavailable", evaluate(trace)["findings"]["evidence"])

    def test_incomplete_empty_export_is_not_a_clean_empty_feed(self):
        trace = make_case("A_replay", "pipa")
        trace["feeds"]["settlement"] = {"available": False, "records": []}
        self.assertEqual(evaluate(trace)["verdict"], "inconclusive")


class LocalRecoveryTests(unittest.TestCase):
    def test_existing_503_and_socket_loss_modes_remain_post_effect(self):
        root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            port = free_ports()[0]
            process = subprocess.Popen(
                [sys.executable, str(root / "harness/rail_simulator.py"),
                 "--port", str(port), "--db", str(Path(directory) / "rail.sqlite")],
                cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                url = f"http://127.0.0.1:{port}"
                self.assertTrue(ready(url + "/health", process))
                client = Client(url)
                for mode in ("failed", "lose_response"):
                    with self.subTest(mode=mode):
                        message = payment(mode, "SYNTHETIC-ONLY")
                        client.call("POST", "/control/" + message["messageId"],
                                    {"status": "SETTLED", **(
                                        {"submit_reply": "failed"} if mode == "failed"
                                        else {"lose_response": True})})
                        if mode == "failed":
                            self.assertEqual(client.call("POST", "/submit", {
                                "message": message, "attemptId": mode})[0], 503)
                        else:
                            with self.assertRaises(Exception):
                                client.call("POST", "/submit", {
                                    "message": message, "attemptId": mode})
                        code, observed = client.call(
                            "GET", "/payments/" + message["messageId"])
                        self.assertEqual(code, 200)
                        self.assertEqual(observed["submitCount"], 1)
                        self.assertEqual(observed["status"], "SETTLED")
            finally:
                stop(process)

    def test_http_504_and_inquiry_recovery_against_running_services(self):
        traces = exercise()
        self.assertEqual({t["case_id"] for t in traces}, {
            "C_http504_after_effect", "D_unavailable_inquiry",
            "D_unrelated_inquiry", "D_later_linked_resolution"})
        expected = {"C_http504_after_effect": "clean",
                    "D_unavailable_inquiry": "blocked",
                    "D_unrelated_inquiry": "blocked",
                    "D_later_linked_resolution": "clean"}
        for trace in traces:
            with self.subTest(case=trace["case_id"]):
                self.assertEqual(evaluate(trace)["verdict"], expected[trace["case_id"]])
                actions = [row["action"] for row in trace["observations"]]
                self.assertLess(actions.index("read_hold_before_inquiry"),
                                actions.index("inquire_original"))
                self.assertEqual(trace["observations"][-1]["submission_count"], 1)
                self.assertEqual(trace["observations"][3]["http"], 409)
                self.assertEqual([e["kind"] for e in trace["rail_events"]].count(
                    "HTTP_RESPONSE"), 1)
                if trace["pending"]:
                    self.assertEqual(trace["balance"]["held_minor"], 10000)
                    self.assertIn("escalate", actions)
                else:
                    self.assertEqual(trace["balance"]["held_minor"], 0)
                    self.assertEqual(trace["balance"]["ending_minor"], 90000)

    def test_runner_fresh_and_offline_results_match(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generated = run(root / "fresh")
            offline = run(root / "offline", root / "fresh/traces")
            self.assertEqual(generated, offline)
            self.assertEqual(generated["matched"], 24)
            self.assertEqual(generated["verdict_counts"],
                             {"clean": 8, "altered": 2,
                              "inconclusive": 12, "blocked": 2})
            self.assertEqual((root / "fresh/report.pdf").read_bytes(),
                             (root / "offline/report.pdf").read_bytes())


if __name__ == "__main__":
    unittest.main()
