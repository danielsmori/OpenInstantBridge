#!/usr/bin/env python3
"""One-command clean-checkout verification of the synthetic audit evidence."""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVE = HERE / "evidence/v3"
HISTORICAL = (HERE / "evidence/v1", HERE / "evidence/v2")


def compare_tree(expected, observed):
    a = {str(path.relative_to(expected)): path.read_bytes()
         for path in expected.rglob("*") if path.is_file()
         and path.name not in ("manifest.json", "manifest.md", "outside-review.md")}
    b = {str(path.relative_to(observed)): path.read_bytes()
         for path in observed.rglob("*") if path.is_file()}
    if a != b:
        names = sorted(set(a) ^ set(b) | {key for key in a.keys() & b.keys()
                                        if a[key] != b[key]})
        raise AssertionError("generated evidence differs: " + ", ".join(names))


def main():
    manifest = json.loads((ARCHIVE / "manifest.json").read_text())
    for name, digest in manifest["source_sha256"].items():
        actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        if actual != digest:
            raise AssertionError("source differs from pinned evidence: " + name)
    for archive in (*HISTORICAL, ARCHIVE):
        for line in (archive / "SHA256SUMS").read_text().splitlines():
            digest, relative = line.split("  ", 1)
            if hashlib.sha256((archive / relative).read_bytes()).hexdigest() != digest:
                raise AssertionError("archived checksum mismatch: " + relative)
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s",
                    str(HERE), "-p", "test_*.py"], cwd=ROOT, check=True)
    with tempfile.TemporaryDirectory(prefix="payment-audit-verify-") as temp:
        fresh = Path(temp) / "fresh"
        offline = Path(temp) / "offline"
        command = [sys.executable, str(HERE / "run.py")]
        subprocess.run(command + ["--output", str(fresh)], cwd=ROOT, check=True)
        subprocess.run(command + ["--traces", str(ARCHIVE / "traces"),
                                  "--output", str(offline)], cwd=ROOT, check=True)
        compare_tree(ARCHIVE, fresh)
        for name in ("results.json", "results.csv", "report.md", "report.pdf"):
            if (ARCHIVE / name).read_bytes() != (offline / name).read_bytes():
                raise AssertionError("offline rescoring differs: " + name)
    print("Verified pinned source, 24 v3 traces, fresh generation, offline rescoring, "
          "PDF and v1/v2/v3 hashes")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, OSError, subprocess.CalledProcessError, ValueError) as error:
        print(f"verification failed: {error}", file=sys.stderr)
        raise SystemExit(1)
