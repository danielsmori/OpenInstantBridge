"""One-command offline kit example; produces historical, control and portability results."""
import hashlib
import json
from pathlib import Path

from control import write_bundle as control_bundle
from historical import write_bundle as historical_bundle
from import_generic import convert
from make_samples import make as make_samples
from model import read_json, write_json
from report import build_report
from scorer import score

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"


def main():
    output = ROOT / "results"
    output.mkdir(exist_ok=True)
    if (ROOT / "SHA256SUMS.json").exists():
        hashes = read_json(ROOT / "SHA256SUMS.json")
        for name, digest in hashes.items():
            if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"kit checksum mismatch: {name}")
    else:
        SAMPLES.mkdir(exist_ok=True)
        control_bundle(SAMPLES)
        historical_bundle(SAMPLES)
        make_samples(SAMPLES)
    for label in ("before", "after", "control"):
        prefix = "control" if label == "control" else label
        result = score(*(read_json(SAMPLES / f"{prefix}-{name}.json")
                         for name in ("observations", "expectations", "alerts")))
        write_json(output / f"{label}-score.json", result)
        if label in ("before", "after"):
            expected = 30 if label == "before" else 36
            if sum(c["financial_effect"]["verdict"] == "agree" for c in result["cases"]) != expected:
                raise ValueError(f"{label} terminal balance count changed")
            print(f"{label}: {expected}/36 terminal balances agree; native alert feed missing")
        else:
            print("control: " + ", ".join(f"{k}={result['metrics']['all'][k]}"
                                          for k in ("TP", "FN", "FP", "TN")))
    expected = read_json(SAMPLES / "sample-expectations.json")
    alerts = read_json(SAMPLES / "sample-alerts.json")
    mapping = read_json(SAMPLES / "mock-provider-mapping.json")
    project = read_json(SAMPLES / "project-observations.json")
    mock = convert(read_json(SAMPLES / "mock-provider-export.json"), mapping)
    partial = convert(read_json(SAMPLES / "partial-provider-export.json"), mapping)
    a, b, c = [score(observations, expected, alerts) for observations in (project, mock, partial)]
    if a != b:
        raise ValueError("equivalent project and mock exports produced different findings")
    if c["cases"][0]["financial_effect"]["verdict"] != "undetermined":
        raise ValueError("partial export should leave final balance undetermined")
    for name, result in (("project", a), ("mock", b), ("partial", c)):
        write_json(output / f"{name}-score.json", result)
    report = build_report()
    write_json(output / "overnight-incident.json", report)
    if (ROOT / "reports/overnight-incident.json").exists() and (
            read_json(ROOT / "reports/overnight-incident.json") != report):
        raise ValueError("archived incident report differs from reproducible trace result")
    print("portability: project and mock results identical; partial final balance undetermined")
    print("report: 36 paired runs; PDF supplied in reports/ (optional renderer for regeneration)")
    print(f"results: {output}")


if __name__ == "__main__":
    main()
