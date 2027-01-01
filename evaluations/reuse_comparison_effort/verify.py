#!/usr/bin/env python3
"""One-command clean reproduction and saved-evidence verification."""
import subprocess
import sys
import tempfile
from pathlib import Path

from run import HERE, ROOT, run
from verify_saved import check


def main():
    archive = HERE / "evidence/v2"
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(HERE),
                    "-p", "test_*.py"], cwd=ROOT, check=True)
    if check(archive) != 36:
        raise ValueError("saved comparison coverage")
    with tempfile.TemporaryDirectory(prefix="reuse-effort-verify-") as temp:
        fresh = Path(temp) / "fresh"
        result = run(fresh)
        if (result["matched"], result["total"], result["repetition_matched"],
                result["repetition_total"], result["negative_rejections"]) != (36, 36, 108, 108, 3):
            raise ValueError("fresh comparison mismatch")
        generated = {path.name for path in fresh.iterdir() if path.is_file()
                     and path.name not in ("SHA256SUMS", "timings-volatile.json")}
        for name in generated:
            if (fresh / name).read_bytes() != (archive / name).read_bytes():
                raise ValueError(f"fresh deterministic artifact differs: {name}")
        archived = {path.name for path in archive.iterdir() if path.is_file() and
                    path.name not in ("SHA256SUMS", "timings-volatile.json", "manifest.json", "manifest.md")}
        if generated != archived:
            raise ValueError("fresh deterministic artifact coverage")
    print("Verified 36/36 comparison rows, 108/108 repetitions, 3/3 negatives, "
          "saved semantics, hashes and deterministic clean rerun")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"verification failed: {error}", file=sys.stderr)
        raise SystemExit(1)
