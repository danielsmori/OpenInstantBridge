"""Allowlist the preserved overnight traces into offline evaluation inputs."""
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

from model import SCHEMA, write_json

ROOT = Path(__file__).resolve().parents[1] / "overnight-core-recovery"
spec = importlib.util.spec_from_file_location("overnight_evaluate", ROOT / "evaluate.py")
overnight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(overnight)


def utc(value):
    if not value:
        return {"basis": "none", "value": None}
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return {"basis": "none", "value": None}
        return {"basis": "wall_utc", "value": stamp.astimezone(timezone.utc).isoformat()}
    except ValueError:
        return {"basis": "none", "value": None}


def convert_dataset(label):
    if label not in ("before", "after"):
        raise ValueError("label must be before or after")
    raw = ROOT / "evidence" / ("raw" if label == "before" else "after/raw")
    fixture = json.loads((ROOT / ("fixture.json" if label == "before" else "after-fixture.json")).read_text())
    assessed, totals, errors = overnight.verify(fixture, raw)
    if errors or len(assessed) != 36:
        raise ValueError(f"historical {label} integrity failed: {errors}")
    cases, units, feeds = [], [], []
    for path in sorted(raw.glob("*.json")):
        trace = json.loads(path.read_text())
        run = trace["run_id"]
        result = assessed[run]
        steps = {s["sequence"]: s for s in trace["steps"]}
        final = steps[result["balance"]["terminal_observation"]]
        original_ref = path.relative_to(ROOT.parents[1]).as_posix()
        events = []

        def event(kind, source, phase, operation, step, **values):
            fields = {"event_id": f"{run}.{kind}.{source}.{phase}.{operation}",
                      "event_type": kind, "source": source, "phase": phase,
                      "operation": operation, "currency": trace["currency"],
                      "complete": all(v is not None for v in values.values()),
                      "time": utc(step.get("observed_at")), "source_ref": original_ref}
            fields.update({k: v for k, v in values.items() if v is not None})
            events.append(fields)

        event("balance", "bridge", "terminal", "account", final,
              amount_minor=final.get("bridge_available_minor"))
        event("balance", "core", "terminal", "account", final,
              amount_minor=final.get("core_available_minor"))
        event("recovery", "bridge", "terminal", "account", final,
              state="pending" if final.get("pending") else "complete")

        decision_steps = [("S1", "send_1"), ("S2", "send_2")]
        if "recovery_probe" in steps:
            decision_steps.append(("S3", "recovery_probe"))
        prior_attempts = 0
        for operation, step_name in decision_steps:
            step = steps[step_name]
            posted = sum(value.endswith("-" + operation)
                         for value in trace["posted_once_transaction_ids"])
            attempts = step["rail_attempts"] - prior_attempts
            prior_attempts = step["rail_attempts"]
            event("posting", "core", "terminal", operation, final, count=posted)
            event("submission", "rail", "terminal", operation, step, count=attempts)
            policy, scenario, _ = run.split("-", 2)
            if operation == "S3":
                expected_response = fixture["expected_recovery_probe"][policy]
            else:
                planned = fixture["expected_before_observation"][scenario]
                expected_response = planned.get(policy, planned.get("all"))[0 if operation == "S1" else 1]
            # The fixture, not the observed core count, supplies the posting reference.
            reference_count = 1 if expected_response in ("ACSC", "HTTP:503") else 0
            for check in ("missing_posting", "duplicate_posting", "extra_submission"):
                issue = (posted < reference_count if check == "missing_posting" else
                         posted > reference_count if check == "duplicate_posting" else
                         attempts > 1)
                unit = {"case_id": run, "operation": operation, "check": check,
                        "expected": "issue" if issue else "clean", "trigger_phase": "terminal",
                        "window_end_phase": "terminal", "source_ref": original_ref,
                        "reason": "separate_core_and_rail_observation"}
                if check != "extra_submission":
                    unit["reference_count"] = reference_count
                units.append(unit)

        check_step = steps.get("first_auto_recovery", final)
        review_phase = "recovery" if "first_auto_recovery" in steps else "terminal"
        saga = next((s for s in check_step.get("saga_rows", [])
                     if s["transaction_id"].endswith("-S1")), None)
        first_step = steps["send_1"]
        review_state = saga["state"] if saga else (
            "REJECTED" if first_step.get("payment_status") == "RJCT" else "COMPLETED")
        event("outcome", "bridge", review_phase, "S1", check_step, state=review_state)
        final_saga = next((s for s in final.get("saga_rows", [])
                           if s["transaction_id"].endswith("-S1")), None)
        terminal_state = final_saga["state"] if final_saga else (
            "REJECTED" if first_step.get("payment_status") == "RJCT" else "COMPLETED")
        event("outcome", "bridge", "terminal", "account", final, state=terminal_state)
        difference = result["balance"]["bridge_minus_core_minor"]
        units.append({"case_id": run, "operation": "account", "check": "final_balance",
                      "expected": "undetermined" if difference is None else
                                  "issue" if difference else "clean",
                      "trigger_phase": "terminal", "window_end_phase": "terminal",
                      "source_ref": original_ref, "reason": "independent_terminal_balances"})
        units.append({"case_id": run, "operation": "S1", "check": "unresolved_outcome",
                      "expected": "issue" if review_state not in
                                  ("COMPLETED", "FAILED", "SETTLED", "REJECTED") else "clean",
                      "trigger_phase": review_phase, "window_end_phase": review_phase,
                      "source_ref": original_ref, "reason": "outcome_at_review_checkpoint"})
        cases.append({"case_id": run, "scenario": trace["case"],
                      "repetition": int(run.rsplit("-", 1)[-1]), "correlation_key": run,
                      "currency": trace["currency"], "events": events})
        feeds.append({"case_id": run, "status": "missing", "alerts": []})
    dataset = "overnight-" + label
    return ({"schema": SCHEMA, "dataset_id": dataset, "source_revision": "d9cffbac96577789c566eb4ff020e40394a1c79f", "cases": cases},
            {"schema": SCHEMA, "dataset_id": dataset, "units": units},
            {"schema": SCHEMA, "dataset_id": dataset, "feeds": feeds}, totals)


def write_bundle(folder):
    folder = Path(folder)
    for label in ("before", "after"):
        observations, expectations, alerts, totals = convert_dataset(label)
        for name, data in (("observations", observations), ("expectations", expectations),
                           ("alerts", alerts), ("overnight-verification", totals)):
            write_json(folder / f"{label}-{name}.json", data)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir")
    write_bundle(parser.parse_args().output_dir)
