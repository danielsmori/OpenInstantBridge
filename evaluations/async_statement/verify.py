#!/usr/bin/env python3
"""One-command verification of pinned synthetic asynchronous statement evidence."""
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


def files(path):
    return {str(item.relative_to(path)): item.read_bytes()
            for item in path.rglob("*") if item.is_file()
            and item.name not in ("manifest.json", "manifest.md", "outside-review.md")}


def main():
    manifest = json.loads((ARCHIVE / "manifest.json").read_text())
    for name, expected in manifest["source_sha256"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise AssertionError("pinned source differs: " + name)
    for archive in (*HISTORICAL, ARCHIVE):
        for line in (archive / "SHA256SUMS").read_text().splitlines():
            expected, relative = line.split("  ", 1)
            if hashlib.sha256((archive / relative).read_bytes()).hexdigest() != expected:
                raise AssertionError("archived checksum differs: " + relative)
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s",
                    str(HERE), "-p", "test_*.py"], cwd=ROOT, check=True)
    with tempfile.TemporaryDirectory(prefix="async-statement-verify-") as temp:
        fresh = Path(temp) / "fresh"
        offline = Path(temp) / "offline"
        command = [sys.executable, str(HERE / "run.py")]
        subprocess.run(command + ["--output", str(fresh)], cwd=ROOT, check=True)
        subprocess.run(command + ["--traces", str(ARCHIVE / "traces"),
                                  "--output", str(offline)], cwd=ROOT, check=True)
        a, b = files(ARCHIVE), files(fresh)
        if a != b:
            mismatches = sorted(set(a) ^ set(b) | {
                key for key in a.keys() & b.keys() if a[key] != b[key]})
            raise AssertionError("fresh evidence differs: " + ", ".join(mismatches))
        for name in ("results.json", "results.csv", "report.md", "report.pdf"):
            if (ARCHIVE / name).read_bytes() != (offline / name).read_bytes():
                raise AssertionError("offline rescoring differs: " + name)
    print("Verified pinned source, 10 cases, 15 as-of snapshots, raw/normalized "
          "evidence, PDF and hashes")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"verification failed: {error}", file=sys.stderr)
        raise SystemExit(1)
