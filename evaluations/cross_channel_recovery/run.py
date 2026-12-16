"""Generate or independently rescore the versioned synthetic evaluation."""
import argparse
import csv
import hashlib
import json
import tempfile
import textwrap
from collections import Counter
from pathlib import Path

try:
    from .evaluate import evaluate
    from .simulate import run_case
except ImportError:
    from evaluate import evaluate
    from simulate import run_case

BASE = Path(__file__).resolve().parent


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def pdf(path, lines):
    """Dependency-free, paginated US Letter report with no silent text loss."""
    def escape(s):
        return str(s).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    wrapped = []
    for line in lines:
        wrapped.extend(textwrap.wrap(str(line), width=78, break_long_words=True,
                                     break_on_hyphens=False) or [""])
    pages = [wrapped[i:i + 48] for i in range(0, len(wrapped), 48)] or [[""]]
    page_ids = [4 + 2 * i for i in range(len(pages))]
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(pages)} >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for index, page in enumerate(pages):
        content_id = page_ids[index] + 1
        content = "BT /F1 10 Tf 48 744 Td 13 TL " + " ".join(
            f"({escape(line)}) Tj T*" for line in page) + " ET"
        encoded = content.encode("latin-1", errors="replace")
        objects.extend([
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>",
            f"<< /Length {len(encoded)} >>\nstream\n{encoded.decode('latin-1')}\nendstream"])
    data = b"%PDF-1.4\n"
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{index} 0 obj\n{obj}\nendobj\n".encode("latin-1")
    xref = len(data)
    data += f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode()
    for offset in offsets[1:]:
        data += f"{offset:010d} 00000 n \n".encode()
    data += f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(data)


def scenario_assertions(trace, scenario):
    """Check predeclared case obligations without using observed result labels."""
    errors = []
    case_id, repetition = trace["case_id"], trace["repetition"]
    case = next((row for row in scenario["cases"] if row["id"] == case_id), None)
    if case is None:
        return ["unknown_scenario"]
    expected_ids = {f"{case_id}-r{repetition}-I{n}" for n in range(1, case.get("instruction_count", 1) + 1)}
    actual_ids = [row["instruction_id"] for row in trace["instructions"]]
    if len(actual_ids) != len(expected_ids) or set(actual_ids) != expected_ids:
        errors.append("instruction_register_incomplete")
    if any(row.get("currency") != scenario["currency"] or
           row.get("amount_minor") != scenario["amount_minor"] for row in trace["instructions"]):
        errors.append("instruction_terms_changed")
    snapshots = trace.get("decision_snapshots", [])
    snapshot_ids = [row.get("snapshot", {}).get("instruction_id") for row in snapshots]
    if len(snapshot_ids) != len(expected_ids) or set(snapshot_ids) != expected_ids:
        errors.append("decision_snapshots_incomplete")
    if case.get("requires_restart"):
        checks = trace.get("restart_checks")
        if not isinstance(checks, list) or len(checks) != 2:
            errors.append("restart_evidence_missing")
        else:
            before, after = checks
            attempts = trace["attempt_mapping"]
            bank = trace["bank_events"]
            b_events = trace.get("channel_events", {}).get("B", [])
            a_attempts = [row for row in attempts if row["channel"] == "A" and row["instruction_id"] in expected_ids]
            b_attempts = [row for row in attempts if row["channel"] == "B" and row["instruction_id"] in expected_ids]
            initial_ok = (before.get("phase") == "before_confirmation" and before.get("tick") == 21
                          and before.get("action") == "hold" and before.get("B_attempt_count") == 0
                          and len(a_attempts) == len(expected_ids) and all(row["created_tick"] < 21 for row in a_attempts)
                          and not any(row["created_tick"] <= 21 for row in b_attempts)
                          and not any(row["kind"] == "STATUS_OBSERVATION" and row["tick"] <= 21 for row in bank)
                          and any(row["kind"] == "DECISION" and row.get("instruction_id") in expected_ids
                                  and row.get("action") == "hold" and row["tick"] <= 21 for row in bank))
            accepted = [row for row in b_events if row.get("kind") == "ACCEPTED" and row.get("tick", 10**9) <= 36]
            terminal_early = [row for row in b_events if row.get("kind") in ("SETTLEMENT", "PROVIDER_POST")
                              and row.get("tick", 10**9) <= 36]
            replay_ok = (after.get("phase") == "after_B_dispatch_before_ack" and after.get("tick") == 36
                         and after.get("action") == "replayed_without_dispatch"
                         and after.get("B_attempt_count") == 1 and after.get("B_accepted_count") == 1
                         and len(b_attempts) == 1 and b_attempts[0]["created_tick"] == 35
                         and len(accepted) == 1 and accepted[0]["attempt_id"] == b_attempts[0]["attempt_id"]
                         and not terminal_early)
            if not (initial_ok and replay_ok):
                errors.append("restart_evidence_inconsistent")
    elif trace.get("restart_checks"):
        errors.append("unexpected_restart_evidence")
    if case.get("requires_escalation"):
        for instruction in trace["instructions"]:
            instruction_id, deadline = instruction["instruction_id"], instruction["deadline_tick"]
            required = (("ESCALATION", "human_review"), ("NOTICE_DECISION", "customer_notice_due"))
            for kind, action in required:
                matching = [row for row in trace["bank_events"] if row.get("instruction_id") == instruction_id
                            and row.get("kind") == kind and row.get("action") == action
                            and row.get("authority") == "continuity_policy_fixture" and row.get("tick") == deadline]
                if len(matching) != 1:
                    errors.append(f"{kind.lower()}_missing_or_invalid:{instruction_id}")
            notices = [row for row in snapshots if row.get("snapshot", {}).get("instruction_id") == instruction_id
                       and row.get("customer_notice_due_tick") == deadline
                       and row.get("operator_decision") == "hold_and_escalate"]
            if len(notices) != 1:
                errors.append(f"deadline_decision_missing_or_invalid:{instruction_id}")
    return errors


