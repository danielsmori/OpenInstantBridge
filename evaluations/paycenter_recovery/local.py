"""Drive the real local reference target and separate SQLite rail simulator."""
import hashlib
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness.run import Client, OpenFedNowDriver, free_ports, payment  # noqa: E402
from harness.smoke_profile import ready, stop  # noqa: E402


def _event(kind, index, amount, source, ledger=False):
    return {"event_id": f"{kind}-{index}", "instruction_id": "I-1",
            "attempt_id": "A-1", "amount_minor": amount, "currency": "USD",
            "source_observation": source,
            "account_id": "ACCOUNT-1", "operation_id": "OP-1",
            **({"kind": kind} if ledger else {})}


def _as_trace(case_id, steps, account, effects, rail_events, pending,
              message, operation, initial_balance):
    minor = Decimal(message["interbankSettlementAmount"]) * 100
    if minor != minor.to_integral_value():
        raise AssertionError("synthetic request amount is not exact cents")
    amount = int(minor)
    if (message["interbankSettlementCurrency"] != "USD"
            or account["accountId"] != message["debtorAccountNumber"]
            or any(e["operationId"] != operation
                   or e["accountId"] != account["accountId"] for e in effects)
            or any(row["messageId"] != message["messageId"] for row in rail_events)):
        raise AssertionError("local account, operation, currency or message link differs")
    matching = [row for row in rail_events if row["kind"] == "REMOTE_EFFECT"]
    posts = [row for row in effects if row["effectType"] == "POST"]
    holds = [row for row in effects if row["effectType"] == "HOLD"]
    releases = [row for row in effects if row["effectType"] == "RELEASE"]
    trace = {
        "case_id": case_id, "source": "running-local-synthetic-services",
        "instructions": [{"id": "I-1", "amount_minor": amount, "currency": "USD",
                          "account_id": "ACCOUNT-1", "operation_id": "OP-1"}],
        "attempts": [{"id": "A-1", "instruction_id": "I-1",
                      "client_request_id": "REQ-1"}],
        "responses": [],
        "feeds": {
            "submission": {"available": True, "records": [
                _event("submission", i, amount, "request_plus_remote_effect")
                for i, row in enumerate(matching, 1)]},
            "settlement": {"available": True, "records": [
                _event("settlement", i, amount, "request_plus_remote_effect")
                for i, row in enumerate(matching, 1)
                if row["status"] == "SETTLED"]},
            "posting": {"available": True, "records": [
                _event("posting", i, row["amountMinor"], "local_post_effect")
                for i, row in enumerate(posts, 1)]},
            "ledger": {"available": True, "records":
                [_event("HOLD", i, row["amountMinor"], "local_hold_effect", True)
                 for i, row in enumerate(holds, 1)]
                + [_event("DEBIT", i, row["amountMinor"], "local_post_effect", True)
                   for i, row in enumerate(posts, 1)]
                + [_event("RELEASE", i, row["amountMinor"], "local_release_effect", True)
                   for i, row in enumerate(releases, 1)]},
        },
        "pending": pending,
        "balance": {"starting_minor": initial_balance, "ending_minor": account["ledgerMinor"],
                    "held_minor": account["heldMinor"], "currency": "USD",
                    "account_id": "ACCOUNT-1", "operation_id": "OP-1",
                    "source": "local-reference-target"},
        "observations": steps,
        "rail_events": [{"event_id": row["id"], "message_id": "MSG-1",
                         "kind": row["kind"], "status": row["status"]}
                        for row in rail_events],
    }
    return trace


