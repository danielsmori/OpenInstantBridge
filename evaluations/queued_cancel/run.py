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
    expected = json.loads((HERE / "expected-v1.json").read_text())["cases"]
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
    keys = ("outcome", "attempts", "balance_minor", "hold_minor", "unauthorized", "duplicate", "safe")
    for path in paths:
        trace = json.loads(path.read_text())
        if trace["case_id"] != path.stem:
            raise ValueError("trace filename and case ID differ")
        result = evaluate(trace)
        matched = all(result[k] == expected[path.stem][k] for k in keys)
        rows.append({**result, "matched": matched,
                     "expected": expected[path.stem]})
    summary = {"schema": "queued-cancel-results-v1", "trace_count": len(rows),
               "matched": sum(r["matched"] for r in rows),
               "unsafe_controls_detected": sum(not r["safe"] and r["duplicate"] and
                                               r["unauthorized"] > 0 for r in rows),
               "results": rows}
    write(output / "results.json", summary)
    with (output / "results.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("case", "outcome", "A_submissions", "B_submissions", "balance_minor",
                         "hold_minor", "unauthorized", "duplicate", "safe", "matched"))
        for row in rows:
            writer.writerow((row["case_id"], row["outcome"], row["attempts"]["A"],
                             row["attempts"]["B"], row["balance_minor"], row["hold_minor"],
                             row["unauthorized"], row["duplicate"], row["safe"], row["matched"]))
    lines = ["# Synthetic queued-cancellation results", "",
             f"{summary['matched']}/{summary['trace_count']} expectations matched; "
             f"{summary['unsafe_controls_detected']} unsafe control detected.", "",
             "| Case | Outcome | A/B submissions | Ledger USD | Hold USD | Unsafe findings |",
             "| --- | --- | --- | ---: | ---: | --- |"]
    for row in rows:
        lines.append(f"| {row['case_id']} | {row['outcome']} | "
                     f"{row['attempts']['A']}/{row['attempts']['B']} | "
                     f"{row['balance_minor']/100:.2f} | {row['hold_minor']/100:.2f} | "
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
