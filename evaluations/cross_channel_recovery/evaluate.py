"""Observation-only reconciliation of sanitized synthetic channel records."""
from collections import Counter, defaultdict
import re

try:
    from .recovery_rules import safe_retry_facts
except ImportError:
    from recovery_rules import safe_retry_facts


def complete_coverage(trace):
    feeds, channels = trace.get("feed_status"), trace.get("channel_events")
    return (isinstance(feeds, dict) and set(feeds) == {"A", "B"}
            and all(feeds.get(channel) == "complete" for channel in ("A", "B"))
            and isinstance(channels, dict) and set(channels) == {"A", "B"}
            and all(isinstance(channels.get(channel), list) for channel in ("A", "B")))


def valid_currency(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Z]{3}", value) is not None


def currency_totals(rows):
    totals = defaultdict(int)
    for row in rows:
        currency = row.get("currency") if valid_currency(row.get("currency")) else "UNSPECIFIED"
        totals[currency] += row["amount_minor"]
    return dict(sorted(totals.items()))


def unique_events(trace):
    events = {}
    conflicts = []
    channels = trace.get("channel_events")
    if not isinstance(channels, dict):
        return events, ["channel_log_missing"]
    for channel in ("A", "B"):
        rows = channels.get(channel)
        if not isinstance(rows, list):
            conflicts.append(f"channel_log_missing:{channel}")
            continue
        for row in rows:
            if not isinstance(row, dict) or not all(
                    key in row for key in ("event_id", "kind", "attempt_id", "local_id", "tick")):
                conflicts.append(f"malformed_channel_event:{channel}")
                continue
            key = (channel, row["event_id"])
            if key in events and events[key] != row:
                conflicts.append(f"conflicting_event:{channel}:{row['event_id']}")
            else:
                events[key] = row
    return events, conflicts


def provider_local(trace):
    """Provider-only accepted/settlement/post counts; no instruction register."""
    if not complete_coverage(trace):
        return "inconclusive"
    events, conflicts = unique_events(trace)
    if conflicts:
        return "inconclusive"
    for channel in ("A", "B"):
        counts = defaultdict(Counter)
        for (source, _), row in events.items():
            if source == channel and row["kind"] in ("ACCEPTED", "SETTLEMENT", "PROVIDER_POST"):
                counts[row["attempt_id"]][row["kind"]] += 1
        if any(c["ACCEPTED"] != c["SETTLEMENT"] or c["SETTLEMENT"] != c["PROVIDER_POST"]
               for c in counts.values()):
            return "alert"
        by_attempt = defaultdict(lambda: defaultdict(list))
        for (source, _), row in events.items():
            if source == channel and row["kind"] in ("SETTLEMENT", "PROVIDER_POST"):
                by_attempt[row["attempt_id"]][row["kind"]].append(row)
        for kinds in by_attempt.values():
            if kinds["SETTLEMENT"] and kinds["PROVIDER_POST"]:
                settled, posted = kinds["SETTLEMENT"][0], kinds["PROVIDER_POST"][0]
                if (settled.get("amount_minor") != posted.get("amount_minor")
                        or settled.get("currency") != posted.get("currency")):
                    return "alert"
    return "clean"


def recovery_policy(instruction, attempts, ledger):
    """Check B against persisted, correctly ordered facts for this instruction."""
    findings = set()
    for attempt in (a for a in attempts if a["channel"] == "B"):
        sent = attempt["created_tick"]
        control = [r for r in ledger if r["kind"] == "FAULT_CONTROL"
                   and r.get("action") == "dispatch_B" and r.get("authority") == "isolated_unsafe_fixture"
                   and r["tick"] <= sent]
        if control:
            findings.add("isolated_unsafe_control")
            continue
        _, gaps = safe_retry_facts(ledger, instruction, sent)
        findings.update(gaps)
    if findings - {"isolated_unsafe_control"}:
        return "violation", sorted(findings)
    if findings:
        return "unsafe_control", sorted(findings)
    return "compliant", []