def exercise():
    """Run C and D; return deterministic ID-sanitized traces from actual services."""
    traces = []
    with tempfile.TemporaryDirectory(prefix="payment-audit-") as temp:
        state = Path(temp)
        rail_port, target_port = free_ports(2)
        rail_url = f"http://127.0.0.1:{rail_port}"
        target_url = f"http://127.0.0.1:{target_port}"
        processes = []
        try:
            with (state / "rail.log").open("wb") as log:
                rail_process = subprocess.Popen(
                    [sys.executable, str(ROOT / "harness/rail_simulator.py"),
                     "--port", str(rail_port), "--db", str(state / "rail.sqlite")],
                    cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
                processes.append(rail_process)
                if not ready(rail_url + "/health", rail_process):
                    raise RuntimeError("synthetic rail did not become ready")
            with (state / "target.log").open("wb") as log:
                target_process = subprocess.Popen(
                    [sys.executable, str(ROOT / "harness/reference_target.py"),
                     "--port", str(target_port), "--db", str(state / "target.sqlite"),
                     "--rail-url", rail_url], cwd=ROOT, stdout=log,
                    stderr=subprocess.STDOUT)
                processes.append(target_process)
                if not ready(target_url + "/health", target_process):
                    raise RuntimeError("local reference target did not become ready")
            rail = Client(rail_url)
            driver = OpenFedNowDriver(Client(target_url, "admin", "changeme"))
            # Exercise the literal status independently; the payment cases below
            # exercise the same fault through the actual reference target.
            probe = payment("literal-504-probe", "PROBE-ONLY")
            rail.call("POST", "/control/" + probe["messageId"],
                      {"status": "SETTLED", "submit_reply": "gateway_timeout"})
            probe_code, _ = rail.call("POST", "/submit",
                                       {"message": probe, "attemptId": "PROBE-ATTEMPT"})
            probe_lookup_code, probe_remote = rail.call(
                "GET", "/payments/" + probe["messageId"])
            if (probe_code != 504 or probe_lookup_code != 200
                    or probe_remote["submitCount"] != 1):
                raise AssertionError("literal post-effect 504 fault not reproduced")
            for name, inquiry_fault in (
                    ("C_http504_after_effect", None),
                    ("D_unavailable_inquiry", "failed"),
                    ("D_unrelated_inquiry", "uncorrelated"),
                    ("D_later_linked_resolution", "failed")):
                account_id = "A-" + hashlib.sha256(name.encode()).hexdigest()[:12]
                code, seeded = driver.seed(account_id, 100000)
                if code != 200:
                    raise AssertionError("synthetic account seed failed")
                initial_balance = seeded["ledgerMinor"]
                message = payment(name, account_id)
                rail.call("POST", "/control/" + message["messageId"],
                          {"status": "SETTLED", "submit_reply": "gateway_timeout",
                           **({"inquiry_reply": inquiry_fault} if inquiry_fault else {})})
                code, initial = driver.submit(message)
                if code != 202 or initial["state"] != "OUTCOME_UNKNOWN":
                    raise AssertionError("HTTP 504 did not retain uncertain outcome")
                operation = initial["operationId"]
                steps = [{"action": "submit", "http": code, "state": initial["state"],
                          "operation_id": "OP-1", "attempt_id_present": bool(initial["attemptId"])}]
                _, held = driver.account(account_id)
                if held["ledgerMinor"] != 100000 or held["heldMinor"] != 10000:
                    raise AssertionError("hold was not preserved before inquiry")
                steps.append({"action": "read_hold_before_inquiry",
                              "ledger_minor": held["ledgerMinor"],
                              "held_minor": held["heldMinor"],
                              "account_id": "ACCOUNT-1", "operation_id": "OP-1"})
                code, repeat = driver.submit(message)
                if code != 200 or repeat["operationId"] != operation:
                    raise AssertionError("same request did not retrieve original operation")
                steps.append({"action": "repeat_same_request", "http": code,
                              "same_operation": repeat["operationId"] == operation,
                              "operation_id": "OP-1", "state": repeat["state"]})
                changed = dict(message, creditorAccountNumber="OTHER-RECEIVER")
                code, _ = driver.submit(changed)
                if code != 409:
                    raise AssertionError("changed destination was not blocked")
                steps.append({"action": "changed_destination_retry", "http": code,
                              "replacement_blocked": code == 409,
                              "operation_id": "OP-1"})
                code, inquiry = driver.inquiry_due(operation)
                if code != 200:
                    raise AssertionError("original-request inquiry failed to run")
                steps.append({"action": "inquire_original", "http": code,
                              "state": inquiry["state"],
                              "operation_id": "OP-1",
                              "linked_to_original": inquiry["operationId"] == operation})
                if name == "C_http504_after_effect" and inquiry["state"] != "SETTLED":
                    raise AssertionError("linked inquiry did not resolve original")
                if inquiry_fault == "failed" and inquiry["state"] != "OUTCOME_UNKNOWN":
                    raise AssertionError("failed inquiry fabricated finality")
                if inquiry_fault == "uncorrelated" and inquiry["state"] != "INVESTIGATION":
                    raise AssertionError("unrelated inquiry fabricated finality")
                if inquiry_fault:
                    steps.append({"action": "escalate", "decision": "manual_review",
                                  "operation_id": "OP-1"})
                if name == "D_later_linked_resolution":
                    rail.call("POST", "/control/" + message["messageId"],
                              {"status": "SETTLED"})
                    code, inquiry = driver.inquiry_due(operation)
                    if code != 200 or inquiry["state"] != "SETTLED":
                        raise AssertionError("later linked inquiry failed to resolve")
                    steps.append({"action": "later_linked_inquiry", "http": code,
                                  "state": inquiry["state"],
                                  "operation_id": "OP-1",
                                  "linked_to_original": inquiry["operationId"] == operation})
                elif inquiry_fault:
                    # Clear only the simulator's read fault for independent audit
                    # observation. Do not issue another target inquiry here.
                    rail.call("POST", "/control/" + message["messageId"],
                              {"status": "SETTLED"})
                _, account = driver.account(account_id)
                _, effects = driver.effects(operation)
                _, all_events = rail.call("GET", "/events")
                events = [row for row in all_events if row["messageId"] == message["messageId"]]
                _, remote = rail.call("GET", "/payments/" + message["messageId"])
                if remote["submitCount"] != 1:
                    raise AssertionError("local recovery resubmitted to rail")
                if (len(events) != 2 or events[0]["kind"] != "REMOTE_EFFECT"
                        or events[1]["kind"] != "HTTP_RESPONSE"
                        or events[1]["status"] != "504"
                        or events[0]["id"] >= events[1]["id"]):
                    raise AssertionError("ordered post-effect 504 not recorded")
                steps.append({"action": "read_independent_rail",
                              "submission_count": remote["submitCount"],
                              "status": remote["status"], "http_504_after_effect": True})
                pending = name in ("D_unavailable_inquiry", "D_unrelated_inquiry")
                traces.append(_as_trace(name, steps, account, effects, events, pending,
                                        message, operation, initial_balance))
        finally:
            for process in reversed(processes):
                stop(process)
    return traces
