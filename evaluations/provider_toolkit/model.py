"""Strict, data-only input contract for the offline provider evaluation kit."""
import json
import re
from pathlib import Path

SCHEMA = "provider-evaluation-v1"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
REF = re.compile(r"(?:evaluations|harness|docs)/[A-Za-z0-9._/-]{1,180}\Z")
PHASES = ("submission", "pending", "recovery", "terminal")
CHECKS = ("final_balance", "missing_posting", "duplicate_posting",
          "extra_submission", "unresolved_outcome")
SOURCES = ("bridge", "core", "ledger", "rail", "monitor", "processor")
EVENT_TYPES = ("balance", "posting", "submission", "outcome", "recovery")
FEED_STATUSES = ("complete", "incomplete", "missing")
ORIGINS = ("bridge_native", "provider_native", "external_supplied",
           "project_synthetic_control")
MAX_BYTES = 4_000_000


class InputError(ValueError):
    pass


def fail(where, message):
    raise InputError(f"{where}: {message}")


def fields(value, allowed, required, where):
    if not isinstance(value, dict):
        fail(where, "expected object")
    extra = set(value) - set(allowed)
    missing = set(required) - set(value)
    if extra or missing:
        fail(where, f"unexpected fields {sorted(extra)}; missing fields {sorted(missing)}")


def identifier(value, where):
    if not isinstance(value, str) or not ID.fullmatch(value):
        fail(where, "expected short pseudonymous identifier")


def source_ref(value, where):
    if not isinstance(value, str) or not REF.fullmatch(value) or ".." in value:
        fail(where, "expected repository-relative allowlisted source path")


def integer(value, where, nonnegative=False):
    if type(value) is not int or (nonnegative and value < 0):
        fail(where, "expected integer minor units or count")


def time(value, where):
    fields(value, ("basis", "value"), ("basis", "value"), where)
    basis, stamp = value["basis"], value["value"]
    if basis == "none" and stamp is None:
        return
    if basis == "simulated_tick":
        integer(stamp, where + ".value", nonnegative=True)
        return
    if basis == "wall_utc" and isinstance(stamp, str):
        from datetime import datetime, timezone
        try:
            parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if parsed.tzinfo is not None and parsed.utcoffset() == timezone.utc.utcoffset(parsed):
                return
        except ValueError:
            pass
    fail(where, "expected UTC timestamp, simulated integer tick, or unavailable time")


def validate_observations(data):
    fields(data, ("schema", "dataset_id", "source_revision", "cases"),
           ("schema", "dataset_id", "source_revision", "cases"), "observations")
    if data["schema"] != SCHEMA:
        fail("observations.schema", "unsupported version")
    identifier(data["dataset_id"], "observations.dataset_id")
    identifier(data["source_revision"], "observations.source_revision")
    if not isinstance(data["cases"], list) or len(data["cases"]) > 1000:
        fail("observations.cases", "expected at most 1000 cases")
    seen = set()
    for n, case in enumerate(data["cases"]):
        at = f"observations.cases[{n}]"
        fields(case, ("case_id", "scenario", "repetition", "correlation_key", "currency", "events"),
               ("case_id", "scenario", "repetition", "correlation_key", "currency", "events"), at)
        for key in ("case_id", "scenario", "correlation_key"):
            identifier(case[key], at + "." + key)
        if case["case_id"] in seen:
            fail(at + ".case_id", "duplicate identifier")
        seen.add(case["case_id"])
        integer(case["repetition"], at + ".repetition", nonnegative=True)
        if not isinstance(case["currency"], str) or not re.fullmatch(r"[A-Z]{3}", case["currency"]):
            fail(at + ".currency", "expected ISO-style three-letter currency")
        if not isinstance(case["events"], list) or len(case["events"]) > 1000:
            fail(at + ".events", "expected at most 1000 events")
        event_ids = set()
        for i, event in enumerate(case["events"]):
            ep = f"{at}.events[{i}]"
            fields(event, ("event_id", "event_type", "source", "phase", "operation",
                           "amount_minor", "count", "state", "currency", "complete", "time", "source_ref"),
                   ("event_id", "event_type", "source", "phase", "operation", "currency",
                    "complete", "time", "source_ref"), ep)
            identifier(event["event_id"], ep + ".event_id")
            identifier(event["operation"], ep + ".operation")
            if event["event_id"] in event_ids:
                fail(ep + ".event_id", "duplicate identifier")
            event_ids.add(event["event_id"])
            for key, allowed in (("event_type", EVENT_TYPES), ("source", SOURCES), ("phase", PHASES)):
                if event[key] not in allowed:
                    fail(ep + "." + key, f"expected one of {allowed}")
            if event["currency"] != case["currency"]:
                fail(ep + ".currency", "currency differs from case")
            if type(event["complete"]) is not bool:
                fail(ep + ".complete", "expected boolean")
            if "amount_minor" in event:
                integer(event["amount_minor"], ep + ".amount_minor")
            if "count" in event:
                integer(event["count"], ep + ".count", nonnegative=True)
            if "state" in event:
                identifier(event["state"], ep + ".state")
            time(event["time"], ep + ".time")
            source_ref(event["source_ref"], ep + ".source_ref")
    return data


