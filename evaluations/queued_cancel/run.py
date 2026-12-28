"""Generate or rescore the frozen synthetic queued-cancellation matrix."""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

from evaluate import evaluate
from simulate import CASES, simulate

HERE = Path(__file__).resolve().parent


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def run(output, traces=None):
    output.mkdir(parents=True, exist_ok=True)
    expected = json.loads((HERE / "expected-v3.json").read_text())["cases"]
    if set(expected) != set(CASES):
        raise ValueError("expected matrix differs from scenario register")
    if traces is None:
        traces = output / "traces"
        traces.mkdir(exist_ok=True)
        for case in CASES:
            write(traces / f"{case}.json", simulate(case))
    paths = sorted(traces.glob("*.json"))
    if {p.stem for p in paths} != set(CASES) or len(paths) != len(CASES):
        raise ValueError("trace set missing, duplicated, or unexpected")
    rows = []
    keys = ("outcome", "attempts", "balance_minor", "hold_minor", "unauthorized", "duplicate", "safe", "evidence_complete")
    for path in paths:
        trace = json.loads(path.read_text())
        if trace["case_id"] != path.stem:
            raise ValueError("trace filename and case ID differ")
        result = evaluate(trace)
        obligations = expected[path.stem]["required_observations"]
        missing = []

        def observed(spec):
            return [e for e in trace["streams"][spec["source"]]
                    if e.get("kind") == spec["kind"] and e.get("attempt_id") == spec["attempt"]]

        def before(first, second):
            if first.get("tick") != second.get("tick"):
                return isinstance(first.get("tick"), int) and isinstance(second.get("tick"), int) and \
                       first["tick"] < second["tick"]
            return isinstance(first.get("order"), int) and isinstance(second.get("order"), int) and \
                   first["order"] < second["order"]

        for obligation in obligations:
            label = f"{obligation['source']}:{obligation['kind']}:{obligation['attempt']}"
            found = observed(obligation)
            if len({e["event_id"] for e in found}) != 1:
                missing.append(f"{label}:missing_or_multiple")
                continue
            event = found[0]
            if any(event.get(field) != value for field, value in obligation.get("equals", {}).items()):
                missing.append(f"{label}:invalid_fields")
            if "after" in obligation and (len(observed(obligation["after"])) != 1 or
                                          not before(observed(obligation["after"])[0], event)):
                missing.append(f"{label}:invalid_after_order")
            if "before" in obligation and (len(observed(obligation["before"])) != 1 or
                                           not before(event, observed(obligation["before"])[0])):
                missing.append(f"{label}:invalid_before_order")
        if expected[path.stem]["reordered_repeated_restart"]:
            provider_submits = [e for e in trace["streams"]["provider"]
                                if e["kind"] == "submit" and e["attempt_id"] == "A"]
            repeated = len(provider_submits) >= 2 and len({e["event_id"] for e in provider_submits}) == 1
            reordered = any(any(left["tick"] > right["tick"] for left, right in zip(events, events[1:]))
                            for events in trace["streams"].values())
            restart = next((e for e in trace["streams"]["bank"] if e["kind"] == "restart"), None)
            receiver = next((e for e in trace["streams"]["provider"] if e["kind"] == "receiver_available"), None)
            if not repeated or not reordered or restart is None or receiver is None or \
                    receiver.get("available") is not True or not receiver["tick"] < restart["tick"]:
                missing.append("reordered_repeated_durable_restart")
        matched = not missing and all(result[k] == expected[path.stem][k] for k in keys)
        rows.append({**result, "matched": matched,
                     "missing_scenario_observations": missing,
                     "expected": expected[path.stem]})
    summary = {"schema": "queued-cancel-results-v3", "trace_count": len(rows),
               "matched": sum(r["matched"] for r in rows),
               "unsafe_controls_detected": sum(not r["safe"] and r["duplicate"] and
                                               r["unauthorized"] > 0 for r in rows),
               "results": rows}
    write(output / "results.json", summary)
    with (output / "results.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("case", "outcome", "A_submissions", "B_submissions", "balance_minor",
                         "hold_minor", "unauthorized", "duplicate", "safe", "evidence_complete",
                         "scenario_obligations_met", "matched"))
        for row in rows:
            writer.writerow((row["case_id"], row["outcome"], row["attempts"]["A"],
                             row["attempts"]["B"], row["balance_minor"], row["hold_minor"],
                             row["unauthorized"], row["duplicate"], row["safe"],
                             row["evidence_complete"], not row["missing_scenario_observations"],
                             row["matched"]))
    lines = ["# Synthetic queued-cancellation results", "",
             f"{summary['matched']}/{summary['trace_count']} expectations matched; "
             f"{summary['unsafe_controls_detected']} unsafe control detected.", "",
             "| Case | Outcome | A/B submissions | Ledger USD | Hold USD | Safe | Evidence complete | Scenario met | Findings |",
             "| --- | --- | --- | ---: | ---: | --- | --- | --- | --- |"]
    for row in rows:
        lines.append(f"| {row['case_id']} | {row['outcome']} | "
                     f"{row['attempts']['A']}/{row['attempts']['B']} | "
                     f"{row['balance_minor']/100:.2f} | {row['hold_minor']/100:.2f} | "
                     f"{row['safe']} | {row['evidence_complete']} | "
                     f"{not row['missing_scenario_observations']} | "
                     f"{', '.join(row['findings']) or 'none'} |")
    (output / "report.md").write_text("\n".join(lines) + "\n")
    files = sorted(p for p in output.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (output / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(output)}\n" for p in files))
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--traces", type=Path)
    args = parser.parse_args()
    try:
        result = run(args.output, args.traces)
    except (ValueError, KeyError, OSError) as exc:
        print(f"evaluation failed: {exc}", file=sys.stderr)
        return 1
    print(f"{result['matched']}/{result['trace_count']} matched; "
          f"unsafe controls detected: {result['unsafe_controls_detected']}")
    return 0 if result["matched"] == len(CASES) and result["unsafe_controls_detected"] == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
