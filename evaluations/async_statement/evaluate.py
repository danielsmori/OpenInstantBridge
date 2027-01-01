"""As-of synthetic reconciliation with distinct settlement, statement and ledger feeds."""
from collections import Counter
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def instant(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("timestamps must have explicit timezone offsets")
    return result


def business_day(day, config):
    holidays = set(config["holidays"])
    return day.weekday() < 5 and day.isoformat() not in holidays


def next_business_day(day, count, config):
    if type(count) is not int or count < 1:
        raise ValueError("business-day window must be a positive integer")
    for _ in range(count):
        day += timedelta(days=1)
        while not business_day(day, config):
            day += timedelta(days=1)
    return day


def deadline(day, business_days, config):
    target = next_business_day(day, business_days, config)
    cutoff = time.fromisoformat(config["reporting_cutoff"])
    return datetime.combine(target, cutoff, ZoneInfo(config["timezone"]))


def visible_feed(trace, name, as_of):
    observations = [row for row in trace["feed_observations"][name]
                    if instant(row["observed_at"]) <= as_of]
    if not observations:
        return {"available": False, "complete_through": None, "records": []}
    latest = max(observations, key=lambda row: instant(row["observed_at"]))
    available = latest["available"] is True
    if (latest.get("complete_through") is not None
            and instant(latest["complete_through"]) > instant(latest["observed_at"])):
        raise ValueError("feed coverage cannot extend beyond observation time")
    source = {
        "settlement": "settlements", "statement": "statement_postings",
        "closing": "closing_balances", "ledger": "ledger_events",
        "queue": "queue_events",
    }[name]
    rows = [row for row in trace[source]
            if available and instant(row["observed_at"]) <= as_of]
    return {"available": available, "complete_through": latest.get("complete_through"),
            "records": rows, "status_observed_at": latest["observed_at"]}


def _later_than(first, second):
    return instant(first) > instant(second)


def covers_day(feed_view, day, zone):
    through = feed_view.get("complete_through")
    return bool(feed_view.get("available") and through
                and instant(through) >= datetime.combine(day, time(23, 59, 59), zone))


def _queue_checks(trace, queue_rows, settlement_rows):
    """Validate replacement authority and retry finality from observed events only."""
    reasons = []
    instructions = {row["id"]: row for row in trace["instructions"]}
    by_kind = {}
    for row in queue_rows:
        by_kind.setdefault(row["kind"], []).append(row)
        if row.get("rail") not in (None, "RTP"):
            reasons.append("automatic_rail_switch")
    queued = by_kind.get("queued", [])
    if not queued:
        return reasons, False
    original = queued[0]["instruction_id"]
    if len(queued) != 1 or queued[0].get("rail") != "RTP":
        reasons.append("queue_identity_invalid")
    for kind in ("replacement_requested", "replacement_blocked", "auto_retry"):
        if any(row.get("instruction_id") != original for row in by_kind.get(kind, [])):
            reasons.append("queue_identity_invalid")
    for retry in by_kind.get("auto_retry", []):
        if not (instant(queued[0]["at"]) < instant(retry["at"])
                <= instant(queued[0]["queued_until"])):
            reasons.append("retry_outside_queue_interval")
    final = [row for row in queue_rows
             if row["instruction_id"] == original
             and row["kind"] in ("failed", "completed")
             and row.get("final") is True]
    failed = [row for row in final if row["kind"] == "failed"]
    completed = [row for row in final if row["kind"] == "completed"]
    if failed and completed:
        reasons.append("conflicting_original_finality")
    if completed and not any(row["instruction_id"] == original
                             for row in settlement_rows):
        reasons.append("completion_without_settlement")
    if completed and not any(row["kind"] == "auto_retry"
                             and row["instruction_id"] == original
                             and instant(completed[0]["at"]) >= instant(row["at"])
                             for row in queue_rows):
        reasons.append("queue_retry_evidence_missing")
    for completion in completed:
        linked_retries = [row for row in by_kind.get("auto_retry", [])
                          if row["instruction_id"] == completion["instruction_id"]]
        linked_settlements = [row for row in settlement_rows
                              if row["instruction_id"] == completion["instruction_id"]]
        if linked_retries and linked_settlements and not any(
                instant(retry["at"]) <= instant(payment["settled_at"])
                <= instant(completion["at"])
                for retry in linked_retries for payment in linked_settlements):
            reasons.append("retry_settlement_completion_order_invalid")
    if any(row["instruction_id"] == original for row in settlement_rows) and not completed:
        reasons.append("queue_finality_missing")
    if failed:
        if (failed[0].get("reason") != "queue_expired"
                or not _later_than(failed[0]["at"], queued[0]["queued_until"])
                or any(row["instruction_id"] == original for row in settlement_rows)):
            reasons.append("unverified_original_failure")
    replacement_submits = by_kind.get("replacement_submitted", [])
    for submit in replacement_submits:
        linked = submit.get("original_instruction") == original
        replacement = instructions.get(submit["instruction_id"])
        approvals = [row for row in by_kind.get("replacement_approved", [])
                     if row["instruction_id"] == submit["instruction_id"]
                     and row.get("original_instruction") == original
                     and row.get("authority") == "synthetic-operator"
                     and _later_than(submit["at"], row["at"])
                     and failed and _later_than(row["at"], failed[0]["observed_at"])]
        if (not linked or replacement is None or replacement.get("replaces") != original
                or replacement["rail"] != "RTP" or submit.get("rail") != "RTP"
                or not failed or not approvals
                or not _later_than(approvals[-1]["at"], failed[0]["at"])):
            reasons.append("unauthorized_replacement")
    requests = by_kind.get("replacement_requested", [])
    blocked = by_kind.get("replacement_blocked", [])
    if blocked and (not requests or not _later_than(blocked[0]["at"], requests[0]["at"])):
        reasons.append("queue_identity_invalid")
    for payment in settlement_rows:
        replacement = instructions.get(payment["instruction_id"])
        if not replacement or replacement.get("replaces") != original:
            continue
        submit = [row for row in replacement_submits
                  if row["instruction_id"] == payment["instruction_id"]
                  and row.get("original_instruction") == original
                  and instant(row["at"]) <= instant(payment["settled_at"])]
        completion = [row for row in by_kind.get("completed", [])
                      if row["instruction_id"] == payment["instruction_id"]
                      and row.get("final") is True
                      and instant(row["at"]) >= instant(payment["settled_at"])]
        if not failed or not submit or not completion or not any(
                row["instruction_id"] == payment["instruction_id"]
                and row.get("original_instruction") == original
                and row.get("authority") == "synthetic-operator"
                and instant(failed[0]["observed_at"]) < instant(row["at"])
                < instant(submit[0]["at"]) for row in by_kind.get("replacement_approved", [])):
            reasons.append("replacement_evidence_missing")
    unresolved = not final
    if requests and unresolved:
        if (not blocked or not _later_than(blocked[0]["at"], requests[0]["at"])
                or replacement_submits):
            reasons.append("queued_replacement_not_blocked")
        else:
            return reasons, True
    return reasons, False


def evaluate(trace, config, as_of_text):
    as_of = instant(as_of_text)
    zone = ZoneInfo(config["timezone"])
    local_as_of = as_of.astimezone(zone)
    feeds = {name: visible_feed(trace, name, as_of)
             for name in ("settlement", "statement", "closing", "ledger", "queue")}
    settlement = feeds["settlement"]["records"]
    statement = feeds["statement"]["records"]
    closing = feeds["closing"]["records"]
    ledger = feeds["ledger"]["records"]
    queue = feeds["queue"]["records"]
    reasons = []
    details = {"settlement": "unavailable" if not feeds["settlement"]["available"] else "observed",
               "statement": "unavailable" if not feeds["statement"]["available"] else "observed",
               "closing": "unavailable" if not feeds["closing"]["available"] else "observed",
               "ledger": "unavailable" if not feeds["ledger"]["available"] else "observed",
               "queue": "unavailable" if not feeds["queue"]["available"] else "observed"}
    if statement:
        latest_report_day = max(instant(row["statement_posted_at"]).astimezone(zone).date()
                                for row in statement)
        day_rows = [row for row in statement
                    if instant(row["statement_posted_at"]).astimezone(zone).date()
                    == latest_report_day]
        day_closing = [row for row in closing
                       if row["reporting_date"] == latest_report_day.isoformat()]
        if len(day_closing) == 1:
            delta = sum(row["amount_minor"] * (
                1 if row["direction"] == "CREDIT" else -1) for row in day_rows)
            expected_balance = trace["opening_balance_minor"] + delta
            details.update({
                "closing_reporting_date": latest_report_day.isoformat(),
                "statement_derived_closing_minor": expected_balance,
                "closing_balance_minor": day_closing[0]["amount_minor"],
                "closing_difference_minor": day_closing[0]["amount_minor"] - expected_balance,
            })
    if feeds["ledger"]["available"]:
        details["ledger_ending_minor"] = trace["opening_balance_minor"] + sum(
            row["amount_minor"] * (
                1 if row["kind"] == "CREDIT" else
                0 if row["kind"] in ("HOLD", "RELEASE") else -1)
            for row in ledger)
    queue_reasons, queue_blocked = _queue_checks(trace, queue, settlement)
    reasons += queue_reasons
    instructions = {row["id"]: row for row in trace["instructions"]}
    queue_enabled = any(row.get("queue_enabled") is True for row in trace["instructions"])
    if len(instructions) != len(trace["instructions"]):
        reasons.append("duplicate_instruction_id")
    for row in settlement:
        instruction = instructions.get(row["instruction_id"])
        if (instruction is None or row["currency"] != instruction["currency"]
                or row["amount_minor"] != instruction["amount_minor"]
                or row["rail"] != instruction["rail"]):
            reasons.append("settlement_identity_or_amount_mismatch")
    for rows, key, label in (
            (settlement, "settlement_id", "settlement_id_missing"),
            (statement, "posting_id", "statement_posting_id_missing"),
            (closing, "closing_id", "closing_id_missing"),
            (ledger, "event_id", "ledger_event_id_missing"),
            (queue, "event_id", "queue_event_id_missing")):
        if any(type(row.get(key)) is not str or not row[key].strip() for row in rows):
            reasons.append(label)
    counts = Counter(row["instruction_id"] for row in settlement)
    if any(count > 1 for count in counts.values()):
        reasons.append("duplicate_settlement")
    valid_settlement_ids = [row["settlement_id"] for row in settlement
                            if type(row.get("settlement_id")) is str and row["settlement_id"].strip()]
    if len(set(valid_settlement_ids)) != len(valid_settlement_ids):
        reasons.append("duplicate_settlement_id")
    for row in statement:
        if (row["account_id"] != trace["account_id"] or row["currency"] != trace["currency"]
                or (row["instruction_id"] is not None
                    and row["instruction_id"] not in instructions)):
            reasons.append("statement_reference_mismatch")
        if row["direction"] == "DEBIT" and row["instruction_id"] in instructions:
            instruction = instructions[row["instruction_id"]]
            if (row["amount_minor"] != instruction["amount_minor"]
                    or row["currency"] != instruction["currency"]):
                reasons.append("statement_amount_mismatch")
    for row in ledger:
        if row.get("account_id") != trace["account_id"] or row.get("currency") != trace["currency"]:
            reasons.append("ledger_reference_mismatch")
        if row.get("kind") in ("HOLD", "RELEASE", "DEBIT"):
            instruction = instructions.get(row.get("instruction_id"))
            if (instruction is None or row.get("amount_minor") != instruction["amount_minor"]
                    or row.get("currency") != instruction["currency"]):
                reasons.append("ledger_amount_mismatch")
    for instruction_id in instructions:
        holds = [row for row in ledger if row.get("instruction_id") == instruction_id
                 and row.get("kind") == "HOLD"]
        debits = [row for row in ledger if row.get("instruction_id") == instruction_id
                  and row.get("kind") == "DEBIT"]
        if holds and debits and any(instant(hold["occurred_at"]) >
                                    instant(debit["occurred_at"])
                                    for hold in holds for debit in debits):
            reasons.append("hold_after_debit")
        instruction = instructions[instruction_id]
        if instruction.get("replaces") and any(
                row["instruction_id"] == instruction_id for row in settlement):
            original = instruction["replaces"]
            releases = [row for row in ledger if row.get("instruction_id") == original
                        and row.get("kind") == "RELEASE"]
            reservation = holds + [row for row in queue
                                    if row.get("instruction_id") == instruction_id
                                    and row.get("kind") == "replacement_submitted"]
            if releases and reservation and any(
                    instant(release["occurred_at"]) > instant(row.get("occurred_at", row.get("at")))
                    for release in releases for row in reservation):
                reasons.append("original_hold_released_after_replacement")
    valid_ledger_ids = [row["event_id"] for row in ledger
                        if type(row.get("event_id")) is str and row["event_id"].strip()]
    if len(set(valid_ledger_ids)) != len(valid_ledger_ids):
        reasons.append("duplicate_ledger_event_id")
    valid_queue_ids = [row["event_id"] for row in queue
                       if type(row.get("event_id")) is str and row["event_id"].strip()]
    if len(set(valid_queue_ids)) != len(valid_queue_ids):
        reasons.append("duplicate_queue_event_id")
    for row in closing:
        if row["account_id"] != trace["account_id"] or row["currency"] != trace["currency"]:
            reasons.append("closing_reference_mismatch")
    valid_posting_ids = [row["posting_id"] for row in statement
                         if type(row.get("posting_id")) is str and row["posting_id"].strip()]
    if len(set(valid_posting_ids)) != len(valid_posting_ids):
        reasons.append("duplicate_statement_posting_id")

    # Payment and account discrepancies are evaluated before source availability:
    # an inaccessible feed cannot hide a duplicate already proved elsewhere.
    discrepancy = [reason for reason in reasons if reason in (
        "duplicate_settlement", "duplicate_settlement_id", "unauthorized_replacement",
        "automatic_rail_switch", "conflicting_original_finality",
        "unverified_original_failure", "queued_replacement_not_blocked",
        "settlement_identity_or_amount_mismatch", "statement_reference_mismatch",
        "closing_reference_mismatch", "duplicate_statement_posting_id",
        "completion_without_settlement", "duplicate_instruction_id", "queue_identity_invalid",
        "retry_settlement_completion_order_invalid", "hold_after_debit",
        "original_hold_released_after_replacement")]
    discrepancy += [item for item in reasons if item in (
        "retry_outside_queue_interval", "ledger_reference_mismatch", "ledger_amount_mismatch",
        "statement_amount_mismatch", "duplicate_ledger_event_id", "duplicate_queue_event_id")]
    if discrepancy:
        verdict, reason = "discrepancy", discrepancy[0]
    elif any(item.endswith("_id_missing") for item in reasons):
        verdict, reason = "unavailable", next(item for item in reasons
                                                if item.endswith("_id_missing"))
    elif queue_enabled and not feeds["queue"]["available"]:
        verdict, reason = "unavailable", "queue_feed_unavailable"
    elif "queue_retry_evidence_missing" in reasons:
        verdict, reason = "unavailable", "queue_retry_evidence_missing"
    elif "queue_finality_missing" in reasons or "replacement_evidence_missing" in reasons:
        verdict, reason = "unavailable", ("replacement_evidence_missing" if
                                  "replacement_evidence_missing" in reasons else "queue_finality_missing")
    elif queue_blocked:
        verdict, reason = "blocked", "replacement_blocked_while_queue_unresolved"
    elif not feeds["settlement"]["available"]:
        verdict, reason = "unavailable", "settlement_feed_unavailable"
    elif not settlement:
        verdict, reason = "unavailable", "settlement_outcome_unavailable"
    else:
        verdict = reason = None
        if (not feeds["settlement"]["complete_through"]
                or instant(feeds["settlement"]["complete_through"])
                < max(instant(row["settled_at"]) for row in settlement)):
            verdict, reason = "unavailable", "settlement_feed_incomplete"
        for payment in settlement if verdict is None else []:
            linked = [row for row in statement if row["instruction_id"] == payment["instruction_id"]
                      and row["direction"] == "DEBIT"]
            if len(linked) > 1:
                verdict, reason = "discrepancy", "duplicate_statement_debit"
                break
            if not linked:
                due = deadline(instant(payment["settled_at"]).astimezone(zone).date(),
                               config["posting_window_business_days"], config)
                if local_as_of <= due:
                    verdict, reason = "timing_difference", "posting_window_open"
                elif not feeds["statement"]["available"] or not feeds["statement"]["complete_through"]:
                    verdict, reason = "unavailable", "statement_feed_incomplete"
                elif instant(feeds["statement"]["complete_through"]) < due:
                    verdict, reason = "unavailable", "statement_feed_incomplete"
                else:
                    verdict, reason = "discrepancy", "missing_posting_after_complete_window"
                break
        if verdict is None:
            latest_post_date = max(instant(row["statement_posted_at"]).astimezone(zone).date()
                                   for row in statement)
            matched_closing = [row for row in closing
                               if row["reporting_date"] == latest_post_date.isoformat()]
            if not matched_closing:
                closing_due = deadline(latest_post_date,
                                       config["closing_window_business_days"], config)
                if local_as_of <= closing_due:
                    verdict, reason = "timing_difference", "closing_window_open"
                else:
                    verdict, reason = "unavailable", "closing_balance_unavailable"
            elif len(matched_closing) != 1:
                verdict, reason = "discrepancy", "duplicate_closing_balance"
            else:
                difference = details["closing_difference_minor"]
                period_end = datetime.combine(latest_post_date, time(23, 59, 59), zone)
                if instant(matched_closing[0]["observed_at"]).astimezone(zone) < period_end:
                    verdict, reason = "unavailable", "closing_period_not_final"
                elif not covers_day(feeds["statement"], latest_post_date, zone):
                    verdict, reason = "unavailable", "statement_feed_incomplete"
                elif not covers_day(feeds["closing"], latest_post_date, zone):
                    verdict, reason = "unavailable", "closing_feed_incomplete"
                elif difference:
                    verdict, reason = "discrepancy", "closing_balance_mismatch"
                elif not covers_day(
                        feeds["settlement"],
                        max(instant(row["settled_at"]).astimezone(zone).date()
                            for row in settlement), zone):
                    verdict, reason = "unavailable", "settlement_feed_incomplete"
                elif any(row.get("queue_enabled") for row in trace["instructions"]) and (
                        not queue or not covers_day(feeds["queue"],
                                       max(instant(row["at"]).astimezone(zone).date()
                                           for row in queue), zone)):
                    verdict, reason = "unavailable", "queue_feed_incomplete"
                elif not feeds["ledger"]["available"]:
                    verdict, reason = "unavailable", "ledger_feed_unavailable"
                elif not ledger or not covers_day(
                        feeds["ledger"],
                        max(instant(row["occurred_at"]).astimezone(zone).date()
                            for row in ledger), zone):
                    verdict, reason = "unavailable", "ledger_feed_incomplete"
                else:
                    ledgers_by_instruction = {
                        instruction_id: Counter(row["kind"] for row in ledger
                                                if row["instruction_id"] == instruction_id)
                        for instruction_id in instructions}
                    for instruction_id, instruction in instructions.items():
                        kinds = ledgers_by_instruction[instruction_id]
                        paid = any(row["instruction_id"] == instruction_id
                                   for row in settlement)
                        failed = any(row["kind"] == "failed" and row.get("final") is True
                                     and row["instruction_id"] == instruction_id
                                     for row in queue)
                        if (paid and (kinds["HOLD"] != 1 or kinds["DEBIT"] != 1
                                      or kinds["RELEASE"] != 0)
                                or failed and (kinds["HOLD"] != 1 or kinds["RELEASE"] != 1
                                               or kinds["DEBIT"] != 0)):
                            verdict, reason = "discrepancy", "ledger_lifecycle_mismatch"
                    if verdict is not None:
                        pass
                    elif details["ledger_ending_minor"] != matched_closing[0]["amount_minor"]:
                        verdict, reason = "discrepancy", "ledger_closing_mismatch"
                    else:
                        verdict, reason = "reconciled", "statement_and_balance_agree"
    return {"case_id": trace["case_id"], "as_of": as_of_text, "verdict": verdict,
            "reason": reason, "additional_findings": sorted(set(reasons)),
            "details": details, "visible": feeds,
            "posting_deadlines": {
                row["instruction_id"]: deadline(
                    instant(row["settled_at"]).astimezone(zone).date(),
                    config["posting_window_business_days"], config).isoformat()
                for row in settlement}}
