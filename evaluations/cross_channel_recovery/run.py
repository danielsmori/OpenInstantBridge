"""Generate or independently rescore the versioned synthetic evaluation."""
import argparse
import csv
import hashlib
import json
import tempfile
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
    """Small dependency-free, single-page US Letter text report."""
    def escape(s):
        return str(s).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content = "BT /F1 10 Tf 48 744 Td 13 TL " + " ".join(
        f"({escape(line[:105])}) Tj T*" for line in lines[:50]) + " ET"
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               f"<< /Length {len(content.encode())} >>\nstream\n{content}\nendstream"]
    data = b"%PDF-1.4\n"
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{index} 0 obj\n{obj}\nendobj\n".encode()
    xref = len(data)
    data += f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode()
    for offset in offsets[1:]:
        data += f"{offset:010d} 00000 n \n".encode()
    data += f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(data)


def score(trace_dir, output, expected):
    cases = expected["case_expectations"]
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
        local = result["provider_local"]
        local_match = local == expectation["provider_local"] or (
            expectation["provider_local"] == "inconclusive_or_alert" and local in ("inconclusive", "alert"))
        match = (observed == expectation["financial"] and result["decision"] == expectation["decision"]
                 and policy == expectation["recovery_policy"] and
                 evidence_complete == expectation["evidence_complete"] and local_match)
        if not match:
            failures.append(f"{path.name}: observed {observed}, {result['decision']}, {policy}, "
                            f"evidence_complete={evidence_complete}, {local}")
        rows.append({"trace": path.name, "case_id": case_id, "repetition": result["repetition"],
                     "expected": expectation["financial"], "observed": observed,
                     "decision": result["decision"], "recovery_policy": policy,
                     "financial_evidence_complete": evidence_complete,
                     "provider_local": local, "match": match,
                     "provenance": result["provenance"], "instructions": result["instructions"]})
    scenario = json.loads((BASE / "scenarios-v1.json").read_text())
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
    summary = {"schema": "cross-channel-result-v2", "trace_count": len(rows), "verdict_counts": counts,
               "by_case": by_case, "injected_discrepancy_traces": sum(
                   r["case_id"] in {"CC02", "CC07", "CC09", "CC10"} for r in rows),
               "inconclusive_financial_traces": counts.get("unresolved", 0) + counts.get("linkage_gap", 0),
               "external_runs_attempted": 0, "blocked_external_runs": 0,
               "matched_expectations": sum(r["match"] for r in rows), "provider_local_missed_duplicate_or_unpaid": provider_misses,
               "clean_control_traces": sum(r["case_id"] in clean_cases for r in rows),
               "clean_control_false_positives": false_positives, "failures": failures,
               "rows": rows}
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "results.json", summary)
    with (output / "results.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["trace", "case_id", "repetition", "expected", "observed",
                                                        "decision", "recovery_policy", "financial_evidence_complete",
                                                        "provider_local", "match", "provenance"])
        writer.writeheader()
        writer.writerows({k: v for k, v in row.items() if k != "instructions"} for row in rows)
    lines = ["OpenInstantBridge cross-channel recovery | synthetic evaluation", "",
             f"Traces: {len(rows)} | expected matches: {summary['matched_expectations']} | failures: {len(failures)}",
             f"Financial verdicts: {counts}",
             f"Recovery policy: {dict(sorted(Counter(r['recovery_policy'] for r in rows).items()))}",
             f"Complete financial evidence: {sum(r['financial_evidence_complete'] for r in rows)}/{len(rows)} traces.",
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
    expected = json.loads((BASE / "expected-v2.json").read_text())
    trace_dir = args.traces or args.output / "traces"
    if not args.traces:
        scenario = json.loads((BASE / "scenarios-v1.json").read_text())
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
