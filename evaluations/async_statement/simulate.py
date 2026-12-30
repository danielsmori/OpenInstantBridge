"""Independent, deterministic synthetic source streams; no vendor calls."""
from copy import deepcopy

T = {
    "tue_settle": "2026-12-22T09:30:00-05:00",
    "wed_post": "2026-12-23T11:00:00-05:00",
    "thu_report": "2026-12-24T09:00:00-05:00",
    "thu_close": "2026-12-24T09:30:00-05:00",
    "mon_close": "2026-12-28T09:00:00-05:00",
    "thu_late_settle": "2026-12-24T21:00:00-05:00",
    "mon_post": "2026-12-28T14:00:00-05:00",
    "tue_report": "2026-12-29T09:00:00-05:00",
    "tue_close": "2026-12-29T09:30:00-05:00",
}


def settlement(suffix, instruction="I-1", when=None):
    time = when or T["tue_settle"]
    return {"settlement_id": "SET-" + suffix, "instruction_id": instruction,
            "amount_minor": 10000, "currency": "USD", "rail": "RTP",
            "settled_at": time, "observed_at": time}


def posting(suffix, instruction="I-1", when=None, direction="DEBIT", amount=10000,
            observed=None):
    return {"posting_id": "POST-" + suffix, "account_id": "ACCOUNT-1",
            "instruction_id": instruction, "direction": direction,
            "amount_minor": amount, "currency": "USD",
            "statement_posted_at": when or T["wed_post"],
            "observed_at": observed or T["thu_report"]}


def closing(suffix, date="2026-12-23", amount=90000, observed=None):
    return {"closing_id": "CLOSE-" + suffix, "account_id": "ACCOUNT-1",
            "reporting_date": date, "amount_minor": amount, "currency": "USD",
            "observed_at": observed or T["thu_close"]}


def ledger(suffix, kind, instruction="I-1", amount=10000, when=None):
    time = when or T["tue_settle"]
    return {"event_id": "LEDGER-" + suffix, "account_id": "ACCOUNT-1",
            "instruction_id": instruction, "kind": kind, "amount_minor": amount,
            "currency": "USD", "occurred_at": time, "observed_at": time}


def queue(suffix, kind, when, instruction="I-1", **fields):
    return {"event_id": "QUEUE-" + suffix, "instruction_id": instruction,
            "kind": kind, "at": when, "observed_at": when, **fields}


def feed(at, complete_through=None, available=True):
    return {"observed_at": at, "available": available,
            "complete_through": complete_through}


