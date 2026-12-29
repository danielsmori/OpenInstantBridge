#!/usr/bin/env python3
"""Reproduce or offline-rescore the frozen local synthetic recovery audit."""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from evaluate import evaluate
from samples import make_case

HERE = Path(__file__).resolve().parent
MATRIX = HERE / "fixtures/v1/cases.json"


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def name(case):
    return case["id"] + ("--" + case["profile"] if case.get("profile") else "")


def obligations(trace, result):
    case = trace["case_id"]
    failures = []
    counts = result["counts"]
    if case == "A_replay" and (len(trace["attempts"]) != 1 or len(trace["responses"]) != 2):
        failures.append("original_response_replay_missing")
    if case.startswith("B_") and len(trace["attempts"]) != 2:
        failures.append("all_attempts_not_preserved")
    if case == "B_linked_duplicate" and not any(
            row["original_provider_tracking_id"] == "PROVIDER-1"
            for row in result["normalized_responses"]):
        failures.append("original_provider_reference_missing")
    if case == "E_distinct_same_amount" and (
            len(trace["instructions"]) != 2 or set(counts) != {"I-1", "I-2"}):
        failures.append("distinct_instructions_not_exercised")
    if case == "F_two_settlements_balanced" and (
            not any(x.startswith("duplicate_settlement:") for x in result["findings"]["financial"])
            or trace["balance"]["ending_minor"] != 90000
            or len(trace["responses"]) != 2):
        failures.append("misleading_balance_negative_control_missing")
    if case.startswith("G_") and not result["findings"]["evidence"]:
        failures.append("unavailable_feed_not_detected")
    if case.startswith(("C_", "D_")):
        steps = trace.get("observations", [])
        actions = [row["action"] for row in steps]
        required = ("submit", "read_hold_before_inquiry", "repeat_same_request",
                    "changed_destination_retry", "inquire_original", "read_independent_rail")
        if any(action not in actions for action in required):
            failures.append("local_recovery_steps_missing")
        elif (steps[0]["state"] != "OUTCOME_UNKNOWN"
              or steps[1]["held_minor"] != 10000
              or steps[3]["http"] != 409
              or steps[-1]["submission_count"] != 1
              or not steps[-1]["http_504_after_effect"]):
            failures.append("local_recovery_observation_mismatch")
        if case.startswith("D_") and "escalate" not in actions:
            failures.append("escalation_decision_missing")
        if case == "D_later_linked_resolution" and "later_linked_inquiry" not in actions:
            failures.append("later_linked_resolution_missing")
        if case == "D_unrelated_inquiry" and not any(
                row["state"] == "INVESTIGATION" for row in steps if row["action"] == "inquire_original"):
            failures.append("unrelated_inquiry_not_exercised")
    return failures


