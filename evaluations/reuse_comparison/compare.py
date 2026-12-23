"""Run both frozen solutions, retain raw reports, and check independent parity."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIX = HERE / "fixtures"
ZIP = ROOT / "evaluations/provider_toolkit/dist/provider-evaluation-kit-v1.1.1.zip"
CHECK_ORDER = ("final_balance", "missing_posting", "extra_submission")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(args, output, kit=None):
    start = time.perf_counter_ns()
    proc = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, check=False)
    def portable(value):
        value = str(value)
        if value == sys.executable:
            return "python3"
        if kit is not None:
            value = value.replace(str(kit), "<toolkit-extraction>")
        return value.replace(str(ROOT), "<checkout>")
    return {"command": [portable(x) for x in args], "returncode": proc.returncode,
            "elapsed_ns": time.perf_counter_ns() - start,
            "stdout": portable(proc.stdout), "stderr": portable(proc.stderr),
            "report_exists": output.exists()}


def projection(report, arm):
    result = {}
    for case in report["cases"]:
        financial = case["financial_effect"]
        checks = (case["observed_checks"] if arm == "A" else
                  {u["check"]: u["observed"] for u in case["assessment_units"]})
        result[case["case_id"]] = {
            "transaction_outcome": case["transaction_outcome"],
            "financial": [financial[k] for k in
                          ("verdict", "bridge_minor", "core_minor", "bridge_minus_core_minor")],
            "checks": [checks[k] for k in CHECK_ORDER]}
    return result


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    expected_hashes = {name: checksum for checksum, name in
                       (line.split() for line in (FIX / "SHA256SUMS").read_text().splitlines())}
    for name, expected in expected_hashes.items():
        if digest(FIX / name) != expected:
            raise ValueError(f"frozen fixture changed: {name}")
    zip_hash = (ZIP.with_suffix(ZIP.suffix + ".sha256")).read_text().split()[0]
    if digest(ZIP) != zip_hash:
        raise ValueError("published toolkit ZIP checksum differs")
    expected = json.loads((FIX / "expected-projection.json").read_text())
    cases = (("primary-a", "export-a.json", "mapping-a.json"),
             ("primary-b", "export-b.json", "mapping-b.json"),
             ("holdout-a", "holdout-a.json", "mapping-a.json"),
             ("holdout-b", "holdout-b.json", "mapping-b.json"),
             ("malformed-extra", "malformed-extra.json", "mapping-a.json"),
             ("contradictory", "export-a.json", "mapping-a.json"))
    records = []
    with tempfile.TemporaryDirectory(prefix="reuse-kit-") as temp:
        kit = Path(temp)
        with zipfile.ZipFile(ZIP) as archive:
            archive.extractall(kit)
        imported = kit / "evaluations/provider_toolkit/import_generic.py"
        report_script = kit / "evaluations/provider_toolkit/report_generic.py"
        for label, export_name, mapping_name in cases:
            negative = label in ("malformed-extra", "contradictory")
            expectation_name = ("contradictory-expectations.json" if label == "contradictory"
                                else "expectations.json")
            directory = output / label
            directory.mkdir(exist_ok=True)
            entry = {"variant": label, "negative": negative, "arms": {}}
            for arm in ("A", "B"):
                report_path = directory / f"{arm}-report.json"
                commands = []
                if arm == "A":
                    commands.append(command([sys.executable, HERE / "standalone.py",
                        FIX / export_name, FIX / mapping_name, FIX / expectation_name,
                        FIX / "alerts.json", report_path], report_path, kit))
                else:
                    normalized = directory / "B-normalized.json"
                    commands.append(command([sys.executable, imported, FIX / export_name,
                                              FIX / mapping_name, normalized], normalized, kit))
                    if commands[-1]["returncode"] == 0:
                        commands.append(command([sys.executable, report_script, normalized,
                            FIX / expectation_name, FIX / "alerts.json", report_path], report_path, kit))
                succeeded = bool(commands and commands[-1]["returncode"] == 0 and report_path.exists())
                row = {"commands": commands, "succeeded": succeeded,
                       "report_exists": report_path.exists(),
                       "elapsed_ns_total": sum(c["elapsed_ns"] for c in commands)}
                if succeeded:
                    row["projection"] = projection(json.loads(report_path.read_text()), arm)
                entry["arms"][arm] = row
            if negative:
                tokens = (("unknown export field", "unexpected fields") if label == "malformed-extra"
                          else ("contradictory expectation", "fixture contradicts observations"))
                entry["pass"] = all(
                    not entry["arms"][arm]["succeeded"] and
                    not entry["arms"][arm]["report_exists"] and
                    token in entry["arms"][arm]["commands"][-1]["stderr"]
                    for arm, token in zip(("A", "B"), tokens))
            else:
                entry["pass"] = all(x["succeeded"] and x["projection"] == expected
                                    for x in entry["arms"].values())
            records.append(entry)
    result = {"schema": "reuse-comparison-v1", "toolkit_zip_sha256": zip_hash,
              "frozen_fixture_sha256": digest(FIX / "SHA256SUMS"),
              "variants": records, "passed": sum(x["pass"] for x in records),
              "total": len(records)}
    (output / "comparison.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output)
    print(f"{result['passed']}/{result['total']} variants passed")
    return 0 if result["passed"] == result["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