def score(trace_dir, output, expected):
    cases = expected["case_expectations"]
    scenario = json.loads((BASE / "scenarios-v2.json").read_text())
    rows = []
    failures = []
    for path in sorted(trace_dir.glob("CC*-r*.json")):
        trace = json.loads(path.read_text())
        result = evaluate(trace)
        case_id = result["case_id"]
        expectation = cases[case_id]
        financial = [i["financial"] for i in result["instructions"]]
        observed = financial[0] if len(set(financial)) == 1 else "mixed"
        evidence_complete = all(i["financial_evidence_complete"] for i in result["instructions"])
        policy = result["recovery_policy"]
        reservations = {i["reservation_integrity"] for i in result["instructions"]}
        reservation = next(iter(reservations)) if len(reservations) == 1 else "mixed"
        expected_hold = scenario["amount_minor"] if expectation["reservation_integrity"] == "pending_hold" else 0
        hold_match = all(i["outstanding_hold_minor"] == expected_hold for i in result["instructions"])
        assertion_errors = scenario_assertions(trace, scenario)
        local = result["provider_local"]
        local_match = local == expectation["provider_local"] or (
            expectation["provider_local"] == "inconclusive_or_alert" and local in ("inconclusive", "alert"))
        match = (observed == expectation["financial"] and result["decision"] == expectation["decision"]
                 and policy == expectation["recovery_policy"] and
                 reservation == expectation["reservation_integrity"] and hold_match and
                 evidence_complete == expectation["evidence_complete"] and local_match
                 and not assertion_errors)
        if not match:
            failures.append(f"{path.name}: observed {observed}, {result['decision']}, {policy}, "
                            f"evidence_complete={evidence_complete}, reservation={reservation}, "
                            f"hold_match={hold_match}, assertions={assertion_errors}, {local}")
        rows.append({"trace": path.name, "case_id": case_id, "repetition": result["repetition"],
                     "expected": expectation["financial"], "observed": observed,
                     "decision": result["decision"], "recovery_policy": policy,
                     "reservation_integrity": reservation, "outstanding_hold_minor":
                     [i["outstanding_hold_minor"] for i in result["instructions"]],
                     "scenario_assertion_errors": assertion_errors,
                     "financial_evidence_complete": evidence_complete,
                     "provider_local": local, "match": match,
                     "provenance": result["provenance"], "instructions": result["instructions"]})
    required = {(c["id"], r) for c in scenario["cases"] for r in range(1, scenario["repetitions"] + 1)}
    actual = [(r["case_id"], r["repetition"]) for r in rows]
    if set(actual) != required or len(actual) != len(required):
        failures.append("missing, duplicate or unexpected case/repetition")
    counts = dict(sorted(Counter(r["observed"] for r in rows).items()))
    by_case = {case: {"traces": sum(r["case_id"] == case for r in rows),
                      "matched": sum(r["case_id"] == case and r["match"] for r in rows)} for case in cases}
    provider_misses = sum(r["observed"] in ("duplicate_settlement", "unpaid") and r["provider_local"] == "clean" for r in rows)
    clean_cases = {"CC01", "CC03", "CC06", "CC08"}
    false_positives = sum(r["case_id"] in clean_cases and r["observed"] != "paid_once" for r in rows)
    summary = {"schema": "cross-channel-result-v4", "trace_count": len(rows), "verdict_counts": counts,
               "by_case": by_case, "injected_discrepancy_traces": sum(
                   r["case_id"] in {"CC02", "CC07", "CC09", "CC10"} for r in rows),
               "inconclusive_financial_traces": counts.get("unresolved", 0) + counts.get("linkage_gap", 0),
               "external_runs_attempted": 0, "blocked_external_runs": 0,
               "scenario_assertion_failures": sum(bool(r["scenario_assertion_errors"]) for r in rows),
               "matched_expectations": sum(r["match"] for r in rows), "provider_local_missed_duplicate_or_unpaid": provider_misses,
               "clean_control_traces": sum(r["case_id"] in clean_cases for r in rows),
               "clean_control_false_positives": false_positives, "failures": failures,
               "rows": rows}
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "results.json", summary)
    with (output / "results.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["trace", "case_id", "repetition", "expected", "observed",
                                                        "decision", "recovery_policy", "financial_evidence_complete",
                                                        "reservation_integrity", "outstanding_hold_minor", "scenario_assertion_errors",
                                                        "provider_local", "match", "provenance"])
        writer.writeheader()
        writer.writerows({k: v for k, v in row.items() if k != "instructions"} for row in rows)
    lines = ["OpenInstantBridge cross-channel recovery | synthetic evaluation", "",
             f"Traces: {len(rows)} | expected matches: {summary['matched_expectations']} | failures: {len(failures)}",
             "Financial verdicts: " + "; ".join(f"{key}={value}" for key, value in counts.items()),
             "Recovery policy: " + "; ".join(
                 f"{key}={value}" for key, value in sorted(Counter(r['recovery_policy'] for r in rows).items())),
             f"Complete financial evidence: {sum(r['financial_evidence_complete'] for r in rows)}/{len(rows)} traces.",
             f"Scenario assertion failures: {summary['scenario_assertion_failures']}.",
             f"Provider-only baseline missed {provider_misses} duplicate or unpaid traces.",
             f"Clean controls: {summary['clean_control_traces']}; false positives: {false_positives}.", "",
             "Case  Decision  Policy  Financial verdict  Provider-local  Traces"]
    for case in cases:
        subset = [r for r in rows if r["case_id"] == case]
        lines.append(f"{case}  {subset[0]['decision'] if subset else '-'}  "
                     f"{subset[0]['recovery_policy'] if subset else '-'}  {subset[0]['observed'] if subset else '-'}  "
                     f"{subset[0]['provider_local'] if subset else '-'}  {len(subset)}")
    lines += ["", "Worked double payment CC02: A and unsafe B each settle USD 100 at ticks 12 and 27.",
              "The bank records two USD 100 debits, then a USD 100 correction at tick 45.",
              "Final bank balance is USD 900; two settlements remain a proven duplicate.",
              "Worked unpaid CC04: A rejects at tick 11; B is withheld. At tick 50,",
              "escalation and a customer-notice decision are logged. No settlement exists.",
              "", "Only Python, SQLite, separate synthetic channels and a simulated bank executed.",
              "No production middleware, vendor core, or payment rail was exercised.",
              "See README.md for assumptions, limits, source and reproduction commands."]
    (output / "report.md").write_text("\n".join(lines) + "\n")
    pdf(output / "report.pdf", lines)
    manifest = {}
    for path in sorted(output.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS":
            manifest[str(path.relative_to(output))] = hashlib.sha256(path.read_bytes()).hexdigest()
    (output / "SHA256SUMS").write_text("".join(f"{digest}  {name}\n" for name, digest in manifest.items()))
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--traces", type=Path, help="Offline rescore saved traces; never runs the simulator")
    args = parser.parse_args()
    expected = json.loads((BASE / "expected-v4.json").read_text())
    trace_dir = args.traces or args.output / "traces"
    if not args.traces:
        scenario = json.loads((BASE / "scenarios-v2.json").read_text())
        trace_dir.mkdir(parents=True, exist_ok=True)
        for case in scenario["cases"]:
            for repetition in range(1, scenario["repetitions"] + 1):
                with tempfile.TemporaryDirectory(prefix="cross-channel-") as folder:
                    trace = run_case(case, repetition, folder)
                write_json(trace_dir / f"{case['id']}-r{repetition}.json", trace)
    summary = score(trace_dir, args.output, expected)
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))
    if summary["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