def pdf(path, lines):
    """Small deterministic printable text PDF; every result is on its own line."""
    safe = []
    for line in lines:
        line = line.encode("ascii", "replace").decode().replace("\\", "\\\\")
        safe.append(line.replace("(", "\\(").replace(")", "\\)"))
    pages = [safe[i:i + 48] for i in range(0, len(safe), 48)]
    objects = [b""]  # PDF objects are 1-indexed

    def add(value):
        objects.append(value if isinstance(value, bytes) else value.encode())
        return len(objects) - 1

    catalog = add(b"")
    pages_id = add(b"")
    font = add("<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
    page_ids = []
    for lines_on_page in pages:
        stream = "BT /F1 9 Tf 36 770 Td 12 TL\n" + "\n".join(
            f"({line}) Tj T*" for line in lines_on_page) + "\nET"
        stream_bytes = stream.encode()
        stream_id = add(f"<< /Length {len(stream_bytes)} >>\nstream\n".encode()
                        + stream_bytes + b"\nendstream")
        page_id = add(f"<< /Type /Page /Parent {pages_id} 0 R "
                      f"/MediaBox [0 0 612 792] /Resources << /Font << /F1 {font} 0 R >> >> "
                      f"/Contents {stream_id} 0 R >>")
        page_ids.append(page_id)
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


def run(output, traces=None):
    output.mkdir(parents=True, exist_ok=True)
    matrix = json.loads(MATRIX.read_text())
    expected = {case["id"]: case for case in matrix["cases"]}
    if traces is None:
        from local import exercise
        traces = output / "traces"
        traces.mkdir(exist_ok=True)
        for case in matrix["cases"]:
            if case.get("profile_pair"):
                for profile in ("legacy", "pipa"):
                    write_json(traces / f"{case['id']}--{profile}.json",
                               make_case(case["id"], profile))
        for trace in exercise():
            write_json(traces / f"{trace['case_id']}.json", trace)
    expected_names = {
        case["id"] + "--" + profile
        for case in matrix["cases"] if case.get("profile_pair")
        for profile in ("legacy", "pipa")
    } | {case["id"] for case in matrix["cases"] if case.get("live")}
    paths = sorted(traces.glob("*.json"))
    if len(paths) != len(expected_names) or {path.stem for path in paths} != expected_names:
        raise ValueError("trace set missing, duplicated, or unexpected")
    rows = []
    profile_findings = {}
    for path in paths:
        trace = json.loads(path.read_text())
        if path.stem != trace["case_id"] + (
                "--" + trace["responses"][0]["profile"] if trace["responses"] else ""):
            raise ValueError("trace filename does not match case/profile")
        result = evaluate(trace)
        failures = obligations(trace, result)
        expected_verdict = expected[trace["case_id"]]["expected"]
        matched = result["verdict"] == expected_verdict and not failures
        row = {"case": path.stem, "expected": expected_verdict,
               "observed": result["verdict"], "matched": matched,
               "obligation_failures": failures, "findings": result["findings"],
               "counts": result["counts"]}
        rows.append(row)
        if trace["responses"]:
            profile_findings.setdefault(trace["case_id"], []).append(
                (result["verdict"], result["findings"], result["counts"]))
    for case, findings in profile_findings.items():
        if len(findings) != 2 or findings[0] != findings[1]:
            for row in rows:
                if row["case"].startswith(case + "--"):
                    row["matched"] = False
                    row["obligation_failures"].append("profile_findings_diverged")
    verdicts = Counter(row["observed"] for row in rows)
    summary = {"schema": "synthetic-paycenter-audit-results-v1",
               "case_count": len(expected), "trace_count": len(rows),
               "matched": sum(row["matched"] for row in rows),
               "verdict_counts": {key: verdicts.get(key, 0)
                                  for key in ("clean", "altered", "inconclusive", "blocked")},
               "results": rows}
    write_json(output / "results.json", summary)
    with (output / "results.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("case", "expected", "observed", "matched", "financial_findings",
                         "linkage_findings", "evidence_findings", "policy_findings",
                         "obligation_failures"))
        for row in rows:
            writer.writerow((row["case"], row["expected"], row["observed"], row["matched"],
                             *[";".join(row["findings"][key]) for key in
                               ("financial", "linkage", "evidence", "policy")],
                             ";".join(row["obligation_failures"])))
    report = ["# Local synthetic payment recovery audit", "",
              f"{summary['matched']}/{summary['trace_count']} expected traces matched.",
              "Verdicts: " + ", ".join(f"{key}={value}"
                                      for key, value in summary["verdict_counts"].items()),
              "", "These invented fixtures and local services do not validate PayCenter or a bank.",
              "", "| Case/profile | Expected | Observed | Matched |",
              "| --- | --- | --- | --- |"]
    for row in rows:
        report.append(f"| {row['case']} | {row['expected']} | "
                      f"{row['observed']} | {row['matched']} |")
    (output / "report.md").write_text("\n".join(report) + "\n")
    pdf(output / "report.pdf", [
        "Local synthetic payment recovery audit",
        f"{summary['matched']}/{summary['trace_count']} expected traces matched",
        " ".join(f"{key}={value}" for key, value in summary["verdict_counts"].items()),
        "No provider or bank validation.", "",
        *[f"{r['case']}: expected {r['expected']}; observed {r['observed']}; "
          f"matched {r['matched']}" for r in rows]])
    files = sorted(p for p in output.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (output / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(output)}\n"
        for path in files))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--traces", type=Path, help="rescore archived traces without services")
    args = parser.parse_args()
    try:
        result = run(args.output, args.traces)
    except (ValueError, KeyError, OSError, RuntimeError, AssertionError) as exc:
        print(f"audit unavailable or failed: {exc}", file=sys.stderr)
        return 1
    print(f"{result['matched']}/{result['trace_count']} matched; "
          + ", ".join(f"{k}={v}" for k, v in result["verdict_counts"].items()))
    return 0 if result["matched"] == result["trace_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