def validate_expectations(data, case_ids):
    fields(data, ("schema", "dataset_id", "units"), ("schema", "dataset_id", "units"), "expectations")
    if data["schema"] != SCHEMA or not isinstance(data["units"], list):
        fail("expectations", "unsupported schema or units")
    seen = set()
    for n, unit in enumerate(data["units"]):
        at = f"expectations.units[{n}]"
        fields(unit, ("case_id", "operation", "check", "expected", "trigger_phase",
                      "window_end_phase", "source_ref", "reason", "reference_count"),
               ("case_id", "operation", "check", "expected", "trigger_phase",
                "window_end_phase", "source_ref", "reason"), at)
        if unit["case_id"] not in case_ids:
            fail(at + ".case_id", "unmatched case")
        identifier(unit["operation"], at + ".operation")
        if unit["check"] not in CHECKS or unit["expected"] not in ("issue", "clean", "undetermined"):
            fail(at, "invalid check or expected result")
        if unit["check"] in ("missing_posting", "duplicate_posting"):
            if "reference_count" not in unit:
                fail(at, "posting check requires reference_count")
            integer(unit["reference_count"], at + ".reference_count", nonnegative=True)
        elif "reference_count" in unit:
            fail(at, "reference_count applies only to posting checks")
        if unit["trigger_phase"] not in PHASES or unit["window_end_phase"] not in PHASES:
            fail(at, "invalid observation window")
        if PHASES.index(unit["window_end_phase"]) < PHASES.index(unit["trigger_phase"]):
            fail(at, "window ends before trigger")
        source_ref(unit["source_ref"], at + ".source_ref")
        identifier(unit["reason"], at + ".reason")
        key = (unit["case_id"], unit["operation"], unit["check"], unit["trigger_phase"])
        if key in seen:
            fail(at, "duplicate assessment unit")
        seen.add(key)
    return data


def validate_alerts(data, case_ids):
    fields(data, ("schema", "dataset_id", "feeds"), ("schema", "dataset_id", "feeds"), "alerts")
    if data["schema"] != SCHEMA or not isinstance(data["feeds"], list):
        fail("alerts", "unsupported schema or feeds")
    seen_cases, seen_alerts = set(), set()
    for n, feed in enumerate(data["feeds"]):
        at = f"alerts.feeds[{n}]"
        fields(feed, ("case_id", "status", "alerts"), ("case_id", "status", "alerts"), at)
        if feed["case_id"] not in case_ids or feed["case_id"] in seen_cases:
            fail(at + ".case_id", "unmatched or duplicate case")
        seen_cases.add(feed["case_id"])
        if feed["status"] not in FEED_STATUSES or not isinstance(feed["alerts"], list):
            fail(at, "invalid feed status or alerts list")
        if feed["status"] == "missing" and feed["alerts"]:
            fail(at, "missing feed cannot contain alerts")
        for i, alert in enumerate(feed["alerts"]):
            ap = f"{at}.alerts[{i}]"
            fields(alert, ("alert_id", "correlation_key", "operation", "check", "phase",
                           "origin", "time", "source_ref"),
                   ("alert_id", "correlation_key", "operation", "check", "phase",
                    "origin", "time", "source_ref"), ap)
            for key in ("alert_id", "correlation_key", "operation"):
                identifier(alert[key], ap + "." + key)
            if alert["alert_id"] in seen_alerts:
                fail(ap + ".alert_id", "duplicate identifier")
            seen_alerts.add(alert["alert_id"])
            if alert["check"] not in CHECKS or alert["phase"] not in PHASES or alert["origin"] not in ORIGINS:
                fail(ap, "invalid check, phase or origin")
            time(alert["time"], ap + ".time")
            source_ref(alert["source_ref"], ap + ".source_ref")
    # An absent case feed is missing evidence, not a complete empty feed.
    return data


def read_json(path):
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        fail(str(path), "file exceeds 4 MB input limit")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        fail(str(path), f"invalid UTF-8 JSON: {exc}")


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")
