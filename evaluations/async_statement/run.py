#!/usr/bin/env python3
"""Generate or rescore deterministic as-of synthetic reconciliation evidence."""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from evaluate import evaluate
from simulate import make_case

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "protocol-v1.json"
KINDS = ("settlements", "statement_postings", "closing_balances", "queue_events")


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def contract(trace, case):
    failures = []
    actual = [len(trace[key]) for key in KINDS]
    if actual != case["counts"]:
        failures.append("source_stream_count_mismatch")
    if trace["case_id"] != case["id"] or trace["account_id"] != "ACCOUNT-1":
        failures.append("scenario_identity_mismatch")
    if case["id"] == "R04_missing_post_complete_feed" and (
            trace["statement_postings"] or
            not any(row["complete_through"] == "2026-12-23T23:59:59-05:00"
                    for row in trace["feed_observations"]["statement"])):
        failures.append("complete_header_only_statement_control_missing")
    if case["id"] == "R05_queued_retry_succeeds":
        kinds = [row["kind"] for row in trace["queue_events"]]
        if kinds != ["queued", "replacement_requested", "replacement_blocked",
                     "auto_retry", "completed"]:
            failures.append("queued_retry_success_path_missing")
    if case["id"] == "R06_queue_expires_authorized_replacement":
        kinds = [row["kind"] for row in trace["queue_events"]]
        if kinds != ["queued", "replacement_requested", "replacement_blocked",
                     "failed", "replacement_approved", "replacement_submitted",
                     "completed"]:
            failures.append("queue_expiry_authorization_path_missing")
    if case["id"] == "R08_duplicate_offset_credit" and (
            sum(row["direction"] == "CREDIT" for row in trace["statement_postings"]) != 1
            or trace["closing_balances"][0]["amount_minor"] != 90000):
        failures.append("offset_credit_control_missing")
    return failures


def pdf(path, lines):
    safe = [line.encode("ascii", "replace").decode().replace("\\", "\\\\")
            .replace("(", "\\(").replace(")", "\\)") for line in lines]
    pages = [safe[i:i + 44] for i in range(0, len(safe), 44)]
    objects = [b""]

    def add(value):
        objects.append(value if isinstance(value, bytes) else value.encode())
        return len(objects) - 1

    catalog = add(b"")
    pages_id = add(b"")
    font = add("<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
    page_ids = []
    for page_lines in pages:
        stream = "BT /F1 9 Tf 36 770 Td 12 TL\n" + "\n".join(
            f"({line}) Tj T*" for line in page_lines) + "\nET"
        value = stream.encode()
        content = add(f"<< /Length {len(value)} >>\nstream\n".encode()
                      + value + b"\nendstream")
        page_ids.append(add(f"<< /Type /Page /Parent {pages_id} 0 R "
                            f"/MediaBox [0 0 612 792] /Resources << /Font "
                            f"<< /F1 {font} 0 R >> >> /Contents {content} 0 R >>"))
    objects[catalog] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
    objects[pages_id] = (f"<< /Type /Pages /Count {len(page_ids)} /Kids ["
                         + " ".join(f"{i} 0 R" for i in page_ids) + "] >>").encode()
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects[1:], 1):
        offsets.append(len(data))
        data.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(f"xref\n0 {len(objects)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend((f"trailer << /Size {len(objects)} /Root {catalog} 0 R >>\n"
                 f"startxref\n{xref}\n%%EOF\n").encode())
    path.write_bytes(data)


