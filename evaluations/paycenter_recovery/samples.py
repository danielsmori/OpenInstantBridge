"""Deterministic invented payment records for response-shape and evidence tests."""
from copy import deepcopy

from profiles import make_raw


def _event(kind, instruction, attempt, index=1):
    return {"event_id": f"{kind}-{instruction}-{index}", "instruction_id": instruction,
            "attempt_id": attempt, "amount_minor": 10000, "currency": "USD",
            **({"kind": kind} if kind in ("HOLD", "DEBIT", "RELEASE") else {})}


def make_case(case_id, profile):
    if profile not in ("legacy", "pipa"):
        raise ValueError(profile)
    first = {"id": "I-1", "amount_minor": 10000, "currency": "USD"}
    trace = {
        "case_id": case_id, "source": "invented-synthetic-example",
        "instructions": [first],
        "attempts": [{"id": "A-1", "instruction_id": "I-1", "client_request_id": "REQ-1"}],
        "responses": [], "feeds": {
            "submission": {"available": True, "records": [_event("submission", "I-1", "A-1")]},
            "settlement": {"available": True, "records": [_event("settlement", "I-1", "A-1")]},
            "posting": {"available": True, "records": [_event("posting", "I-1", "A-1")]},
            "ledger": {"available": True, "records": [
                _event("HOLD", "I-1", "A-1"), _event("DEBIT", "I-1", "A-1")]},
        },
        "pending": False, "policy": {},
        "balance": {"starting_minor": 100000, "ending_minor": 90000,
                    "held_minor": 0, "currency": "USD",
                    "source": "synthetic-ledger-snapshot"},
    }

    def response(instruction, attempt, client, kind, provider=None, status=None,
                 original=None, errors=(), observed_at="2026-12-29T00:00:00Z", http=202):
        return {"profile": profile, "instruction_id": instruction, "attempt_id": attempt,
                "client_request_id": client, "response_kind": kind, "http_status": http,
                "observed_at": observed_at,
                "raw": make_raw(profile, provider, status, original, errors)}

    trace["responses"].append(response("I-1", "A-1", "REQ-1", "accepted",
                                       provider="PROVIDER-1", status="Pending"))
    if case_id == "A_replay":
        trace["responses"].append(deepcopy(trace["responses"][0]))
        trace["responses"][1]["observed_at"] = "2026-12-29T00:01:00Z"
    if case_id.startswith("B_"):
        trace["attempts"].append({"id": "A-2", "instruction_id": "I-1",
                                  "client_request_id": "REQ-2"})
        original = "PROVIDER-1"
        if case_id == "B_missing_original":
            original = None
        elif case_id == "B_unrelated_original":
            original = "PROVIDER-OTHER"
        codes = ("example-code-1", "example-code-2") if profile == "pipa" else ("example-code-1",)
        trace["responses"].append(response("I-1", "A-2", "REQ-2", "duplicate_error",
                                           provider="NEW-ATTEMPT-ID", original=original,
                                           errors=codes, http=409))
        if case_id == "B_conflicting_original":
            trace["responses"].append(response("I-1", "A-2", "REQ-2", "duplicate_error",
                                               original="PROVIDER-OTHER", errors=codes,
                                               observed_at="2026-12-29T00:02:00Z", http=409))
        if case_id != "B_linked_duplicate":
            trace["pending"] = True
            trace["policy"] = {"replacement_blocked": True, "escalated": True}
            trace["feeds"]["settlement"]["records"] = []
            trace["feeds"]["posting"]["records"] = []
            trace["feeds"]["ledger"]["records"] = [_event("HOLD", "I-1", "A-1")]
            trace["balance"]["ending_minor"] = 100000
            trace["balance"]["held_minor"] = 10000
    if case_id == "E_distinct_same_amount":
        trace["instructions"].append({"id": "I-2", "amount_minor": 10000, "currency": "USD"})
        trace["attempts"].append({"id": "A-2", "instruction_id": "I-2",
                                  "client_request_id": "REQ-2"})
        trace["responses"].append(response("I-2", "A-2", "REQ-2", "accepted",
                                           provider="PROVIDER-2", status="Pending"))
        for name, kind in (("submission", "submission"), ("settlement", "settlement"),
                           ("posting", "posting")):
            trace["feeds"][name]["records"].append(_event(kind, "I-2", "A-2"))
        trace["feeds"]["ledger"]["records"] += [
            _event("HOLD", "I-2", "A-2"), _event("DEBIT", "I-2", "A-2")]
        trace["balance"]["ending_minor"] = 80000
    if case_id == "F_two_settlements_balanced":
        trace["responses"].append(deepcopy(trace["responses"][0]))
        trace["responses"][1]["observed_at"] = "2026-12-29T00:01:00Z"
        trace["feeds"]["settlement"]["records"].append(_event("settlement", "I-1", "A-1", 2))
        # The deliberately misleading snapshot still shows only one debit.
    for name in ("submission", "settlement", "posting"):
        if case_id == "G_" + name + "_unavailable":
            trace["feeds"][name] = {"available": False, "records": None,
                                    "reason": "inaccessible_synthetic_export"}
    return trace
