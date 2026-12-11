#!/usr/bin/env python3
"""Assess routing, final balances, and evidence independently; fail closed.

Usage: python3 evaluate.py FIXTURE RAW_DIRECTORY OUTPUT_JSON
The output path also determines a separate completeness-control.json path.
"""
import copy
import json
import sys
from collections import Counter
from pathlib import Path


def integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def expected_decisions(fixture, policy, case):
    table = fixture["expected_before_observation"][case]
    expected = list(table.get(policy, table.get("all", [])))
    if case != "online_control":
        expected.append(fixture["expected_recovery_probe"][policy])
    return expected


def assess(trace, fixture):
    policy, case = trace.get("policy"), trace.get("case")
    result = {"run_id": trace.get("run_id"), "policy": policy, "case": case,
              "currency": trace.get("currency"), "routing": {}, "balance": {}, "evidence": {}}
    routing_missing, balance_missing, integrity_errors = [], [], []
    if trace.get("currency") != fixture["currency"]:
        routing_missing.append("currency")
        balance_missing.append("currency")
    steps = trace.get("steps")
    if not isinstance(steps, list):
        steps = []
        routing_missing.append("steps")
        balance_missing.append("steps")
    if any(not isinstance(row, dict) for row in steps):
        balance_missing.append("structured recovery observations")
    names = [row.get("sequence") for row in steps if isinstance(row, dict)]
    if len(names) != len(set(names)):
        routing_missing.append("unique step sequence")
        balance_missing.append("unique step sequence")
    by_name = {row.get("sequence"): row for row in steps if isinstance(row, dict)}
    order_spec = fixture["required_observations"][case]
    required_order = order_spec.get(policy, order_spec.get("all"))
    terminal_observation = required_order[-1]
    if names != required_order:
        balance_missing.append("ordered recovery observations")
        for name in required_order:
            if name not in by_name:
                balance_missing.append(name)
    if names and names[-1] != terminal_observation:
        balance_missing.append(f"terminal observation: {terminal_observation}")
    decision_names = ["send_1", "send_2"] + ([] if case == "online_control" else ["recovery_probe"])
    observed = []
    for name in decision_names:
        row = by_name.get(name)
        if not isinstance(row, dict):
            routing_missing.append(name)
            continue
        for key in ("http_status", "rail_attempts", "debit_rows", "window_open",
                    "pending", "bridge_available_minor"):
            if row.get(key) is None:
                routing_missing.append(f"{name}.{key}")
        status = row.get("http_status")
        if not integer(status):
            continue
        if status == 200:
            payment = row.get("payment_status")
            if payment is None:
                routing_missing.append(f"{name}.payment_status")
                continue
            if payment == "RJCT" and row.get("reason") is None:
                routing_missing.append(f"{name}.reason")
                continue
            observed.append(f"{payment}:{row['reason']}" if payment == "RJCT" else payment)
        else:
            observed.append(f"HTTP:{status}")
    expected = expected_decisions(fixture, policy, case)
    routing_complete = not routing_missing and len(observed) == len(decision_names)
    result["routing"] = {"evidence": "complete" if routing_complete else "incomplete",
                         "verdict": ("expected" if observed == expected else "unexpected")
                         if routing_complete else "undetermined",
                         "expected": expected, "observed": observed,
                         "missing": sorted(set(routing_missing))}

    # A preceding snapshot is never a substitute for the scenario's terminal
    # recovery observation, even if its numeric balances happen to match.
    final = by_name.get(terminal_observation, {}) if names == required_order else {}
    bridge, core = final.get("bridge_available_minor"), final.get("core_available_minor")
    if not integer(bridge):
        balance_missing.append("final.bridge_available_minor")
    if not integer(core):
        balance_missing.append("final.core_available_minor")
    posted_ids = trace.get("posted_once_transaction_ids")
    if not isinstance(posted_ids, list) or not all(isinstance(x, str) for x in posted_ids):
        balance_missing.append("posted_once_transaction_ids")
        posted_ids = []
    elif len(posted_ids) != len(set(posted_ids)):
        integrity_errors.append("duplicate synthetic-core posting ID")
    if any(not x.endswith(("-S1", "-S2", "-S3")) for x in posted_ids):
        integrity_errors.append("unrecognized synthetic-core posting ID")
    if not balance_missing:
        posted = sum(30000 if x.endswith("-S1") else 25000 for x in posted_ids)
        external = fixture["external_debit_minor"] if case == "external_debit_hidden" else 0
        expected_core = fixture["starting_available_minor"] - external - posted
        if core != expected_core:
            integrity_errors.append(f"synthetic-core arithmetic {core} != {expected_core}")
    last_decision = by_name.get(decision_names[-1], {})
    if routing_complete and integer(last_decision.get("rail_attempts")):
        expected_attempts = sum(x in ("ACSC", "HTTP:503") for x in observed)
        if last_decision["rail_attempts"] != expected_attempts:
            integrity_errors.append(f"rail attempts {last_decision['rail_attempts']} != {expected_attempts}")
    balance_complete = not balance_missing
    difference = bridge - core if balance_complete else None
    expected_difference = fixture["expected_final_bridge_minus_core_minor"][case][policy]
    result["balance"] = {
        "evidence": "complete" if balance_complete else "incomplete",
        "verdict": ("agree" if difference == 0 else "mismatch") if balance_complete else "undetermined",
        "terminal_observation": terminal_observation,
        "currency": trace.get("currency"), "bridge_final_minor": bridge if integer(bridge) else None,
        "synthetic_core_final_minor": core if integer(core) else None,
        "bridge_minus_core_minor": difference, "expected_bridge_minus_core_minor": expected_difference,
        "expected_difference_observed": difference == expected_difference if balance_complete else None,
        "missing": sorted(set(balance_missing))}
    if balance_complete and difference != expected_difference:
        integrity_errors.append(f"signed difference {difference} != expected {expected_difference}")
    # Recovery completeness affects balance evidence; a missing later recovery
    # step does not erase the independently recorded router decisions.
    result["evidence"] = {"routing": result["routing"]["evidence"],
                          "balance": result["balance"]["evidence"],
                          "overall": "complete" if routing_complete and balance_complete else "incomplete",
                          "integrity_errors": integrity_errors}
    return result


