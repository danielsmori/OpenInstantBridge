"""Offline, one-to-one discrepancy/alert scoring. No network or middleware imports."""
from collections import Counter
from datetime import datetime

from model import (CHECKS, PHASES, SCHEMA, InputError, validate_alerts,
                   validate_expectations, validate_observations)


def one(case, kind, source, phase, operation):
    return [e for e in case["events"] if e["event_type"] == kind
            and e["source"] == source and e["phase"] == phase
            and e["operation"] == operation]


def observed_check(case, unit):
    """Infer financial issue from independent observations, never from alerts."""
    check, operation, phase = unit["check"], unit["operation"], unit["trigger_phase"]
    if check == "final_balance":
        bridge = one(case, "balance", "bridge", phase, operation)
        core = one(case, "balance", "core", phase, operation)
        if len(bridge) != 1 or len(core) != 1:
            return "undetermined", ["terminal bridge and core balances"]
        if not all(e["complete"] and "amount_minor" in e for e in bridge + core):
            return "undetermined", ["complete terminal balances"]
        return ("issue" if bridge[0]["amount_minor"] != core[0]["amount_minor"]
                else "clean"), []
    if check in ("missing_posting", "duplicate_posting"):
        posting = one(case, "posting", "core", phase, operation)
        if len(posting) != 1 or not posting[0]["complete"] or "count" not in posting[0]:
            return "undetermined", ["complete core posting count"]
        actual, reference = posting[0]["count"], unit["reference_count"]
        return ("issue" if (actual < reference if check == "missing_posting"
                            else actual > reference) else "clean"), []
    if check == "extra_submission":
        submissions = one(case, "submission", "rail", phase, operation)
        if len(submissions) != 1 or not submissions[0]["complete"] or "count" not in submissions[0]:
            return "undetermined", ["complete submission-attempt count"]
        return ("issue" if submissions[0]["count"] > 1 else "clean"), []
    if check == "unresolved_outcome":
        outcome = one(case, "outcome", "bridge", phase, operation)
        if len(outcome) != 1 or not outcome[0]["complete"] or "state" not in outcome[0]:
            return "undetermined", ["complete outcome at review trigger"]
        return ("clean" if outcome[0]["state"] in
                ("COMPLETED", "FAILED", "SETTLED", "REJECTED") else "issue"), []
    raise InputError(f"unknown check {check}")


def financial(case):
    bridge = one(case, "balance", "bridge", "terminal", "account")
    core = one(case, "balance", "core", "terminal", "account")
    if len(bridge) != 1 or len(core) != 1 or not all(
            e["complete"] and "amount_minor" in e for e in bridge + core):
        return {"verdict": "undetermined", "bridge_minor": None, "core_minor": None,
                "bridge_minus_core_minor": None, "currency": case["currency"],
                "missing": ["complete terminal bridge and core balance"]}
    b, c = bridge[0]["amount_minor"], core[0]["amount_minor"]
    return {"verdict": "agree" if b == c else "mismatch", "bridge_minor": b,
            "core_minor": c, "bridge_minus_core_minor": b-c, "currency": case["currency"],
            "missing": []}


def case_summary(case):
    outcomes = [e for e in case["events"] if e["event_type"] == "outcome" and e["complete"]]
    recoveries = [e for e in case["events"] if e["event_type"] == "recovery"
                  and e["phase"] == "terminal" and e["complete"]]
    state = next((e.get("state") for e in outcomes if e["phase"] == "terminal"), None)
    return {"case_id": case["case_id"], "scenario": case["scenario"],
            "repetition": case["repetition"], "transaction_outcome": state or "undetermined",
            "financial_effect": financial(case),
            "recovery": recoveries[0].get("state", "undetermined") if len(recoveries) == 1
                        else "undetermined",
            "evidence_complete": all(e["complete"] for e in case["events"])}


def comparable_delay(trigger, alert):
    first, second = trigger.get("time", {}), alert.get("time", {})
    if first.get("basis") != second.get("basis") or first.get("basis") == "none":
        return {"value": None, "unit": None, "reason": "incompatible_or_unavailable_time_basis"}
    if first["basis"] == "simulated_tick":
        difference = second["value"] - first["value"]
        return {"value": difference if difference >= 0 else None,
                "unit": "simulated_ticks" if difference >= 0 else None,
                "reason": None if difference >= 0 else "alert_precedes_observation"}
    a = datetime.fromisoformat(first["value"].replace("Z", "+00:00"))
    b = datetime.fromisoformat(second["value"].replace("Z", "+00:00"))
    difference = (b-a).total_seconds()
    return {"value": difference if difference >= 0 else None,
            "unit": "seconds" if difference >= 0 else None,
            "reason": None if difference >= 0 else "alert_precedes_observation"}


def trigger_event(case, unit):
    kind = {"final_balance": "balance", "missing_posting": "posting",
            "duplicate_posting": "posting", "extra_submission": "submission",
            "unresolved_outcome": "outcome"}[unit["check"]]
    source = {"final_balance": "core", "missing_posting": "core",
              "duplicate_posting": "core", "extra_submission": "rail",
              "unresolved_outcome": "bridge"}[unit["check"]]
    events = one(case, kind, source, unit["trigger_phase"], unit["operation"])
    return events[0] if len(events) == 1 else {"time": {"basis": "none", "value": None}}


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None,
            "display": f"{numerator}/{denominator}" if denominator else "unavailable"}


