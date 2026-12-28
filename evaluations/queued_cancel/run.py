"""Generate or rescore the frozen synthetic queued-cancellation matrix."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from evaluate import evaluate
from ordering import deduplicated_streams, event_before
from simulate import CASES, simulate

HERE = Path(__file__).resolve().parent


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def exact_typed(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            exact_typed(actual[key], value) for key, value in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            exact_typed(left, right) for left, right in zip(actual, expected))
    return actual == expected


def check_scenario_contract(trace, contract, repeated_restart):
    """Check frozen scenario obligations independently of the generic scorer."""
    streams = deduplicated_streams(trace)
    failures = []

    def observed(spec):
        return [e for e in streams[spec["source"]]
                if e["kind"] == spec["kind"] and e["attempt_id"] == spec["attempt"]]

    def label(spec):
        return f"{spec['source']}:{spec['kind']}:{spec['attempt']}"

    actual_counts = Counter(f"{source}:{event['kind']}:{event['attempt_id']}"
                            for source, events in streams.items() for event in events)
    if not exact_typed(dict(actual_counts), contract["dedup_counts"]):
        failures.append("deduplicated_event_counts_mismatch")
    for spec in contract["required"]:
        events = observed(spec)
        if len(events) != 1:
            failures.append(f"{label(spec)}:required_count_mismatch")
            continue
        details = {key: value for key, value in events[0].items() if key not in
                   ("event_id", "tick", "order", "instruction_id", "attempt_id", "kind")}
        if not exact_typed(details, spec["fields"]):
            failures.append(f"{label(spec)}:typed_fields_mismatch")
    for spec in contract["forbidden"]:
        if observed(spec):
            failures.append(f"{label(spec)}:forbidden_observation")
    for window in contract["windows"]:
        first, second = observed(window["after"]), observed(window["before"])
        if len(first) != 1 or len(second) != 1 or not event_before(first[0], second[0]):
            failures.append(f"{label(window['after'])}->{label(window['before'])}:invalid_window")
    if repeated_restart:
        provider_submits = [e for e in trace["streams"]["provider"]
                            if e["kind"] == "submit" and e["attempt_id"] == "A"]
        repeated = len(provider_submits) >= 2 and len({e["event_id"] for e in provider_submits}) == 1
        reordered = any(any((left["tick"], left["order"]) > (right["tick"], right["order"])
                            for left, right in zip(events, events[1:]))
                        for events in trace["streams"].values())
        if not repeated or not reordered:
            failures.append("repeated_reordered_restart_evidence_missing")
    return failures


def run(output, traces=None):
    output.mkdir(parents=True, exist_ok=True)
    expected = json.loads((HERE / "expected-v4.json").read_text())["cases"]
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
        missing = check_scenario_contract(trace, expected[path.stem]["scenario"],
                                          expected[path.stem]["reordered_repeated_restart"])
        matched = not missing and all(result[k] == expected[path.stem][k] for k in keys)
        rows.append({**result, "matched": matched,
                     "missing_scenario_observations": missing,
                     "expected": expected[path.stem]})
    summary = {"schema": "queued-cancel-results-v4", "trace_count": len(rows),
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