def verify(fixture, raw):
    policies = [x["id"] for x in fixture["policies"]]
    cases = fixture["cases"]
    repetitions = fixture["repetitions_per_case_policy"]
    expected_ids = {f"{policy}-{case}-{i}" for policy in policies for case in cases
                    for i in range(1, repetitions + 1)}
    results, errors = {}, []
    for path in sorted(raw.glob("*.json")):
        try:
            trace = json.loads(path.read_text())
            run_id = trace["run_id"]
            if run_id in results:
                errors.append(f"duplicate run_id: {run_id}")
            if path.name != f"{run_id}.json":
                errors.append(f"filename/run_id mismatch: {path.name} vs {run_id}")
            if run_id not in expected_ids:
                errors.append(f"unexpected run_id: {run_id}")
            if (trace.get("policy"), trace.get("case")) != tuple(run_id.rsplit("-", 1)[0].split("-", 1)):
                errors.append(f"run_id metadata mismatch: {run_id}")
            results[run_id] = assess(trace, fixture)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"unreadable trace {path.name}: {exc}")
    for missing in sorted(expected_ids - results.keys()):
        errors.append(f"missing run_id: {missing}")
    for run_id, result in sorted(results.items()):
        if result["evidence"]["overall"] != "complete":
            errors.append(f"incomplete evidence: {run_id}")
        if result["routing"]["verdict"] != "expected":
            errors.append(f"routing decision differs: {run_id}")
        if result["balance"]["expected_difference_observed"] is not True:
            errors.append(f"balance expectation differs: {run_id}")
        errors.extend(f"{run_id}: {e}" for e in result["evidence"]["integrity_errors"])
    mismatch_ids = {run_id for run_id, result in results.items()
                    if result["balance"]["verdict"] == "mismatch"}
    expected_mismatch_ids = {f"{policy}-offline_unknown-{i}"
                             for policy in ("capped", "uncapped")
                             for i in range(1, repetitions + 1)}
    if mismatch_ids != expected_mismatch_ids:
        errors.append(f"mismatch run IDs differ: {sorted(mismatch_ids)}")
    if any(results.get(run_id, {}).get("balance", {}).get("bridge_minus_core_minor") != 30000
           for run_id in expected_mismatch_ids):
        errors.append("one of six lost-confirmation traces is not USD +300.00")
    totals = {"routing": dict(Counter(x["routing"]["verdict"] for x in results.values())),
              "balance": dict(Counter(x["balance"]["verdict"] for x in results.values())),
              "evidence": dict(Counter(x["evidence"]["overall"] for x in results.values()))}
    return results, totals, errors


