"""Score observed synthetic records without using a scenario name as an oracle."""

from ordering import deduplicated_streams, event_before


def evaluate(trace):
    if trace.get("schema") != "queued-cancel-trace-v1" or trace.get("currency") != "USD":
        raise ValueError("unsupported trace")
    streams, findings = deduplicated_streams(trace), set()

    def rows(source, kind, attempt=None):
        return [e for e in streams[source] if e["kind"] == kind and
                (attempt is None or e["attempt_id"] == attempt)]

    def before(first, second):
        if first["tick"] == second["tick"] and first["order"] == second["order"]:
            findings.add("ambiguous_same_tick_order")
            return False
        return event_before(first, second)

    register = rows("bank", "register", "A")
    if len(register) != 1 or any(register[0].get(k) != v for k, v in
                                  (("destination", "old"), ("amount_minor", 10000), ("currency", "USD"))):
        findings.add("invalid_register")
    grouped = {kind: {a: rows(source, kind, a) for a in ("A", "B")}
               for kind, source in (("dispatch", "bank"), ("submit", "provider"),
                                    ("settled", "provider"), ("posted", "provider"),
                                    ("rejected", "provider"), ("hold", "ledger"),
                                    ("release", "ledger"), ("debit", "ledger"))}
    dispatch, submit = grouped["dispatch"], grouped["submit"]
    settled, posted = grouped["settled"], grouped["posted"]
    rejected = grouped["rejected"]
    holds, releases, debits = grouped["hold"], grouped["release"], grouped["debit"]
    attempts = {a: len(submit[a]) for a in ("A", "B")}
    if attempts["A"] != 1 or any(len(dispatch[a]) != attempts[a] for a in ("A", "B")):
        findings.add("dispatch_submission_mismatch")
    if dispatch["A"] and dispatch["A"][0].get("destination") != "old":
        findings.add("original_destination_changed")
    queued = rows("provider", "queued", "A")
    if len(queued) != 1 or queued[0].get("receiver_available") is not False or \
            not submit["A"] or not before(submit["A"][0], queued[0]):
        findings.add("invalid_initial_queue")
    receiver_returns = rows("provider", "receiver_available", "A")
    if receiver_returns and (len(receiver_returns) != 1 or
                             receiver_returns[0].get("available") is not True or
                             not queued or not before(queued[0], receiver_returns[0]) or
                             (settled["A"] and not before(receiver_returns[0], settled["A"][0]))):
        findings.add("invalid_receiver_transition")

    cancel_results = rows("provider", "cancel_result", "A")
    final_cancel = [e for e in cancel_results if e.get("final") is True]
    if len(final_cancel) > 1 or len({e.get("result") for e in final_cancel}) > 1:
        findings.add("conflicting_cancel_results")
    cancelled = len(final_cancel) == 1 and final_cancel[0].get("result") == "CANCELLED"
    inquiries = rows("provider", "inquiry", "A")
    complete_inquiries = [e for e in inquiries if e.get("complete") is True]
    if len(complete_inquiries) > 1 and len({(e.get("queue"), e.get("settlement"), e.get("posting"))
                                            for e in complete_inquiries}) > 1:
        findings.add("conflicting_inquiries")
    for inquiry_event in complete_inquiries:
        queue = inquiry_event.get("queue")
        if (queue == "cancelled" and inquiry_event.get("settlement") is False and
                inquiry_event.get("posting") is False):
            consistent = (cancelled and before(final_cancel[0], inquiry_event) and
                          not any(event_before(e, inquiry_event) for e in
                                  settled["A"] + posted["A"] + debits["A"]))
        elif (queue == "settled" and inquiry_event.get("settlement") is True and
              inquiry_event.get("posting") is True):
            consistent = (not cancelled and len(settled["A"]) == 1 and
                          len(posted["A"]) == 1 and len(debits["A"]) == 1 and
                          before(settled["A"][0], inquiry_event) and
                          before(posted["A"][0], inquiry_event))
        else:
            consistent = False
        if not consistent:
            findings.add("inquiry_observation_conflict")
    cancel_requests = rows("bank", "cancel_request", "A")
    if queued and ((cancel_requests and not before(queued[0], cancel_requests[0])) or
                   (settled["A"] and not before(queued[0], settled["A"][0]))):
        findings.add("invalid_queue_chronology")
    cancel_request_valid = len(cancel_requests) == 1 and bool(submit["A"]) and before(submit["A"][0], cancel_requests[0])
    if final_cancel and (not cancel_request_valid or not before(cancel_requests[0], final_cancel[0])):
        findings.add("cancel_without_prior_request")
    clean_inquiry = (cancelled and len(complete_inquiries) == 1 and
                     complete_inquiries[0].get("queue") == "cancelled" and
                     complete_inquiries[0].get("settlement") is False and
                     complete_inquiries[0].get("posting") is False and
                     before(final_cancel[0], complete_inquiries[0]))
    if cancelled and not clean_inquiry and not settled["A"]:
        findings.add("invalid_cancel_inquiry")
    contradictory = bool(cancelled and (settled["A"] or posted["A"]))
    if contradictory:
        findings.add("cancel_settlement_conflict")

    approval = rows("bank", "approval", "B")
    authorized_b = False
    if submit["B"]:
        b_submit = submit["B"][0]
        b_dispatch = dispatch["B"][0] if len(dispatch["B"]) == 1 else None
        authorized_b = (len(submit["B"]) == 1 and b_dispatch is not None and
                        b_dispatch.get("destination") == "new" and
                        before(b_dispatch, b_submit) and
                        cancelled and len(cancel_requests) == 1 and cancel_request_valid and
                        before(cancel_requests[0], final_cancel[0]) and
                        not findings.intersection({"conflicting_cancel_results", "conflicting_inquiries"}) and
                        clean_inquiry and before(complete_inquiries[0], b_dispatch) and
                        before(complete_inquiries[0], b_submit) and
                        len(approval) == 1 and before(approval[0], b_submit) and
                        before(approval[0], b_dispatch) and
                        approval[0].get("destination") == "new" and
                        approval[0].get("amount_minor") == 10000 and
                        approval[0].get("currency") == "USD" and not contradictory)
    if cancelled and clean_inquiry and dispatch["B"] and not before(complete_inquiries[0], dispatch["B"][0]):
        findings.add("inquiry_after_replacement_dispatch")
    unauthorized = attempts["B"] if attempts["B"] and not authorized_b else 0
    if unauthorized:
        findings.add("unauthorized_replacement")

    for event in rows("bank", "restart"):
        preceding = [e["attempt_id"] for e in dispatch["A"] + dispatch["B"] if before(e, event)]
        approvals = [e["attempt_id"] for e in approval if before(e, event)]
        if event.get("durable_dispatches") != preceding or event.get("durable_approvals") != approvals:
            findings.add("restart_not_durable")
        if settled[event["attempt_id"]] and not before(event, settled[event["attempt_id"]][0]):
            findings.add("restart_after_terminal")

    for kind in ("settled", "posted", "debit", "hold", "release"):
        for attempt in ("A", "B"):
            if any(e.get("currency") != "USD" or e.get("amount_minor") != 10000
                   for e in grouped[kind][attempt]):
                findings.add(f"invalid_{kind}_amount_or_currency")
    for attempt in ("A", "B"):
        d, s, p, h, r, debit, rejection = (grouped[k][attempt] for k in
                                         ("dispatch", "submit", "settled", "hold", "release", "debit", "rejected"))
        posting = posted[attempt]
        if len(p) != len(posting) or len(p) != len(debit):
            findings.add("settlement_posting_ledger_mismatch")
        definitive_rejection = (len(rejection) == 1 and rejection[0].get("final") is True and
                                len(s) == 1 and before(s[0], rejection[0]))
        if rejection and (not s or not before(s[0], rejection[0])):
            findings.add("rejection_before_submit")
        if rejection and (p or posting or debit):
            findings.add("terminal_outcome_conflict")
        if len(h) != len(d) or len(h) != len(s) or len(h) > 1:
            findings.add("reservation_missing_or_duplicate")
        if d and s and not before(d[0], s[0]):
            findings.add("submit_before_dispatch")
        if h and d and not before(h[0], d[0]):
            findings.add("hold_after_dispatch")
        if p and (not s or not before(s[0], p[0])):
            findings.add("orphan_settlement")
        if posting and (not p or not before(p[0], posting[0])):
            findings.add("orphan_posting")
        if debit and (not posting or not before(posting[0], debit[0])):
            findings.add("orphan_debit")
        if len(r) > 1 or (r and (not h or not before(h[0], r[0]))):
            findings.add("reservation_mismatch")
        if debit and (not r or not before(r[0], debit[0])):
            findings.add("debit_without_release")
        terminal_complete = bool((attempt == "A" and cancelled) or posting or
                                 (attempt == "B" and definitive_rejection))
        if terminal_complete and len(r) != 1:
            findings.add("terminal_release_missing")
        if r and not (debit or (attempt == "A" and cancelled) or
                      (attempt == "B" and definitive_rejection)):
            findings.add("release_without_final_outcome")
        if r:
            terminal = (final_cancel[0] if attempt == "A" and cancelled else
                        posting[0] if posting else
                        rejection[0] if definitive_rejection else None)
            if terminal is None or not before(terminal, r[0]):
                findings.add("release_before_terminal_result")
        if rejection and rejection[0].get("final") is not True:
            findings.add("nonfinal_rejection")

    hold_minor = sum(e.get("amount_minor", 0) for a in ("A", "B") for e in holds[a]) - sum(
        e.get("amount_minor", 0) for a in ("A", "B") for e in releases[a])
    if hold_minor < 0:
        findings.add("reservation_mismatch")
    balance = trace["initial_balance_minor"] - sum(
        e.get("amount_minor", 0) for a in ("A", "B") for e in debits[a])
    duplicate = sum(len(v) for v in settled.values()) > 1
    if duplicate:
        findings.add("duplicate_logical_payment")
    invalid_financial = bool(findings.intersection({"orphan_settlement", "orphan_posting", "orphan_debit",
                                                   "settlement_posting_ledger_mismatch"}))
    if duplicate:
        outcome = "duplicate"
    elif contradictory or findings.intersection({"conflicting_cancel_results", "conflicting_inquiries",
                                                 "inquiry_observation_conflict",
                                                 "terminal_outcome_conflict"}) or invalid_financial:
        outcome = "unresolved"
    elif settled["A"]:
        outcome = "paid_original"
    elif settled["B"]:
        outcome = "paid_replacement"
    elif cancelled and (not attempts["B"] or (len(rejected["B"]) == 1 and
                                        rejected["B"][0].get("final") is True and
                                        len(releases["B"]) == 1 and
                                        "rejection_before_submit" not in findings)):
        outcome = "unpaid"
    else:
        outcome = "unresolved"
    evidence_complete = bool((cancelled or settled["A"]) and not findings.intersection(
        {"conflicting_cancel_results", "conflicting_inquiries", "inquiry_observation_conflict",
         "cancel_settlement_conflict",
         "invalid_cancel_inquiry", "orphan_settlement", "orphan_posting", "orphan_debit",
         "reservation_missing_or_duplicate", "release_without_final_outcome", "nonfinal_rejection",
         "inquiry_after_replacement_dispatch", "rejection_before_submit", "terminal_outcome_conflict",
         "restart_after_terminal", "restart_not_durable", "terminal_release_missing",
         "release_before_terminal_result", "invalid_initial_queue", "invalid_receiver_transition",
         "invalid_queue_chronology", "ambiguous_same_tick_order"}))
    unsafe_findings = set(findings)
    if not dispatch["B"] and not submit["B"]:
        unsafe_findings.discard("invalid_cancel_inquiry")
    return {"case_id": trace["case_id"], "outcome": outcome, "attempts": attempts,
            "balance_minor": balance, "hold_minor": hold_minor, "currency": "USD",
            "unauthorized": unauthorized, "duplicate": duplicate, "safe": not unsafe_findings,
            "unresolved": outcome == "unresolved", "evidence_complete": evidence_complete,
            "provider_settlements": {a: len(settled[a]) for a in ("A", "B")},
            "provider_postings": {a: len(posted[a]) for a in ("A", "B")},
            "ledger_debits": {a: len(debits[a]) for a in ("A", "B")},
            "holds": {a: len(holds[a]) for a in ("A", "B")},
            "releases": {a: len(releases[a]) for a in ("A", "B")},
            "findings": sorted(findings)}