def make_case(case_id):
    """Statement rows below are authored explicitly, never made from ledger rows."""
    trace = {
        "case_id": case_id, "source": "invented-local-synthetic-streams",
        "account_id": "ACCOUNT-1", "opening_balance_minor": 100000,
        "currency": "USD",
        "instructions": [{"id": "I-1", "amount_minor": 10000, "currency": "USD",
                          "rail": "RTP"}],
        "settlements": [settlement("1")],
        "statement_postings": [posting("1")],
        "closing_balances": [closing("1")],
        "ledger_events": [ledger("H1", "HOLD"), ledger("D1", "DEBIT")],
        "queue_events": [],
        "feed_observations": {
            "settlement": [
                feed("2026-12-22T09:31:00-05:00", "2026-12-22T09:30:00-05:00"),
                feed(T["thu_report"], "2026-12-23T23:59:59-05:00")],
            "statement": [feed(T["thu_report"], "2026-12-23T23:59:59-05:00")],
            "closing": [feed(T["thu_close"], "2026-12-23T23:59:59-05:00")],
            "ledger": [
                feed("2026-12-22T09:31:00-05:00", "2026-12-22T09:30:00-05:00"),
                feed(T["thu_report"], "2026-12-23T23:59:59-05:00")],
            "queue": [
                feed("2026-12-22T09:31:00-05:00", "2026-12-22T09:30:00-05:00"),
                feed(T["thu_report"], "2026-12-23T23:59:59-05:00")],
        },
    }
    if case_id == "R01_settled_before_posting":
        return trace
    if case_id == "R02_holiday_boundary":
        trace["settlements"] = [settlement("1", when=T["thu_late_settle"])]
        trace["statement_postings"] = [posting("1", when=T["mon_post"],
                                               observed=T["tue_report"])]
        trace["closing_balances"] = [closing("1", date="2026-12-28",
                                              observed=T["tue_close"])]
        trace["ledger_events"] = [
            ledger("H1", "HOLD", when=T["thu_late_settle"]),
            ledger("D1", "DEBIT", when=T["thu_late_settle"])]
        trace["feed_observations"]["settlement"] = [
            feed("2026-12-24T21:01:00-05:00", "2026-12-24T21:00:00-05:00"),
            feed(T["tue_report"], "2026-12-28T23:59:59-05:00")]
        trace["feed_observations"]["statement"] = [
            feed("2026-12-28T08:00:00-05:00", "2026-12-24T23:59:59-05:00"),
            feed(T["tue_report"], "2026-12-28T23:59:59-05:00")]
        trace["feed_observations"]["closing"] = [
            feed(T["tue_close"], "2026-12-28T23:59:59-05:00")]
        trace["feed_observations"]["ledger"] = [
            feed("2026-12-24T21:01:00-05:00", "2026-12-24T21:00:00-05:00"),
            feed(T["tue_report"], "2026-12-28T23:59:59-05:00")]
        return trace
    if case_id == "R03_closing_late":
        trace["closing_balances"][0]["observed_at"] = T["mon_close"]
        trace["feed_observations"]["closing"] = [
            feed(T["mon_close"], "2026-12-23T23:59:59-05:00")]
        return trace
    if case_id == "R04_missing_post_complete_feed":
        trace["statement_postings"] = []
        trace["closing_balances"] = []
        return trace
    if case_id == "R05_queued_retry_succeeds":
        trace["instructions"][0]["queue_enabled"] = True
        trace["settlements"] = [settlement("1", when="2026-12-22T11:01:00-05:00")]
        trace["ledger_events"] = [
            ledger("H1", "HOLD", when="2026-12-22T09:00:00-05:00"),
            ledger("D1", "DEBIT", when="2026-12-22T11:01:00-05:00")]
        trace["queue_events"] = [
            queue("1", "queued", "2026-12-22T09:00:00-05:00", rail="RTP",
                  queued_until="2026-12-22T12:00:00-05:00"),
            queue("2", "replacement_requested", "2026-12-22T10:00:00-05:00"),
            queue("3", "replacement_blocked", "2026-12-22T10:01:00-05:00"),
            queue("4", "auto_retry", "2026-12-22T11:00:00-05:00", rail="RTP"),
            queue("5", "completed", "2026-12-22T11:01:00-05:00", final=True, rail="RTP")]
        trace["feed_observations"]["queue"] = [
            feed("2026-12-22T09:00:00-05:00", "2026-12-22T09:00:00-05:00"),
            feed(T["thu_report"], "2026-12-23T23:59:59-05:00")]
        trace["feed_observations"]["settlement"] = [
            feed("2026-12-22T09:00:00-05:00", "2026-12-22T09:00:00-05:00"),
            feed(T["thu_report"], "2026-12-23T23:59:59-05:00")]
        return trace
    if case_id == "R06_queue_expires_authorized_replacement":
        trace["instructions"][0]["queue_enabled"] = True
        trace["instructions"].append({"id": "I-2", "amount_minor": 10000,
                                      "currency": "USD", "rail": "RTP",
                                      "replaces": "I-1"})
        trace["settlements"] = [settlement("2", "I-2",
                                            "2026-12-22T12:36:00-05:00")]
        trace["statement_postings"] = [posting("2", "I-2")]
        trace["ledger_events"] = [
            ledger("H1", "HOLD", when="2026-12-22T09:00:00-05:00"),
            ledger("R1", "RELEASE", when="2026-12-22T12:01:00-05:00"),
            ledger("H2", "HOLD", "I-2", when="2026-12-22T12:35:00-05:00"),
            ledger("D2", "DEBIT", "I-2", when="2026-12-22T12:36:00-05:00")]
        trace["queue_events"] = [
            queue("1", "queued", "2026-12-22T09:00:00-05:00", rail="RTP",
                  queued_until="2026-12-22T12:00:00-05:00"),
            queue("2", "replacement_requested", "2026-12-22T10:00:00-05:00"),
            queue("3", "replacement_blocked", "2026-12-22T10:01:00-05:00"),
            queue("4", "failed", "2026-12-22T12:01:00-05:00",
                  final=True, reason="queue_expired", rail="RTP"),
            queue("5", "replacement_approved", "2026-12-22T12:30:00-05:00",
                  instruction="I-2", original_instruction="I-1",
                  authority="synthetic-operator"),
            queue("6", "replacement_submitted", "2026-12-22T12:35:00-05:00",
                  instruction="I-2", original_instruction="I-1", rail="RTP"),
            queue("7", "completed", "2026-12-22T12:36:00-05:00",
                  instruction="I-2", final=True, rail="RTP")]
        trace["feed_observations"]["queue"] = [
            feed("2026-12-22T09:00:00-05:00", "2026-12-22T09:00:00-05:00"),
            feed(T["thu_report"], "2026-12-23T23:59:59-05:00")]
        trace["feed_observations"]["settlement"] = [
            feed("2026-12-22T09:00:00-05:00", "2026-12-22T09:00:00-05:00"),
            feed(T["thu_report"], "2026-12-23T23:59:59-05:00")]
        return trace
    if case_id == "R07_incomplete_post_feed":
        trace["statement_postings"] = []
        trace["closing_balances"] = []
        trace["feed_observations"]["statement"] = [
            feed(T["thu_report"], "2026-12-22T23:59:59-05:00")]
        return trace
    if case_id == "R08_duplicate_offset_credit":
        trace["settlements"].append(settlement("2", when="2026-12-22T09:31:00-05:00"))
        trace["statement_postings"] = [
            posting("1"), posting("2", when="2026-12-23T11:01:00-05:00"),
            posting("OFFSET", instruction=None, direction="CREDIT")]
        trace["ledger_events"] = [
            ledger("H1", "HOLD"), ledger("D1", "DEBIT"),
            ledger("D2", "DEBIT", when="2026-12-22T09:31:00-05:00"),
            ledger("C1", "CREDIT", instruction=None)]
        return trace
    if case_id == "R09_closing_balance_mismatch":
        trace["closing_balances"][0]["amount_minor"] = 89700
        return trace
    if case_id == "R10_settlement_feed_unavailable":
        trace["feed_observations"]["settlement"] = [
            feed(T["thu_report"], available=False)]
        return trace
    raise ValueError("unknown frozen case: " + case_id)