def summarize(rows):
    result = {}
    for check in ("all",) + CHECKS:
        subset = [r for r in rows if check == "all" or r["check"] == check]
        counts = Counter(r["classification"] for r in subset)
        tp, fn, fp, tn = (counts[k] for k in ("TP", "FN", "FP", "TN"))
        result[check] = {"TP": tp, "FN": fn, "FP": fp, "TN": tn,
                         "excluded": counts["undetermined"],
                         "recall": ratio(tp, tp+fn), "precision": ratio(tp, tp+fp),
                         "false_positive_rate": ratio(fp, fp+tn)}
    return result


def score(observations, expectations, alert_feeds):
    validate_observations(observations)
    cases = {c["case_id"]: c for c in observations["cases"]}
    validate_expectations(expectations, cases)
    validate_alerts(alert_feeds, cases)
    if not (observations["dataset_id"] == expectations["dataset_id"] == alert_feeds["dataset_id"]):
        raise InputError("dataset_id differs between observations, expectations and alerts")
    feeds = {feed["case_id"]: feed for feed in alert_feeds["feeds"]}
    remaining = {case_id: sorted(feed["alerts"], key=lambda a:
                 (PHASES.index(a["phase"]), str(a["time"]["value"]), a["alert_id"]))
                 for case_id, feed in feeds.items()}
    rows, duplicates, late, unmatched = [], [], [], []
    for unit in sorted(expectations["units"], key=lambda u:
                       (u["case_id"], u["operation"], u["check"], u["trigger_phase"])):
        case = cases[unit["case_id"]]
        observed, missing = observed_check(case, unit)
        if observed != "undetermined" and unit["expected"] != "undetermined" and observed != unit["expected"]:
            raise InputError(f"{unit['case_id']} {unit['check']}: expected fixture contradicts observations")
        feed = feeds.get(unit["case_id"], {"status": "missing", "alerts": []})
        candidates = [a for a in remaining.get(unit["case_id"], [])
                      if (a["correlation_key"] == case["correlation_key"]
                          and a["operation"] == unit["operation"] and a["check"] == unit["check"])]
        timely = [a for a in candidates if PHASES.index(unit["trigger_phase"])
                  <= PHASES.index(a["phase"]) <= PHASES.index(unit["window_end_phase"])]
        tardy = [a for a in candidates if PHASES.index(a["phase"]) > PHASES.index(unit["window_end_phase"])]
        for a in tardy:
            late.append({"case_id": unit["case_id"], "alert_id": a["alert_id"],
                         "check": unit["check"], "origin": a["origin"]})
            remaining[unit["case_id"]].remove(a)
        matched = timely[0] if timely else None
        if matched:
            remaining[unit["case_id"]].remove(matched)
        for a in timely[1:]:
            duplicates.append({"case_id": unit["case_id"], "alert_id": a["alert_id"],
                               "check": unit["check"], "origin": a["origin"]})
            remaining[unit["case_id"]].remove(a)
        complete = feed["status"] == "complete" and observed != "undetermined"
        if not complete or unit["expected"] == "undetermined":
            classification = "undetermined"
            reason = "alert_feed_" + feed["status"] if feed["status"] != "complete" else (
                "expected_evidence_unavailable" if unit["expected"] == "undetermined"
                else "observation_incomplete")
        else:
            classification = ("TP" if matched else "FN") if observed == "issue" else (
                "FP" if matched else "TN")
            reason = "timely_alert" if matched else "complete_feed_no_timely_alert"
        rows.append({"case_id": unit["case_id"], "operation": unit["operation"],
                     "check": unit["check"], "trigger_phase": unit["trigger_phase"],
                     "window_end_phase": unit["window_end_phase"], "expected": unit["expected"],
                     "observed": observed, "classification": classification, "reason": reason,
                     "missing": missing, "feed_status": feed["status"],
                     "matched_alert_id": matched["alert_id"] if matched else None,
                     "alert_origin": matched["origin"] if matched else None,
                     "delay": comparable_delay(trigger_event(case, unit), matched) if matched else
                              {"value": None, "unit": None, "reason": "no_timely_alert"},
                     "source_ref": unit["source_ref"]})
    for case_id, alerts in remaining.items():
        for alert in alerts:
            unmatched.append({"case_id": case_id, "alert_id": alert["alert_id"],
                              "check": alert["check"], "origin": alert["origin"]})
    case_results = [case_summary(cases[key]) for key in sorted(cases)]
    return {"schema": SCHEMA, "dataset_id": observations["dataset_id"],
            "source_revision": observations["source_revision"],
            "scope": "Offline analysis; alert origin is retained; no retrospective finding is a native alert",
            "cases": case_results, "assessment_units": rows, "metrics": summarize(rows),
            "duplicates": duplicates, "late": late, "unmatched": unmatched}
