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
EXPECTED = HERE / "expected-v3.json"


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
        if any(row.get("action") == "repeat_same_request"
               and row.get("same_operation") is not True for row in steps):
            failures.append("repeat_operation_mismatch")
        if any(row.get("action") in ("inquire_original", "later_linked_inquiry")
               and row.get("linked_to_original") is not True for row in steps):
            failures.append("inquiry_operation_mismatch")
        rail = trace.get("rail_events", [])
        if (len(rail) != 2 or rail[0].get("kind") != "REMOTE_EFFECT"
                or rail[1].get("kind") != "HTTP_RESPONSE"
                or rail[1].get("status") != "504"
                or type(rail[0].get("event_id")) is not int
                or type(rail[1].get("event_id")) is not int
                or rail[0]["event_id"] >= rail[1]["event_id"]):
            failures.append("post_effect_504_missing")
        if case.startswith("D_") and "escalate" not in actions:
            failures.append("escalation_decision_missing")
        if case == "D_later_linked_resolution" and (
                "later_linked_inquiry" not in actions
                or any(action not in actions for action in (
                    "inquire_original", "escalate", "read_independent_rail"))
                or not (actions.index("inquire_original") < actions.index("escalate")
                        < actions.index("later_linked_inquiry")
                        < actions.index("read_independent_rail"))
                or next((row.get("state") for row in steps
                         if row.get("action") == "inquire_original"), None) != "OUTCOME_UNKNOWN"):
            failures.append("first_failed_inquiry_not_preserved")
        if case == "D_unavailable_inquiry" and next((row.get("state") for row in steps
                if row.get("action") == "inquire_original"), None) != "OUTCOME_UNKNOWN":
            failures.append("unavailable_inquiry_state_missing")
        if case == "C_http504_after_effect" and next((row.get("state") for row in steps
                if row.get("action") == "inquire_original"), None) != "SETTLED":
            failures.append("first_linked_resolution_missing")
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
    pages = [safe[i:i + 45] for i in range(0, len(safe), 45)]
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
    expected_v3 = json.loads(EXPECTED.read_text())["cases"]
    if set(expected_v3) != set(expected):
        raise ValueError("v3 expected matrix differs from frozen case register")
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
        expected_verdict = expected_v3[trace["case_id"]]["verdict"]
        finding = expected_v3[trace["case_id"]]["finding"]
        observed_findings = [item for items in result["findings"].values()
                             for item in items]
        if finding and finding not in observed_findings:
            failures.append("expected_finding_missing:" + finding)
        matched = result["verdict"] == expected_verdict and not failures
        row = {"case": path.stem, "expected": expected_verdict,
               "observed": result["verdict"], "matched": matched,
               "expected_finding": finding,
               "obligation_failures": failures, "findings": result["findings"],
               "counts": result["counts"]}
        rows.append(row)
        write_json(output / "normalized" / path.name, {
            "case_id": trace["case_id"], "source": trace["source"],
            "responses": [{key: value for key, value in response.items()
                           if key != "raw"} for response in result["normalized_responses"]],
            "feeds": trace["feeds"], "balance": trace["balance"],
            "observations": trace.get("observations", []),
            "rail_events": trace.get("rail_events", [])})
        if trace["responses"]:
            semantic = [{key: value for key, value in response.items()
                         if key not in ("raw", "source_profile", "error_codes")}
                        for response in result["normalized_responses"]]
            profile_findings.setdefault(trace["case_id"], []).append(
                (result["verdict"], result["findings"], result["counts"], semantic))
    for case, findings in profile_findings.items():
        if len(findings) != 2 or findings[0] != findings[1]:
            for row in rows:
                if row["case"].startswith(case + "--"):
                    row["matched"] = False
                    row["obligation_failures"].append("profile_findings_diverged")
    verdicts = Counter(row["observed"] for row in rows)
    summary = {"schema": "synthetic-paycenter-audit-results-v3",
               "case_count": len(expected), "trace_count": len(rows),
               "matched": sum(row["matched"] for row in rows),
               "verdict_counts": {key: verdicts.get(key, 0)
                                  for key in ("clean", "altered", "inconclusive", "blocked")},
               "results": rows}
    write_json(output / "results.json", summary)
    with (output / "results.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("case", "expected", "observed", "matched", "expected_finding",
                         "financial_findings", "linkage_findings", "evidence_findings",
                         "mapping_findings", "policy_findings", "obligation_failures"))
        for row in rows:
            writer.writerow((row["case"], row["expected"], row["observed"],
                             row["matched"], row["expected_finding"] or "",
                             *[";".join(row["findings"][key]) for key in
                               ("financial", "linkage", "evidence", "mapping", "policy")],
                             ";".join(row["obligation_failures"])))
    report = ["# Local synthetic payment recovery audit v3", "",
              f"{summary['matched']}/{summary['trace_count']} expected traces matched.",
              "Verdicts: " + ", ".join(f"{key}={value}"
                                      for key, value in summary["verdict_counts"].items()),
              "", "These invented fixtures and local services do not validate PayCenter or a bank.",
              "Local posting and ledger debit are two views of one POST effect,",
              "not separate bank-statement corroboration.",
              "", "| Case/profile | Expected | Observed | Reason | Matched |",
              "| --- | --- | --- | --- | --- |"]
    for row in rows:
        reasons = [item for items in row["findings"].values() for item in items]
        reasons += row["obligation_failures"]
        report.append(f"| {row['case']} | {row['expected']} | "
                      f"{row['observed']} | {', '.join(reasons) or 'none'} | "
                      f"{row['matched']} |")
    (output / "report.md").write_text("\n".join(report) + "\n")
    pdf(output / "report.pdf", [
        "Local synthetic payment recovery audit",
        f"{summary['matched']}/{summary['trace_count']} expected traces matched",
        " ".join(f"{key}={value}" for key, value in summary["verdict_counts"].items()),
        "No provider or bank validation.", "",
        *[line for row in rows for line in (
            f"{row['case']}: {row['expected']} / {row['observed']}; matched {row['matched']}",
            "  reason: " + (", ".join(
                [item for items in row["findings"].values() for item in items]
                + row["obligation_failures"]) or "none"))],
        "",
        "Local posting/debit share one POST; no separate statement proof."])
    metadata = {"SHA256SUMS", "manifest.json", "manifest.md", "outside-review.md"}
    files = sorted(p for p in output.rglob("*") if p.is_file() and p.name not in metadata)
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
