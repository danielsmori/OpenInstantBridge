"""Deterministically materialize the predeclared synthetic comparison inputs."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "fixtures"
REF = "evaluations/reuse_comparison/fixtures/export-a.json"
FIELDS = ("case_id", "scenario", "repetition", "correlation_key", "currency",
          "event_id", "event_type", "source", "phase", "operation", "complete",
          "time_basis", "time_value", "source_ref", "amount_minor", "count", "state")


def write(name, value):
    path = OUT / name
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def main():
    OUT.mkdir(exist_ok=True)
    rows = []
    for case, core, submissions in (("clean", 100000, 1), ("mismatch", 70000, 1),
                                    ("missing_core", None, 1), ("duplicate", 100000, 2)):
        events = [("balance", "bridge", "account", "amount_minor", 100000)]
        if core is not None:
            events.append(("balance", "core", "account", "amount_minor", core))
        events += [("posting", "core", "payment", "count", 1),
                   ("submission", "rail", "payment", "count", submissions),
                   ("outcome", "bridge", "account", "state", "COMPLETED")]
        for tick, (kind, source, operation, field, value) in enumerate(events, 1):
            row = {"case_id": case, "scenario": "synthetic_reuse", "repetition": 1,
                   "correlation_key": case, "currency": "USD",
                   "event_id": f"{case}.{kind}.{source}.{operation}", "event_type": kind,
                   "source": source, "phase": "terminal", "operation": operation,
                   "complete": True, "time_basis": "simulated_tick", "time_value": tick,
                   "source_ref": REF, field: value}
            rows.append(row)
    base = {"schema": "generic-export-v1", "dataset_id": "reuse-synthetic-v1",
            "source_revision": "synthetic-v1", "records": rows}
    write("export-a.json", base)
    write("holdout-a.json", {**base, "records": list(reversed(rows))})
    write("malformed-extra.json", {**base, "records": [{**rows[0], "customer_name": "FORBIDDEN"}] + rows[1:]})
    for suffix, records in (("export-b.json", rows), ("holdout-b.json", list(reversed(rows)))):
        write(suffix, {**base, "records": [{"renamed_" + k: v for k, v in row.items()} for row in records]})
    for suffix in ("a", "b"):
        write(f"mapping-{suffix}.json", {"schema": "generic-mapping-v1",
             "fields": {k: (k if suffix == "a" else "renamed_" + k) for k in FIELDS}})
    units = []
    for case in ("clean", "mismatch", "missing_core", "duplicate"):
        for check, operation, expected in (
            ("final_balance", "account", "issue" if case == "mismatch" else
             "undetermined" if case == "missing_core" else "clean"),
            ("missing_posting", "payment", "clean"),
            ("extra_submission", "payment", "issue" if case == "duplicate" else "clean")):
            unit = {"case_id": case, "operation": operation, "check": check,
                    "expected": expected, "trigger_phase": "terminal", "window_end_phase": "terminal",
                    "source_ref": REF, "reason": "predeclared_synthetic"}
            if check == "missing_posting":
                unit["reference_count"] = 1
            units.append(unit)
    expectations = {"schema": "provider-evaluation-v1", "dataset_id": base["dataset_id"], "units": units}
    write("expectations.json", expectations)
    contradicted = json.loads(json.dumps(expectations))
    contradicted["units"][0]["expected"] = "issue"
    write("contradictory-expectations.json", contradicted)
    write("alerts.json", {"schema": "provider-evaluation-v1", "dataset_id": base["dataset_id"],
                          "feeds": [{"case_id": c, "status": "complete", "alerts": []}
                                    for c in ("clean", "mismatch", "missing_core", "duplicate")]})
    write("expected-projection.json", {
        "clean": {"transaction_outcome": "COMPLETED", "financial": ["agree", 100000, 100000, 0],
                  "checks": ["clean", "clean", "clean"]},
        "mismatch": {"transaction_outcome": "COMPLETED", "financial": ["mismatch", 100000, 70000, 30000],
                     "checks": ["issue", "clean", "clean"]},
        "missing_core": {"transaction_outcome": "COMPLETED", "financial": ["undetermined", None, None, None],
                         "checks": ["undetermined", "clean", "clean"]},
        "duplicate": {"transaction_outcome": "COMPLETED", "financial": ["agree", 100000, 100000, 0],
                      "checks": ["clean", "clean", "issue"]}})
    files = sorted(p for p in OUT.iterdir() if p.is_file() and p.name != "SHA256SUMS")
    (OUT / "SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files))


if __name__ == "__main__":
    main()
