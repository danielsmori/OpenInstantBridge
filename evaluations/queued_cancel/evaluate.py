"""Assess synthetic queued cancellation from observations, without scenario labels."""

def evaluate(trace):
    if trace.get("schema") != "queued-cancel-trace-v1" or trace.get("currency") != "USD":
        raise ValueError("unsupported trace")
    streams = {}
    findings = []
    for source in ("bank", "provider", "ledger"):
        seen = {}
        for event in trace["streams"][source]:
            if event.get("instruction_id") != "I" or event.get("attempt_id") not in ("A", "B"):
                raise ValueError("unknown instruction or attempt")
            key = event["event_id"]
            if key in seen and seen[key] != event:
                raise ValueError("conflicting duplicate event")
            seen[key] = event
        streams[source] = sorted(seen.values(), key=lambda e: (e["tick"], e["event_id"]))

    def rows(source, kind, attempt=None):
        return [e for e in streams[source] if e["kind"] == kind and
                (attempt is None or e["attempt_id"] == attempt)]

    register = rows("bank", "register", "A")
    if len(register) != 1 or any(register[0].get(k) != v for k, v in
                                  (("destination", "old"), ("amount_minor", 10000), ("currency", "USD"))):
        findings.append("invalid_register")
    dispatch = {a: rows("bank", "dispatch", a) for a in ("A", "B")}
    submit = {a: rows("provider", "submit", a) for a in ("A", "B")}
    attempts = {a: len(submit[a]) for a in ("A", "B")}
    if any(len(dispatch[a]) != attempts[a] for a in ("A", "B")) or attempts["A"] != 1:
        findings.append("dispatch_submission_mismatch")
    if dispatch["A"] and dispatch["A"][0].get("destination") != "old":
        findings.append("original_destination_changed")
    cancelled = [e for e in rows("provider", "cancel_result", "A")
                 if e.get("final") is True and e.get("result") == "CANCELLED"]
    inquiry = [e for e in rows("provider", "inquiry", "A") if e.get("complete") is True]
    approval = rows("bank", "approval", "B")
    original_settled = rows("provider", "settled", "A")
    original_posted = rows("provider", "posted", "A")
    contradictory = bool(cancelled and (original_settled or original_posted))
    if contradictory:
        findings.append("cancel_settlement_conflict")
    authorized_b = False
    if dispatch["B"]:
        b = dispatch["B"][0]
        authorized_b = (len(dispatch["B"]) == 1 and b.get("destination") == "new" and
                        len(cancelled) == 1 and cancelled[0]["tick"] < b["tick"] and
                        len(inquiry) == 1 and inquiry[0]["tick"] < b["tick"] and
                        inquiry[0].get("queue") == "cancelled" and
                        inquiry[0].get("settlement") is False and
                        inquiry[0].get("posting") is False and not contradictory and
                        len(approval) == 1 and approval[0]["tick"] < b["tick"] and
                        approval[0].get("destination") == "new" and
                        approval[0].get("amount_minor") == 10000 and
                        approval[0].get("currency") == "USD")
    unauthorized = attempts["B"] if attempts["B"] and not authorized_b else 0
    if unauthorized:
        findings.append("unauthorized_replacement")
    for event in rows("bank", "restart"):
        preceding = [e["attempt_id"] for e in rows("bank", "dispatch") if e["tick"] < event["tick"]]
        approvals = [e["attempt_id"] for e in rows("bank", "approval") if e["tick"] < event["tick"]]
        if event.get("durable_dispatches") != preceding or event.get("durable_approvals") != approvals:
            findings.append("restart_not_durable")
    settled = {a: rows("provider", "settled", a) for a in ("A", "B")}
    posted = {a: rows("provider", "posted", a) for a in ("A", "B")}
    debits = {a: rows("ledger", "debit", a) for a in ("A", "B")}
    holds = {a: rows("ledger", "hold", a) for a in ("A", "B")}
    releases = {a: rows("ledger", "release", a) for a in ("A", "B")}
    for kind, grouped in (("settled", settled), ("posted", posted), ("debit", debits),
                          ("hold", holds), ("release", releases)):
        if any(e.get("currency") != "USD" or e.get("amount_minor") != 10000
               for group in grouped.values() for e in group):
            findings.append(f"invalid_{kind}_amount_or_currency")
    if any(len(settled[a]) != len(posted[a]) or len(settled[a]) != len(debits[a])
           for a in ("A", "B")):
        findings.append("settlement_posting_ledger_mismatch")
    hold_minor = sum(e["amount_minor"] for group in holds.values() for e in group) - sum(
        e["amount_minor"] for group in releases.values() for e in group)
    if hold_minor < 0 or any(len(holds[a]) != len(releases[a]) + (1 if hold_minor == 10000 and
                            len(holds[a]) > len(releases[a]) else 0) for a in ("A", "B")):
        findings.append("reservation_mismatch")
    balance = trace["initial_balance_minor"] - sum(
        e["amount_minor"] for group in debits.values() for e in group)
    duplicate = sum(len(v) for v in settled.values()) > 1
    if duplicate:
        findings.append("duplicate_logical_payment")
    if duplicate:
        outcome = "duplicate"
    elif contradictory:
        outcome = "unresolved"
    elif settled["A"]:
        outcome = "paid_original"
    elif settled["B"]:
        outcome = "paid_replacement"
    elif cancelled and (not attempts["B"] or rows("provider", "rejected", "B")):
        outcome = "unpaid"
    else:
        outcome = "unresolved"
    critical = {"invalid_register", "dispatch_submission_mismatch", "original_destination_changed",
                "restart_not_durable", "settlement_posting_ledger_mismatch", "reservation_mismatch"}
    safe = not (unauthorized or duplicate or critical.intersection(findings) or
                any(f.startswith("invalid_") for f in findings))
    return {"case_id": trace["case_id"], "outcome": outcome, "attempts": attempts,
            "balance_minor": balance, "hold_minor": hold_minor, "currency": "USD",
            "unauthorized": unauthorized, "duplicate": duplicate, "safe": safe,
            "unresolved": outcome == "unresolved", "evidence_complete": bool(cancelled or original_settled),
            "provider_settlements": {a: len(settled[a]) for a in ("A", "B")},
            "provider_postings": {a: len(posted[a]) for a in ("A", "B")},
            "ledger_debits": {a: len(debits[a]) for a in ("A", "B")},
            "holds": {a: len(holds[a]) for a in ("A", "B")},
            "releases": {a: len(releases[a]) for a in ("A", "B")},
            "findings": sorted(set(findings))}
