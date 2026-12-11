#!/usr/bin/env python3
"""Evaluate immutable router traces against the predeclared fixture.

Usage: python3 evaluations/overnight-core-recovery/evaluate.py \
  evaluations/overnight-core-recovery/fixture.json target/overnight-core-recovery/raw \
  target/overnight-core-recovery/assessment.json
"""
import json
import sys
from collections import Counter
from pathlib import Path


def decide(trace, fixture):
    steps = {step["sequence"]: step for step in trace["steps"]}
    names = ["send_1", "send_2"] + ([] if trace["case"] == "online_control" else ["recovery_probe"])
    for name in names:
        row = steps.get(name)
        if row is None or any(row.get(field) is None for field in
                           ("http_status", "bridge_available_minor", "core_available_minor",
                            "rail_attempts", "debit_rows", "window_open", "pending")):
            return {"verdict": "undetermined", "reason": f"missing required {name} observation"}
        if row["http_status"] == 200 and row.get("payment_status") is None:
            return {"verdict": "undetermined", "reason": f"missing {name} payment status"}
        if row.get("payment_status") == "RJCT" and row.get("reason") is None:
            return {"verdict": "undetermined", "reason": f"missing {name} rejection reason"}
    policy, case = trace["policy"], trace["case"]
    expected = fixture["expected_before_observation"][case].get(
        policy, fixture["expected_before_observation"][case].get("all"))
    actual = []
    for name in names:
        row = steps[name]
        if row["http_status"] != 200:
            actual.append(f"HTTP:{row['http_status']}")
        else:
            value = row["payment_status"]
            actual.append(f"{value}:{row['reason']}" if value == "RJCT" else value)
    if trace["case"] != "online_control":
        expected = expected + [fixture["expected_recovery_probe"][policy]]
    if actual != expected:
        return {"verdict": "fail", "reason": "decision mismatch", "expected": expected, "actual": actual}

    ids = trace.get("posted_once_transaction_ids")
    if ids is None or len(ids) != len(set(ids)):
        return {"verdict": "undetermined", "reason": "missing or duplicate synthetic core posting IDs"}
    final = trace["steps"][-1]
    if any(final.get(k) is None for k in ("core_available_minor", "bridge_available_minor", "rail_attempts")):
        return {"verdict": "undetermined", "reason": "missing final balance or rail observation"}
    posted = sum(30000 if ident.endswith("-S1") else 25000 for ident in ids)
    external = fixture["external_debit_minor"] if case == "external_debit_hidden" else 0
    expected_core = fixture["starting_available_minor"] - external - posted
    if final["core_available_minor"] != expected_core:
        return {"verdict": "fail", "reason": "synthetic core arithmetic mismatch",
                "expected_core_minor": expected_core, "actual_core_minor": final["core_available_minor"]}
    expected_attempts = sum(value in ("ACSC", "HTTP:503") for value in actual)
    if final["rail_attempts"] != expected_attempts:
        return {"verdict": "fail", "reason": "rail attempt count mismatch",
                "expected_attempts": expected_attempts, "actual_attempts": final["rail_attempts"]}
    return {"verdict": "pass", "expected": expected, "actual": actual,
            "core_final_minor": expected_core, "bridge_final_minor": final["bridge_available_minor"],
            "rail_attempts": final["rail_attempts"], "window_open": final["window_open"],
            "pending": final["pending"], "trace": trace["run_id"] + ".json"}


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: evaluate.py FIXTURE RAW_DIRECTORY OUTPUT_JSON")
    fixture = json.loads(Path(sys.argv[1]).read_text())
    raw = Path(sys.argv[2])
    results = {}
    for path in sorted(raw.glob("*.json")):
        trace = json.loads(path.read_text())
        results[trace["run_id"]] = decide(trace, fixture)
    totals = Counter(result["verdict"] for result in results.values())
    assessment = {"schema": "overnight-core-recovery-assessment-v1", "fixture": str(sys.argv[1]),
                  "totals": dict(totals), "results": results}
    Path(sys.argv[3]).write_text(json.dumps(assessment, indent=2) + "\n")
    print(json.dumps(dict(totals), sort_keys=True))
    if len(results) != 3 * len(fixture["policies"]) * len(fixture["cases"]) or totals.get("fail", 0):
        raise SystemExit(1)
    # Completeness control uses a copy; the original trace remains untouched.
    first = json.loads(next(iter(sorted(raw.glob("*.json")))).read_text())
    first["steps"] = [dict(step) for step in first["steps"]]
    for step in first["steps"]:
        if step["sequence"] == "send_2":
            step.pop("rail_attempts", None)
    control = decide(first, fixture)
    control_path = Path(sys.argv[3]).with_name("completeness-control.json")
    control_path.write_text(json.dumps({"mutation": "removed send_2 rail_attempts from a copy",
                                        "source_run_id": first["run_id"], "assessment": control}, indent=2) + "\n")
    if control["verdict"] != "undetermined":
        raise SystemExit("completeness control did not become undetermined")


if __name__ == "__main__":
    main()
