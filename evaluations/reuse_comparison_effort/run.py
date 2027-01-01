"""Reproduce the frozen synthetic reuse comparison with the published ZIP."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile

from score_shared import supplement

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIX = HERE / "fixtures"
ZIP = ROOT / "evaluations/provider_toolkit/dist/provider-evaluation-kit-v1.1.1.zip"
SOURCES = ("alpha", "beta-v1", "beta-v2")
NEGATIVES = ("negative-personal-field", "negative-money-unit", "negative-duplicate-id")
NEGATIVE_REASONS = ("alpha fields", "micro unit precision", "conflicting duplicate event ID")
CHECKS = ("final_balance", "missing_posting", "extra_submission")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def verify_inputs():
    for line in (FIX / "SHA256SUMS").read_text().splitlines():
        checksum, name = line.split()
        if digest(FIX / name) != checksum:
            raise ValueError(f"frozen fixture changed: {name}")
    checksum = ZIP.with_suffix(ZIP.suffix + ".sha256").read_text().split()[0]
    if digest(ZIP) != checksum:
        raise ValueError("published toolkit ZIP changed")
    return checksum


def invoke(args):
    started = time.perf_counter_ns()
    proc = subprocess.run([str(arg) for arg in args], cwd=ROOT, capture_output=True, text=True)
    return proc.returncode, time.perf_counter_ns() - started, proc.stderr.strip()


def expected_native(row):
    return {
        "final_balance": "undetermined" if row["core"] is None else
                         "issue" if row["bridge"] != row["core"] else "clean",
        "missing_posting": "undetermined" if row["posting"] is None else
                           "issue" if row["posting"] == 0 else "clean",
        "extra_submission": "issue" if row["submission"] > 1 else "clean",
    }


def labels(report, arm, source_rows):
    """Check exact reporter coverage and consistency with input observations."""
    source = {row["case"]: row for row in source_rows}
    if len(source) != len(source_rows):
        raise ValueError("source case IDs duplicated")
    cases = report["cases"]
    ids = [case["case_id"] for case in cases]
    if len(ids) != len(set(ids)) or set(ids) != set(source):
        raise ValueError("report case coverage or duplicate ID")
    result = {}
    for case in cases:
        row = source[case["case_id"]]
        financial = case["financial_effect"]
        if row["core"] is None:
            expected_financial = (None, None, None, "undetermined")
        else:
            expected_financial = (row["bridge"], row["core"],
                                  row["bridge"] - row["core"],
                                  "agree" if row["bridge"] == row["core"] else "mismatch")
        actual_financial = tuple(financial.get(key) for key in
                                 ("bridge_minor", "core_minor", "bridge_minus_core_minor", "verdict"))
        if actual_financial != expected_financial or financial.get("currency") != "USD":
            raise ValueError(f"financial effect contradicts observations: {case['case_id']}")
        native_truth = expected_native(row)
        if arm == "A":
            checks = case["observed_checks"]
            if set(checks) != set(CHECKS):
                raise ValueError(f"native check coverage: {case['case_id']}")
        else:
            units = case["assessment_units"]
            names = [unit["check"] for unit in units]
            if len(names) != len(set(names)) or set(names) != set(CHECKS):
                raise ValueError(f"assessment check coverage or duplicate: {case['case_id']}")
            if any(unit.get("expected") != native_truth[unit["check"]] for unit in units):
                raise ValueError(f"assessment expectation contradicts observations: {case['case_id']}")
            checks = {unit["check"]: unit["observed"] for unit in units}
            timeline = {}
            for event in case["timeline"]:
                key = (event["event_type"], event["source"])
                if key in timeline:
                    raise ValueError(f"duplicate timeline observation: {case['case_id']}")
                timeline[key] = event
            values = {("balance", "bridge"): ("amount_minor", row["bridge"]),
                      ("submission", "rail"): ("count", row["submission"]),
                      ("outcome", "bridge"): ("state", "COMPLETED")}
            if row["core"] is not None:
                values[("balance", "core")] = ("amount_minor", row["core"])
            if row["posting"] is not None:
                values[("posting", "core")] = ("count", row["posting"])
            if set(timeline) != set(values) or any(
                    timeline[key].get(field) != value for key, (field, value) in values.items()):
                raise ValueError(f"timeline contradicts observations: {case['case_id']}")
        if checks != native_truth:
            raise ValueError(f"native checks contradict observations: {case['case_id']}")
        result[case["case_id"]] = {"final_balance": case["financial_effect"]["verdict"],
                                   **{name: checks[name] for name in CHECKS[1:]}}
    return result


def pdf(path, lines):
    """Small deterministic, printable one-page text PDF with explicit wrapping."""
    import textwrap
    wrapped = [part for line in lines for part in (textwrap.wrap(line, 94) or [""])]
    pages = [wrapped[n:n + 58] for n in range(0, len(wrapped), 58)]
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"]
    for page in pages:
        escaped = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in page]
        stream = "BT /F1 9 Tf 44 800 Td 12 TL\n" + "\n".join(
            f"({line}) Tj T*" for line in escaped) + "\nET"
        data = stream.encode("latin-1", errors="replace")
        content_id = len(objects) + 1
        objects.append(f"<< /Length {len(data)} >>\nstream\n".encode() + data + b"endstream")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode())
    page_ids = list(range(5, len(objects) + 1, 2))
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(f'{n} 0 R' for n in page_ids)}] /Count {len(page_ids)} >>".encode()
    data = b"%PDF-1.4\n"
    offsets = [0]
    for n, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{n} 0 obj\n".encode() + obj + b"\nendobj\n"
    start = len(data)
    data += f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode()
    data += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    data += f"trailer << /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    path.write_bytes(data)


def run(output, repetitions=3):
    output.mkdir(parents=True, exist_ok=True)
    zip_hash = verify_inputs()
    expected = read(FIX / "expected.json")  # runner only; subprocess scorers never receive it
    rows, repetition_rows, timings, negatives = [], [], [], []
    with tempfile.TemporaryDirectory(prefix="reuse-effort-") as temporary:
        workspace = Path(temporary)
        setup_samples = []
        for sample in range(repetitions):
            start = time.perf_counter_ns()
            with zipfile.ZipFile(ZIP) as archive:
                archive.extractall(workspace / f"kit-{sample}")
            setup_samples.append(time.perf_counter_ns() - start)
        imported = workspace / "kit-0/evaluations/provider_toolkit/import_generic.py"
        reporter = workspace / "kit-0/evaluations/provider_toolkit/report_generic.py"
        for source in SOURCES:
            for repetition in range(repetitions):
                with tempfile.TemporaryDirectory(prefix="reuse-pair-") as run_dir:
                    folder = Path(run_dir)
                    code, ingest_ns, err = invoke((sys.executable, HERE / "ingest.py", FIX / f"{source}.json", folder))
                    if code:
                        raise RuntimeError(f"ingest {source}: {err}")
                    normalized = folder / "normalized.json"
                    for arm in ("A", "B"):
                        output_report = folder / f"{arm}.json"
                        start = time.perf_counter_ns()
                        if arm == "A":
                            code, _, err = invoke((sys.executable, ROOT / "evaluations/reuse_comparison/standalone.py",
                                                   folder / "export.json", folder / "mapping.json",
                                                   folder / "expectations.json", folder / "alerts.json", output_report))
                        else:
                            code, _, err = invoke((sys.executable, imported, folder / "export.json",
                                                   folder / "mapping.json", normalized))
                            if code == 0:
                                code, _, err = invoke((sys.executable, reporter, normalized,
                                                       folder / "expectations.json", folder / "alerts.json", output_report))
                        elapsed = time.perf_counter_ns() - start
                        if code:
                            raise RuntimeError(f"{source} {arm}: {err}")
                        raw = read(output_report)
                        source_rows = read(folder / "supplement.json")
                        if {row["case"] for row in source_rows} != set(expected) or len(source_rows) != len(expected):
                            raise ValueError(f"source case coverage: {source}")
                        native = labels(raw, arm, source_rows)
                        extra = supplement(source_rows)
                        if set(native) != set(expected) or set(extra) != set(expected):
                            raise ValueError(f"report case coverage: {source} {arm}")
                        shutil.copyfile(output_report, output / (
                            f"{source}-{arm}-raw.json" if repetition == 0 else
                            f"{source}-{arm}-r{repetition + 1}-raw.json"))
                        if repetition == 0:
                            if arm == "B":
                                shutil.copyfile(normalized, output / f"{source}-B-normalized.json")
                        for case in sorted(expected):
                            actual = {**native[case], **extra[case]}
                            truth = expected[case]
                            row = {"source": source, "arm": arm, "case": case, "expected": truth,
                                   "observed": actual, "match": actual == truth}
                            repetition_rows.append({**row, "repetition": repetition + 1})
                            if repetition == 0:
                                rows.append(row)
                        timings.append({"source": source, "arm": arm, "repetition": repetition + 1,
                                        "setup_ingest_ns": ingest_ns, "execution_ns": elapsed})
        for source, expected_reason in zip(NEGATIVES, NEGATIVE_REASONS):
            with tempfile.TemporaryDirectory(prefix="reuse-negative-") as run_dir:
                folder = Path(run_dir)
                code, _, err = invoke((sys.executable, HERE / "ingest.py", FIX / f"{source}.json", folder))
                negatives.append({"source": source, "rejected": code != 0 and expected_reason in err,
                                  "expected_reason": expected_reason,
                                  "reason": err.splitlines()[-1] if err else ""})
    result = {"schema": "reuse-effort-v2", "toolkit_sha256": zip_hash,
              "protocol_commit": "c266588", "common_v1_commit": "6884e32",
              "migration_commit": "3a7f579", "rows": rows, "negatives": negatives,
              "matched": sum(row["match"] for row in rows), "total": len(rows),
              "repetition_matched": sum(row["match"] for row in repetition_rows),
              "repetition_total": len(repetition_rows),
              "negative_rejections": sum(n["rejected"] for n in negatives)}
    write(output / "results.json", result)
    write(output / "repetitions.json", {"schema": "reuse-effort-repetitions-v2",
                                         "rows": repetition_rows,
                                         "matched": result["repetition_matched"],
                                         "total": result["repetition_total"]})
    with (output / "results.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("source", "arm", "case", "check", "expected", "observed", "match"))
        for row in rows:
            for key in expected[row["case"]]:
                writer.writerow((row["source"], row["arm"], row["case"], key,
                                 row["expected"][key], row["observed"][key],
                                 row["expected"][key] == row["observed"][key]))
    write(output / "timings-volatile.json", {"kit_extraction_samples_ns": setup_samples,
          "standalone_setup_samples_ns": [0] * repetitions, "measurements": timings,
          "median_execution_ns": {f"{source}-{arm}": int(statistics.median(
              t["execution_ns"] for t in timings if t["source"] == source and t["arm"] == arm))
              for source in SOURCES for arm in ("A", "B")}})
    lines = ["Synthetic reuse effort comparison", f"Matched {result['matched']}/{result['total']} case-arm-format rows",
             f"All repetitions {result['repetition_matched']}/{result['repetition_total']} matched",
             f"Negative controls rejected {result['negative_rejections']}/{len(negatives)}",
             "Existing standalone and published toolkit; shared ingress/supplement counted separately.",
             "Author run only. No provider, bank, productivity, cost or time-saving claim."]
    for row in rows:
        lines.append(f"{row['source']} {row['arm']} {row['case']}: {'PASS' if row['match'] else 'FAIL'} " +
                     ", ".join(f"{key}={row['observed'][key]}" for key in row["observed"]))
    (output / "report.md").write_text("# Synthetic reuse effort comparison\n\n" + "\n\n".join(lines[1:]) + "\n")
    pdf(output / "report.pdf", lines)
    names = sorted(p.name for p in output.iterdir() if p.is_file() and p.name not in
                   ("SHA256SUMS", "timings-volatile.json", "manifest.md"))
    (output / "SHA256SUMS").write_text("".join(f"{digest(output / name)}  {name}\n" for name in names))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("repetitions must be positive")
    result = run(args.output, args.repetitions)
    print(f"{result['matched']}/{result['total']} rows; {result['negative_rejections']}/{len(NEGATIVES)} negatives rejected")
    return 0 if (result["matched"] == result["total"] == len(SOURCES) * 2 * len(read(FIX / "expected.json"))
                 and result["repetition_matched"] == result["repetition_total"]
                 == args.repetitions * result["total"]
                 and result["negative_rejections"] == len(NEGATIVES)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