def money(minor, signed=False):
    if minor is None:
        return "undetermined"
    sign = "+" if signed and minor >= 0 else "-" if minor < 0 else ""
    value = abs(minor)
    return f"{sign}${value // 100:,}.{value % 100:02d}"


def render_table(results):
    lines = ["# Per-trace results", "",
             "Routing checks the expected router decisions and side-effect observations. "
             "Balance compares the final bridge and synthetic-core values. "
             "Evidence is reported separately for each conclusion. "
             "A complete balance mismatch is a valid experimental observation.", "",
             "| Trace | Terminal observation | Routing | Balance | Routing evidence | Balance evidence | "
             "Bridge | Synthetic core | Bridge minus core | Currency |",
             "|---|---|---|---|---|---|---:|---:|---:|---|" ]
    for run_id, result in sorted(results.items()):
        balance = result["balance"]
        lines.append(
            f"| [{run_id}](raw/{run_id}.json) | {balance['terminal_observation']} | "
            f"{result['routing']['verdict']} | "
            f"{balance['verdict']} | {result['routing']['evidence']} | "
            f"{balance['evidence']} | {money(balance['bridge_final_minor'])} | "
            f"{money(balance['synthetic_core_final_minor'])} | "
            f"{money(balance['bridge_minus_core_minor'], signed=True)} | {result['currency']} |"
        )
    return "\n".join(lines) + "\n"


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: evaluate.py FIXTURE RAW_DIRECTORY OUTPUT_JSON")
    fixture_path, raw, output = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    fixture = json.loads(fixture_path.read_text())
    if not raw.is_dir():
        raise SystemExit(f"raw trace directory missing: {raw}")
    results, totals, errors = verify(fixture, raw)
    control_source = raw / "capped-offline_unknown-1.json"
    if not control_source.is_file():
        errors.append("completeness control source trace missing")
        control = None
    else:
        trace = copy.deepcopy(json.loads(control_source.read_text()))
        for row in trace["steps"]:
            if row.get("sequence") == "send_2":
                row.pop("rail_attempts", None)
        control = assess(trace, fixture)
        if not (control["routing"]["verdict"] == "undetermined"
                and control["evidence"]["overall"] == "incomplete"):
            errors.append("incomplete control failed to produce undetermined routing")
    assessment = {"schema": "overnight-core-recovery-assessment-v2",
                  "fixture": str(fixture_path), "currency": fixture["currency"],
                  "totals": totals, "verification_errors": errors, "results": results}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(assessment, indent=2) + "\n")
    output.with_name("TRACE-RESULTS.md").write_text(render_table(results))
    output.with_name("completeness-control.json").write_text(json.dumps({
        "mutation": "removed send_2 rail_attempts from a copy; original trace preserved",
        "source_run_id": "capped-offline_unknown-1", "assessment": control}, indent=2) + "\n")
    print(json.dumps({"totals": totals, "verification_errors": errors,
                      "control_routing": control["routing"]["verdict"] if control else None}, sort_keys=True))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
