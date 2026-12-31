"""Re-score saved reporter outputs offline against frozen synthetic labels."""
import argparse
import hashlib
import json
from pathlib import Path

from ingest import normalize
from run import FIX, SOURCES, labels, verify_inputs
from score_shared import supplement


def check(folder):
    verify_inputs()
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        expected_hash, name = line.split()
        actual_hash = hashlib.sha256((folder / name).read_bytes()).hexdigest()
        if actual_hash != expected_hash:
            raise ValueError(f"saved artifact checksum differs: {name}")
    expected = json.loads((FIX / "expected.json").read_text())
    archived = json.loads((folder / "results.json").read_text())
    saved_rows = {(row["source"], row["arm"], row["case"]): row for row in archived["rows"]}
    if len(saved_rows) != len(SOURCES) * 2 * len(expected):
        raise ValueError("saved result coverage")
    count = 0
    for source in SOURCES:
        shared = supplement(normalize(json.loads((FIX / f"{source}.json").read_text())))
        for arm in ("A", "B"):
            report = json.loads((folder / f"{source}-{arm}-raw.json").read_text())
            native = labels(report, arm)
            if set(native) != set(expected):
                raise ValueError(f"saved report case coverage: {source} {arm}")
            for case, truth in expected.items():
                actual = {**native[case], **shared[case]}
                saved = saved_rows[(source, arm, case)]
                if actual != truth or saved["observed"] != actual or saved["expected"] != truth or not saved["match"]:
                    raise ValueError(f"saved report mismatch: {source} {arm} {case}")
                count += 1
    if archived["matched"] != count or archived["total"] != count or archived["negative_rejections"] != 3:
        raise ValueError("saved summary mismatch")
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    count = check(args.folder)
    print(f"offline saved report verification: {count}/{count}")


if __name__ == "__main__":
    main()
