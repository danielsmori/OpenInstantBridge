"""Regenerate the dated synthetic evaluation bundle, manifest and printable report."""
import argparse
import hashlib
import json
from pathlib import Path

from control import write_bundle as control_bundle
from historical import write_bundle as historical_bundle
from import_generic import convert
from make_samples import make as make_samples
from model import read_json, write_json
from report import build_report
from report_generic import build as build_generic_report
from scorer import score


def generate(folder, pdf=True):
    folder = Path(folder)
    inputs, results = folder / "inputs", folder / "results"
    control_bundle(inputs)
    historical_bundle(inputs)
    make_samples(inputs)
    for label in ("before", "after", "control"):
        output = score(*(read_json(inputs / f"{label}-{name}.json")
                         for name in ("observations", "expectations", "alerts")))
        write_json(results / f"{label}-score.json", output)
    expected = read_json(inputs / "sample-expectations.json")
    alerts = read_json(inputs / "sample-alerts.json")
    mapping = read_json(inputs / "mock-provider-mapping.json")
    project = read_json(inputs / "project-observations.json")
    mock = convert(read_json(inputs / "mock-provider-export.json"), mapping)
    partial = convert(read_json(inputs / "partial-provider-export.json"), mapping)
    for name, observations in (("project", project), ("mock", mock), ("partial", partial)):
        write_json(results / f"{name}-score.json", score(observations, expected, alerts))
    if read_json(results / "project-score.json") != read_json(results / "mock-score.json"):
        raise ValueError("portability regression")
    report = build_report()
    write_json(results / "overnight-incident.json", report)
    for name, source in (("project", project), ("partial", partial)):
        write_json(results / f"{name}-incident.json",
                   build_generic_report(source, expected, alerts))
    if pdf:
        from report_pdf import render, render_generic
        render(report, results / "overnight-incident.pdf")
        render_generic(read_json(results / "project-incident.json"),
                       results / "project-incident.pdf")
        render_generic(read_json(results / "partial-incident.json"),
                       results / "partial-incident.pdf")
    summary = {"schema": "provider-evaluation-results-v1", "date": "2026-12-15",
               "source_revision": report["source_revision"], "historical": {
                   "before_routing_expected": 36, "after_routing_expected": 36,
                   "before_balance_agree": 30, "before_balance_mismatch": 6,
                   "before_mismatch_minor": 30000, "after_balance_agree": 36,
                   "historical_alert_quality": "undetermined_missing_feed"},
               "synthetic_control": {key: read_json(results / "control-score.json")["metrics"]["all"][key]
                                     for key in ("TP", "FN", "FP", "TN")},
               "portability": "equivalent_normalized_findings",
               "partial_final_balance": read_json(results / "partial-score.json")["cases"][0]["financial_effect"]["verdict"]}
    write_json(results / "results-summary.json", summary)
    files = sorted(path for path in folder.rglob("*") if path.is_file() and path.name != "SHA256SUMS.json")
    hashes = {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in files}
    write_json(folder / "SHA256SUMS.json", hashes)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir")
    parser.add_argument("--no-pdf", action="store_true")
    args = parser.parse_args()
    print(json.dumps(generate(args.output_dir, pdf=not args.no_pdf), sort_keys=True))
