"""Build a deterministic, self-contained, credential-free offline evaluation ZIP."""
import argparse
import hashlib
import json
import tempfile
import zipfile
from pathlib import Path

from control import write_bundle as control_bundle
from historical import write_bundle as historical_bundle
from make_samples import make as make_samples

ROOT = Path(__file__).resolve().parents[2]
KIT = Path(__file__).resolve().parent
VERSION = "1.1.1"


def build(output):
    paths = []
    for name in ("ALERTS.md", "README.md", "FIELD-DICTIONARY.md", "QUESTIONNAIRE.md",
                 "CAPABILITIES.md", "SOURCE-TO-TEST.md",
                 "model.py", "scorer.py", "run.py", "control.py", "historical.py",
                 "import_generic.py", "make_samples.py", "example.py",
                 "report.py", "report_generic.py", "report_pdf.py", "generate_evidence.py"):
        paths.append(KIT / name)
    paths.extend((KIT / "schema").glob("*.json"))
    overnight = ROOT / "evaluations/overnight-core-recovery"
    paths.extend(overnight / name for name in ("evaluate.py", "fixture.json", "after-fixture.json"))
    paths.extend((overnight / "evidence/raw").glob("*.json"))
    paths.extend((overnight / "evidence/after/raw").glob("*.json"))
    content = {path.relative_to(ROOT).as_posix(): path.read_bytes() for path in paths}
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        control_bundle(folder)
        historical_bundle(folder)
        make_samples(folder)
        for path in folder.glob("*.json"):
            content["samples/" + path.name] = path.read_bytes()
    report_dir = ROOT / "docs/reliability/evidence/provider-evaluation-2026-12-15/results"
    for name in ("overnight-incident.json", "overnight-incident.pdf", "results-summary.json",
                 "project-incident.json", "project-incident.pdf",
                 "partial-incident.json", "partial-incident.pdf"):
        content["reports/" + name] = (report_dir / name).read_bytes()
    diagnostic_dir = report_dir.parent / "diagnostics"
    for path in sorted(diagnostic_dir.iterdir()):
        if path.suffix in (".json", ".md"):
            content["reports/diagnostics/" + path.name] = path.read_bytes()
    manifest = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(content.items())}
    content["SHA256SUMS.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(content.items()):
            entry = zipfile.ZipInfo(name, date_time=(2026, 12, 15, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return hashlib.sha256(output.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", default=str(KIT / "dist" / f"provider-evaluation-kit-v{VERSION}.zip"))
    args = parser.parse_args()
    print(build(args.output))
