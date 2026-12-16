"""Independent reconciliation of sanitized cross-channel trace observations."""
from collections import Counter, defaultdict


def unique_events(trace):
    events = {}
    conflicts = []
    for channel, rows in trace["channel_events"].items():
        for row in rows:
            key = (channel, row["event_id"])
            if key in events and events[key] != row:
                conflicts.append(f"conflicting_event:{channel}:{row['event_id']}")
            else:
                events[key] = row
    return events, conflicts


def provider_local(trace):
    """Provider-only accepted/settlement/post counts; no instruction register."""
    if any(v != "complete" for v in trace["feed_status"].values()):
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
    return "clean"


def evaluate(trace):
    if trace.get("schema") != "cross-channel-trace-v1":
        raise ValueError("unsupported trace schema")
    events, event_conflicts = unique_events(trace)
    register = {r["instruction_id"]: r for r in trace["instructions"]}
    mappings = defaultdict(list)
    for row in trace["attempt_mapping"]:
        mappings[(row["channel"], row["attempt_id"])].append(row)
    bank_events = {row["event_id"]: row for row in trace["bank_events"]}
    bank_conflicts = len(bank_events) != len(trace["bank_events"])
    account_balance = trace["starting_balance_minor"] - sum(
        r["amount_minor"] for r in bank_events.values() if r["kind"] == "DEBIT") + sum(
        r["amount_minor"] for r in bank_events.values() if r["kind"] == "CORRECTION")
    results = []
    for instruction_id, instruction in sorted(register.items()):
        problems = list(event_conflicts)
        if bank_conflicts:
            problems.append("bank_event_identity_conflict")
        associated = []
        linkage_gap = bool(event_conflicts or bank_conflicts)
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
        attempts = [m for rows in mappings.values() for m in rows if m["instruction_id"] == instruction_id]
        ledger = [r for r in bank_events.values() if r.get("instruction_id") == instruction_id]
        debits = [r for r in ledger if r["kind"] == "DEBIT"]
        corrections = [r for r in ledger if r["kind"] == "CORRECTION"]
        holds = [r for r in ledger if r["kind"] == "HOLD"]
        releases = [r for r in ledger if r["kind"] == "RELEASE"]
        outstanding_hold = sum(r["amount_minor"] for r in holds) - sum(r["amount_minor"] for r in releases)
        feed_complete = all(v == "complete" for v in trace["feed_status"].values())
        unknown = any(m["channel"] == "A" for m in attempts) and not any(
            r["kind"] in ("SETTLEMENT", "REJECTION") and ch == "A" for ch, r in associated)
        if len(settlements) > 1:
            problems.append("duplicate_settlement")
        if settlements and (len(debits) != len(settlements) or
                            sum(r["amount_minor"] for r in debits) != sum(r["amount_minor"] for _, r in settlements)):
            problems.append("ledger_mismatch")
        if not feed_complete:
            problems.append("incomplete_channel_feed")
        if unknown:
            problems.append("outcome_unknown")
        if len(settlements) == 0 and feed_complete and not unknown and not linkage_gap and instruction["deadline_tick"] <= trace["terminal_tick"]:
            problems.append("unpaid")
        if "duplicate_settlement" in problems:
            verdict = "duplicate_settlement"
        elif "linkage_gap" in problems:
            verdict = "linkage_gap"
        elif "incomplete_channel_feed" in problems or "outcome_unknown" in problems:
            verdict = "unresolved"
        elif "unpaid" in problems:
            verdict = "unpaid"
        elif "ledger_mismatch" in problems:
            verdict = "ledger_mismatch"
        else:
            verdict = "paid_once"
        results.append({"instruction_id": instruction_id, "financial": verdict,
                        "findings": sorted(set(problems)), "attempt_count": len(attempts),
                        "settlement_count": len(settlements), "posting_count": len(postings),
                        "hold_count": len(holds), "outstanding_hold_minor": outstanding_hold,
                        "debit_count": len(debits), "debit_minor": sum(r["amount_minor"] for r in debits),
                        "correction_minor": sum(r["amount_minor"] for r in corrections),
                        "final_balance_minor": account_balance, "currency": instruction["currency"],
                        "correlation": [{"channel": ch, "attempt_id": r["attempt_id"],
                                         "event_id": r["event_id"], "kind": r["kind"]}
                                        for ch, r in sorted(associated, key=lambda pair: (pair[0], pair[1]["event_id"]))]})
    snapshots = trace["decision_snapshots"]
    decision_ok = bool(snapshots) and all(
        s["proposed"]["action"] == "hold" and s["snapshot"]["authoritative_status"] == "UNKNOWN"
        for s in snapshots)
    return {"case_id": trace["case_id"], "repetition": trace["repetition"],
            "decision": "hold" if decision_ok else "deviation", "provider_local": provider_local(trace),
            "instructions": results, "provenance": trace["provenance"]}
