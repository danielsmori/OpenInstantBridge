"""Independent standard-library solution to the frozen synthetic report task."""

import argparse
import json
import re
from pathlib import Path

REQUIRED = {"case_id", "scenario", "repetition", "correlation_key", "currency",
            "event_id", "event_type", "source", "phase", "operation", "complete",
            "time_basis", "time_value", "source_ref"}
OPTIONAL = {"amount_minor", "count", "state"}
CHECKS = ("final_balance", "missing_posting", "extra_submission")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def insist(condition, message):
    if not condition:
        raise ValueError(message)


def report(export, mapping, expectations, alerts):
    insist(export.get("schema") == "generic-export-v1" and
           mapping.get("schema") == "generic-mapping-v1", "unsupported input schema")
    insist(set(export) == {"schema", "dataset_id", "source_revision", "records"}, "export fields")
    columns = mapping["fields"]
    insist(set(mapping) == {"schema", "fields"} and set(columns) == REQUIRED | OPTIONAL,
           "mapping fields")
    insist(len(set(columns.values())) == len(columns) and all(
           isinstance(v, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", v)
           for v in columns.values()), "invalid mapping columns")
    insist(expectations.get("schema") == "provider-evaluation-v1" and
           alerts.get("schema") == "provider-evaluation-v1" and
           export["dataset_id"] == expectations.get("dataset_id") == alerts.get("dataset_id"),
           "dataset or schema mismatch")
    insist(isinstance(export["records"], list) and len(export["records"]) <= 10000,
           "record limit")
    cases = {}
    for row in export["records"]:
        insist(isinstance(row, dict) and set(row) <= set(columns.values()), "unknown export field")
        event = {key: row.get(column) for key, column in columns.items()}
        insist(all(event[k] is not None for k in REQUIRED), "missing required field")
        case_id = event["case_id"]
        insist(isinstance(case_id, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}", case_id),
               "invalid case identifier")
        insist(event["currency"] == "USD" and event["phase"] == "terminal" and
               event["time_basis"] == "simulated_tick" and type(event["time_value"]) is int and
               type(event["complete"]) is bool, "unsupported event")
        fingerprint = tuple(event[k] for k in ("scenario", "repetition", "correlation_key", "currency"))
        entry = cases.setdefault(case_id, {"fingerprint": fingerprint, "events": []})
        insist(entry["fingerprint"] == fingerprint, "conflicting case metadata")
        insist(event["event_id"] not in {x["event_id"] for x in entry["events"]},
               "duplicate event")
        entry["events"].append(event)
    feeds = {x["case_id"]: x for x in alerts["feeds"]}
    insist(len(feeds) == len(alerts["feeds"]) and set(feeds) == set(cases), "alert feed coverage")
    insist(all(f["status"] == "complete" and not f["alerts"] for f in feeds.values()),
           "unsupported alert feed")
    units = {}
    for unit in expectations["units"]:
        key = (unit["case_id"], unit["check"])
        insist(unit["case_id"] in cases and unit["check"] in CHECKS and key not in units,
               "invalid assessment unit")
        insist(unit["trigger_phase"] == unit["window_end_phase"] == "terminal", "unsupported window")
        units[key] = unit
    insist(len(units) == len(cases) * len(CHECKS), "assessment coverage")

    def one(events, kind, source, operation):
        found = [e for e in events if e["event_type"] == kind and e["source"] == source
                 and e["operation"] == operation]
        return found[0] if len(found) == 1 and found[0]["complete"] else None

    result = []
    for case_id, entry in sorted(cases.items()):
        events = entry["events"]
        bridge = one(events, "balance", "bridge", "account")
        core = one(events, "balance", "core", "account")
        if bridge and core and type(bridge["amount_minor"]) is int and type(core["amount_minor"]) is int:
            b, c = bridge["amount_minor"], core["amount_minor"]
            financial = {"verdict": "agree" if b == c else "mismatch", "bridge_minor": b,
                         "core_minor": c, "bridge_minus_core_minor": b - c, "currency": "USD"}
        else:
            financial = {"verdict": "undetermined", "bridge_minor": None,
                         "core_minor": None, "bridge_minus_core_minor": None, "currency": "USD"}
        posting = one(events, "posting", "core", "payment")
        submission = one(events, "submission", "rail", "payment")
        observed = {
            "final_balance": ("undetermined" if financial["verdict"] == "undetermined" else
                              "issue" if financial["verdict"] == "mismatch" else "clean"),
            "missing_posting": ("undetermined" if posting is None or type(posting["count"]) is not int
                                else "issue" if posting["count"] < units[(case_id, "missing_posting")]["reference_count"]
                                else "clean"),
            "extra_submission": ("undetermined" if submission is None or type(submission["count"]) is not int
                                 else "issue" if submission["count"] > 1 else "clean")}
        for check in CHECKS:
            expected = units[(case_id, check)]["expected"]
            insist(expected == observed[check], f"{case_id} {check}: contradictory expectation")
        outcome = one(events, "outcome", "bridge", "account")
        result.append({"case_id": case_id, "transaction_outcome":
                       outcome["state"] if outcome and outcome.get("state") else "undetermined",
                       "financial_effect": financial, "observed_checks": observed,
                       "alert_feed_status": feeds[case_id]["status"]})
    return {"schema": "standalone-report-v1", "dataset_id": export["dataset_id"], "cases": result}


def main():
    parser = argparse.ArgumentParser()
    for name in ("export", "mapping", "expectations", "alerts", "output"):
        parser.add_argument(name)
    args = parser.parse_args()
    try:
        value = report(*(load(getattr(args, name)) for name in
                         ("export", "mapping", "expectations", "alerts")))
        Path(args.output).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"standalone failed: {exc}\n")


if __name__ == "__main__":
    main()