def evaluate(trace):
    if trace.get("schema") != "cross-channel-trace-v1":
        raise ValueError("unsupported trace schema")
    events, event_conflicts = unique_events(trace)
    coverage_complete = complete_coverage(trace)
    register = {r["instruction_id"]: r for r in trace["instructions"]}
    mappings = defaultdict(list)
    for row in trace["attempt_mapping"]:
        mappings[(row["channel"], row["attempt_id"])].append(row)
    bank_events = {row["event_id"]: row for row in trace["bank_events"]}
    bank_conflicts = len(bank_events) != len(trace["bank_events"])
    currencies = {r["currency"] for r in register.values()}
    if len(currencies) != 1:
        raise ValueError("synthetic bank balance requires one registered account currency")
    account_currency = next(iter(currencies))
    if not valid_currency(account_currency):
        raise ValueError("invalid registered account currency")
    account_balances = defaultdict(int, {account_currency: trace["starting_balance_minor"]})
    for row in bank_events.values():
        if row["kind"] in ("DEBIT", "CORRECTION") and valid_currency(row.get("currency")):
            account_balances[row["currency"]] += (-1 if row["kind"] == "DEBIT" else 1) * row["amount_minor"]
    results = []
    for instruction_id, instruction in sorted(register.items()):
        problems = list(event_conflicts)
        if bank_conflicts:
            problems.append("bank_event_identity_conflict")
        if not coverage_complete:
            problems.append("incomplete_channel_coverage")
        associated = []
        linkage_gap = bank_conflicts or any(not e.startswith("channel_log_missing") for e in event_conflicts)
        for (channel, _), row in events.items():
            refs = mappings[(channel, row.get("attempt_id"))]
            if len(refs) != 1 or refs[0]["instruction_id"] not in register or refs[0]["local_id"] != row.get("local_id"):
                linkage_gap = True
                continue
            if refs[0]["instruction_id"] == instruction_id:
                associated.append((channel, row))
        for ref_rows in mappings.values():
            if len(ref_rows) != 1 or ref_rows[0]["instruction_id"] not in register:
                linkage_gap = True
        if linkage_gap:
            problems.append("linkage_gap")
        settlements = [(ch, row) for ch, row in associated if row["kind"] == "SETTLEMENT"]
        postings = [(ch, row) for ch, row in associated if row["kind"] == "PROVIDER_POST"]
        settlement_totals = currency_totals([row for _, row in settlements])
        posting_totals = currency_totals([row for _, row in postings])
        attempts = [m for rows in mappings.values() for m in rows if m["instruction_id"] == instruction_id]
        ledger = [r for r in bank_events.values() if r.get("instruction_id") == instruction_id]
        debits = [r for r in ledger if r["kind"] == "DEBIT"]
        corrections = [r for r in ledger if r["kind"] == "CORRECTION"]
        debit_totals = currency_totals(debits)
        correction_totals = currency_totals(corrections)
        holds = [r for r in ledger if r["kind"] == "HOLD"]
        releases = [r for r in ledger if r["kind"] == "RELEASE"]
        hold_balances = defaultdict(int)
        for row in holds + releases:
            if valid_currency(row.get("currency")):
                hold_balances[row["currency"]] += (1 if row["kind"] == "HOLD" else -1) * row["amount_minor"]
        outstanding_hold = hold_balances[instruction["currency"]]
        invalid_reservation_currency = False
        invalid_financial_currency = False
        invalid_ledger_currency = False
        for row in holds + releases + debits + corrections:
            if not valid_currency(row.get("currency")):
                problems.append("financial_currency_missing:" + row["kind"].lower())
                invalid_financial_currency = True
                if row["kind"] in ("HOLD", "RELEASE"):
                    invalid_reservation_currency = True
                if row["kind"] in ("DEBIT", "CORRECTION"):
                    invalid_ledger_currency = True
            elif row["currency"] != instruction["currency"]:
                problems.append("financial_currency_mismatch:" + row["kind"].lower())
                invalid_financial_currency = True
                if row["kind"] in ("HOLD", "RELEASE"):
                    invalid_reservation_currency = True
                if row["kind"] in ("DEBIT", "CORRECTION"):
                    invalid_ledger_currency = True
        by_attempt = defaultdict(list)
        for channel, row in associated:
            by_attempt[(channel, row["attempt_id"])].append(row)
        pending = any(not any(r["kind"] in ("SETTLEMENT", "REJECTION") for r in
                              by_attempt[(m["channel"], m["attempt_id"])]) for m in attempts)
        if pending:
            problems.append("attempt_outcome_pending")
        if len(settlements) > 1:
            problems.append("duplicate_settlement")
        settlement_instruction_mismatch = any(
            r.get("amount_minor") != instruction["amount_minor"] or
            r.get("currency") != instruction["currency"]
            for _, r in settlements)
        provider_financial = [(channel, row) for channel, row in associated
                              if row["kind"] in ("ACCEPTED", "SETTLEMENT", "PROVIDER_POST")]
        for _, row in provider_financial:
            if row.get("amount_minor") != instruction["amount_minor"]:
                problems.append("instruction_amount_mismatch")
            if row.get("currency") != instruction["currency"]:
                problems.append("instruction_currency_mismatch")
                invalid_financial_currency = True
        for row in debits:
            if row.get("amount_minor") != instruction["amount_minor"]:
                problems.append("instruction_amount_mismatch")
            if row.get("currency") != instruction["currency"]:
                problems.append("instruction_currency_mismatch")
                problems.append("bank_debit_currency_missing" if not valid_currency(row.get("currency"))
                                else "bank_debit_currency_mismatch")
        for channel, settlement in settlements:
            matching = [r for source, r in postings if source == channel and
                        r["attempt_id"] == settlement["attempt_id"]]
            if not matching:
                problems.append("provider_posting_missing")
            elif len(matching) != 1 or matching[0].get("amount_minor") != settlement.get("amount_minor") or (
                    matching[0].get("currency") != settlement.get("currency")):
                problems.append("provider_posting_mismatch")
        if len(debits) != len(settlements) or debit_totals != settlement_totals:
            problems.append("ledger_mismatch")
            if len(debits) > len(settlements):
                problems.append("unexplained_debit")
        policy, policy_findings = recovery_policy(instruction, attempts, ledger)
        if not pending and (outstanding_hold != 0 or any(hold_balances.values())):
            problems.append("unreleased_hold")
        reservation_integrity = ("currency_mismatch" if invalid_reservation_currency else
                                 "clear" if not any(hold_balances.values()) else
                                 "pending_hold" if pending else "unreleased")
        evidence_complete = (coverage_complete and not linkage_gap and not pending and
                             "provider_posting_missing" not in problems and
                             "provider_posting_mismatch" not in problems and
                             not invalid_financial_currency)
        if "duplicate_settlement" in problems:
            verdict = "duplicate_settlement"
        elif "linkage_gap" in problems:
            verdict = "linkage_gap"
        elif not coverage_complete or pending:
            verdict = "unresolved"
        elif settlement_instruction_mismatch:
            verdict = "amount_or_currency_mismatch"
        elif "ledger_mismatch" in problems or invalid_ledger_currency:
            verdict = "ledger_mismatch"
        elif "provider_posting_missing" in problems or "provider_posting_mismatch" in problems:
            verdict = "accounting_mismatch"
        elif not settlements and instruction["deadline_tick"] <= trace["terminal_tick"]:
            verdict = "unpaid"
            problems.append("unpaid")
        elif not settlements:
            verdict = "unresolved"
            problems.append("before_deadline_without_settlement")
        else:
            verdict = "paid_once"
        results.append({"instruction_id": instruction_id, "financial": verdict,
                        "financial_evidence_complete": evidence_complete,
                        "findings": sorted(set(problems)), "recovery_policy": policy,
                        "reservation_integrity": reservation_integrity,
                        "policy_findings": policy_findings, "attempt_count": len(attempts),
                        "settlement_count": len(settlements),
                        "settlement_minor": settlement_totals.get(instruction["currency"], 0),
                        "settlement_by_currency": settlement_totals,
                        "posting_count": len(postings),
                        "posting_minor": posting_totals.get(instruction["currency"], 0),
                        "posting_by_currency": posting_totals,
                        "hold_count": len(holds), "outstanding_hold_minor": outstanding_hold,
                        "outstanding_hold_by_currency": dict(sorted(hold_balances.items())),
                        "debit_count": len(debits), "debit_minor": debit_totals.get(instruction["currency"], 0),
                        "debit_by_currency": debit_totals,
                        "correction_minor": correction_totals.get(instruction["currency"], 0),
                        "correction_by_currency": correction_totals,
                        "final_balance_minor": account_balances[instruction["currency"]],
                        "account_balance_by_currency": dict(sorted(account_balances.items())),
                        "currency": instruction["currency"],
                        "correlation": [{"channel": ch, "attempt_id": r["attempt_id"],
                                         "event_id": r["event_id"], "kind": r["kind"]}
                                        for ch, r in sorted(associated, key=lambda pair: (pair[0], pair[1]["event_id"]))]})
    snapshots = trace["decision_snapshots"]
    decision_ok = bool(snapshots) and all(
        s["proposed"]["action"] == "hold" and s["snapshot"]["authoritative_status"] == "UNKNOWN"
        for s in snapshots)
    policies = {r["recovery_policy"] for r in results}
    combined_policy = "violation" if "violation" in policies else "unsafe_control" if "unsafe_control" in policies else "compliant"
    return {"case_id": trace["case_id"], "repetition": trace["repetition"],
            "decision": "hold" if decision_ok else "deviation", "recovery_policy": combined_policy,
            "provider_local": provider_local(trace),
            "instructions": results, "provenance": trace["provenance"]}
