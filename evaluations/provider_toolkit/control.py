"""Build an explicitly synthetic alert-scoring control; never use as provider evidence."""
from pathlib import Path
from model import SCHEMA, write_json

REF = "evaluations/provider_toolkit/control.py"
REV = "project_synthetic_control_v1"


def clock(tick):
    return {"basis": "simulated_tick", "value": tick}


def event(case, kind, source, operation, tick, phase="terminal", **values):
    return {"event_id": f"{case}.{kind}.{source}.{operation}", "event_type": kind,
            "source": source, "phase": phase, "operation": operation,
            "currency": "USD", "complete": True, "time": clock(tick),
            "source_ref": REF, **values}


def build():
    cases, units, feeds = [], [], []
    definitions = [
        ("missed", "missing_posting", 0, 1, "issue", []),
        ("extra", "extra_submission", 2, None, "issue", ["terminal"]),
        ("duplicate", "duplicate_posting", 2, 1, "issue", ["terminal", "terminal"]),
        ("late", "unresolved_outcome", None, None, "issue", ["terminal"]),
        ("clean", "final_balance", None, None, "clean", []),
        ("false_alarm", "final_balance", None, None, "clean", ["terminal"]),
    ]
    for case_id, check, count, reference, expected, alert_phases in definitions:
        events = [event(case_id, "balance", "bridge", "account", 10, amount_minor=100000),
                  event(case_id, "balance", "core", "account", 10, amount_minor=100000),
                  event(case_id, "recovery", "bridge", "account", 10, state="complete"),
                  event(case_id, "outcome", "bridge", "account", 10, state="COMPLETED")]
        operation = "account" if check == "final_balance" else "S1"
        if check in ("missing_posting", "duplicate_posting"):
            events.append(event(case_id, "posting", "core", operation, 10, count=count))
        if check == "extra_submission":
            events.append(event(case_id, "submission", "rail", operation, 10, count=count))
        if check == "unresolved_outcome":
            events.append(event(case_id, "outcome", "bridge", operation, 10,
                                phase="recovery", state="SUBMITTING"))
        cases.append({"case_id": case_id, "scenario": case_id, "repetition": 1,
                      "correlation_key": case_id, "currency": "USD", "events": events})
        unit = {"case_id": case_id, "operation": operation, "check": check,
                "expected": expected, "trigger_phase": "recovery" if case_id == "late" else "terminal",
                "window_end_phase": "recovery" if case_id == "late" else "terminal", "source_ref": REF,
                "reason": "independent_synthetic_observation"}
        if reference is not None:
            unit["reference_count"] = reference
        units.append(unit)
        alerts = [{"alert_id": f"{case_id}.{n}", "correlation_key": case_id,
                   "operation": operation, "check": check, "phase": phase,
                   "origin": "project_synthetic_control", "time": clock(11+n),
                   "source_ref": REF}
                  for n, phase in enumerate(alert_phases)]
        feeds.append({"case_id": case_id, "status": "complete", "alerts": alerts})
    return ({"schema": SCHEMA, "dataset_id": "synthetic-control", "source_revision": REV,
             "cases": cases}, {"schema": SCHEMA, "dataset_id": "synthetic-control", "units": units},
            {"schema": SCHEMA, "dataset_id": "synthetic-control", "feeds": feeds})


def write_bundle(folder):
    folder = Path(folder)
    for name, data in zip(("observations", "expectations", "alerts"), build()):
        write_json(folder / f"control-{name}.json", data)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir")
    write_bundle(parser.parse_args().output_dir)