def run(output, traces=None, config_path=PROTOCOL):
    output.mkdir(parents=True, exist_ok=True)
    config = json.loads(config_path.read_text())
    cases = config["cases"]
    expected_ids = {case["id"] for case in cases}
    if len(expected_ids) != len(cases):
        raise ValueError("duplicate case in frozen protocol")
    if traces is None:
        traces = output / "traces"
        traces.mkdir(exist_ok=True)
        for case in cases:
            write_json(traces / (case["id"] + ".json"), make_case(case["id"]))
    paths = sorted(traces.glob("*.json"))
    if len(paths) != len(cases) or {path.stem for path in paths} != expected_ids:
        raise ValueError("raw trace set differs from frozen case register")
    rows = []
    for path in paths:
        trace = json.loads(path.read_text())
        case = next(row for row in cases if row["id"] == path.stem)
        failures = contract(trace, case)
        for index, snapshot in enumerate(case["snapshots"], 1):
            observed = evaluate(trace, config, snapshot["as_of"])
            matched = (not failures and observed["verdict"] == snapshot["verdict"]
                       and observed["reason"] == snapshot["reason"])
            key = f"{path.stem}--asof-{index}"
            write_json(output / "normalized" / (key + ".json"), observed)
            rows.append({
                "case": path.stem, "snapshot": index, "as_of": snapshot["as_of"],
                "expected_verdict": snapshot["verdict"],
                "expected_reason": snapshot["reason"],
                "observed_verdict": observed["verdict"],
                "observed_reason": observed["reason"],
                "additional_findings": observed["additional_findings"],
                "source_contract_failures": failures, "matched": matched,
                "settlement_count": len(observed["visible"]["settlement"]["records"]),
                "statement_posting_count": len(observed["visible"]["statement"]["records"]),
                "closing_count": len(observed["visible"]["closing"]["records"]),
                "ledger_count": len(observed["visible"]["ledger"]["records"]),
                "closing_difference_minor": observed["details"].get("closing_difference_minor"),
            })
    counts = Counter(row["observed_verdict"] for row in rows)
    summary = {
        "schema": "synthetic-async-statement-results-v1",
        "case_count": len(cases), "snapshot_count": len(rows),
        "matched": sum(row["matched"] for row in rows),
        "verdict_counts": {name: counts.get(name, 0) for name in (
            "reconciled", "timing_difference", "blocked", "unavailable", "discrepancy")},
        "results": rows,
    }
    write_json(output / "results.json", summary)
    with (output / "results.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        keys = ("case", "snapshot", "as_of", "expected_verdict", "expected_reason",
                "observed_verdict", "observed_reason", "matched", "settlement_count",
                "statement_posting_count", "closing_count", "ledger_count",
                "closing_difference_minor", "additional_findings",
                "source_contract_failures")
        writer.writerow(keys)
        for row in rows:
            writer.writerow([";".join(row[key]) if isinstance(row[key], list)
                             else row[key] for key in keys])
    report = ["# Synthetic asynchronous statement reconciliation", "",
              f"{summary['matched']}/{summary['snapshot_count']} expected snapshots matched.",
              ", ".join(f"{k}={v}" for k, v in summary["verdict_counts"].items()),
              "", "Settlement, statement postings, closing balances and ledger are distinct inputs.",
              "Timing windows are synthetic policy assumptions; no provider or bank call occurred.",
              "", "| Case/as-of | Expected | Observed | Reason | Closing diff (minor) | Matched |",
              "| --- | --- | --- | --- | ---: | --- |"]
    for row in rows:
        report.append(f"| {row['case']} #{row['snapshot']} | {row['expected_verdict']} | "
                      f"{row['observed_verdict']} | {row['observed_reason']} | "
                      f"{row['closing_difference_minor'] if row['closing_difference_minor'] is not None else 'n/a'} | "
                      f"{row['matched']} |")
    (output / "report.md").write_text("\n".join(report) + "\n")
    pdf(output / "report.pdf", [
        "Synthetic asynchronous statement reconciliation",
        f"{summary['matched']}/{summary['snapshot_count']} expected snapshots matched",
        " ".join(f"{k}={v}" for k, v in summary["verdict_counts"].items()),
        "No provider or bank validation.", "",
        *[line for row in rows for line in (
            f"{row['case']} #{row['snapshot']}: "
            f"{row['expected_verdict']} / {row['observed_verdict']}; "
            f"matched {row['matched']}",
            f"  reason: {row['observed_reason']}; closing diff minor: "
            f"{row['closing_difference_minor'] if row['closing_difference_minor'] is not None else 'n/a'}"
        )]])
    files = sorted(path for path in output.rglob("*") if path.is_file()
                   and path.name != "SHA256SUMS")
    (output / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(output)}\n"
        for path in files))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--traces", type=Path, help="offline rescore saved raw traces")
    parser.add_argument("--config", type=Path, default=PROTOCOL)
    args = parser.parse_args()
    try:
        summary = run(args.output, args.traces, args.config)
    except (ValueError, KeyError, OSError, TypeError) as error:
        print(f"reconciliation unavailable or failed: {error}", file=sys.stderr)
        return 1
    print(f"{summary['matched']}/{summary['snapshot_count']} matched; "
          + ", ".join(f"{k}={v}" for k, v in summary["verdict_counts"].items()))
    return 0 if summary["matched"] == summary["snapshot_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
