"""Independently re-score saved reporter outputs against input and frozen labels."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess

from ingest import normalize
from run import FIX, HERE, NEGATIVES, NEGATIVE_REASONS, ROOT, SOURCES, labels, verify_inputs
from score_shared import supplement

SOURCE_FILES = {".github/workflows/ci.yml",
                *(f"evaluations/reuse_comparison_effort/{name}" for name in (
                    "CLARIFICATION-v2.md", "PROTOCOL.md", "README.md", "ingest.py",
                    "run.py", "score_shared.py", "test_effort.py", "test_review_v2.py",
                    "verify.py", "verify_saved.py", "fixtures/expected.json",
                    "fixtures/SHA256SUMS"))}


def unique(rows, key, name):
    result = {}
    for row in rows:
        identity = key(row)
        if identity in result:
            raise ValueError(f"duplicate {name}: {identity}")
        result[identity] = row
    return result


def checked_files(folder):
    required = {"results.json", "results.csv", "repetitions.json", "report.md",
                "report.pdf", "manifest.json", "manifest.md"}
    for source in SOURCES:
        required.add(f"{source}-B-normalized.json")
        for arm in ("A", "B"):
            for repetition in (1, 2, 3):
                required.add(f"{source}-{arm}-raw.json" if repetition == 1 else
                             f"{source}-{arm}-r{repetition}-raw.json")
    lines = (folder / "SHA256SUMS").read_text().splitlines()
    hashes = unique((line.split("  ", 1) for line in lines), lambda pair: pair[1], "checksum name")
    if set(hashes) != required:
        raise ValueError("saved artifact checksum coverage")
    actual = {path.name for path in folder.iterdir() if path.is_file()}
    if actual != required | {"SHA256SUMS", "timings-volatile.json"}:
        raise ValueError("saved artifact file coverage")
    for name, (expected_hash, _) in hashes.items():
        if len(expected_hash) != 64 or hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected_hash:
            raise ValueError(f"saved artifact checksum differs: {name}")


def check(folder):
    toolkit_hash = verify_inputs()
    expected = json.loads((FIX / "expected.json").read_text())
    sources = {source: normalize(json.loads((FIX / f"{source}.json").read_text()))
               for source in SOURCES}
    for source, rows in sources.items():
        if len(rows) != len(expected) or {row["case"] for row in rows} != set(expected):
            raise ValueError(f"source case coverage: {source}")
    archived = json.loads((folder / "results.json").read_text())
    repetitions = json.loads((folder / "repetitions.json").read_text())
    if archived.get("schema") != "reuse-effort-v2" or repetitions.get("schema") != "reuse-effort-repetitions-v2":
        raise ValueError("saved schema")
    if archived.get("toolkit_sha256") != toolkit_hash:
        raise ValueError("saved toolkit hash")
    if repetitions.get("total") != len(SOURCES) * 2 * len(expected) * 3:
        raise ValueError("saved repetition coverage")
    checked_files(folder)
    manifest = json.loads((folder / "manifest.json").read_text())
    if manifest.get("schema") != "reuse-effort-manifest-v2":
        raise ValueError("saved manifest schema")
    if set(manifest.get("source_sha256", {})) != SOURCE_FILES:
        raise ValueError("saved source hash coverage")
    if manifest.get("toolkit_sha256") != toolkit_hash:
        raise ValueError("saved manifest toolkit hash")
    if manifest.get("fixture_sha256sums") != hashlib.sha256(
            (FIX / "SHA256SUMS").read_bytes()).hexdigest():
        raise ValueError("saved fixture hash")
    if manifest.get("results") != {"comparison_rows": 36, "comparison_matched": 36,
                                    "repetition_rows": 108, "repetition_matched": 108,
                                    "negative_controls": 3, "negative_rejected": 3}:
        raise ValueError("saved manifest totals")
    if manifest.get("historical_v1_sha256sums") != hashlib.sha256(
            (HERE / "evidence/v1/SHA256SUMS").read_bytes()).hexdigest():
        raise ValueError("historical archive hash")
    source_commit = manifest.get("tested_source_commit", "")
    if len(source_commit) != 40 or any(ch not in "0123456789abcdef" for ch in source_commit):
        raise ValueError("tested source commit")
    source_object_available = subprocess.run(
        ["git", "cat-file", "-e", f"{source_commit}^{{commit}}"], cwd=ROOT,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    for name, expected_hash in manifest["source_sha256"].items():
        path = ROOT / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
            raise ValueError(f"saved source hash: {name}")
        if not source_object_available:
            continue
        try:
            committed = subprocess.check_output(["git", "show", f"{source_commit}:{name}"],
                                                cwd=ROOT, stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError as error:
            raise ValueError(f"tested source commit lacks: {name}") from error
        if hashlib.sha256(committed).hexdigest() != expected_hash:
            raise ValueError(f"tested source differs: {name}")
    saved_rows = unique(archived["rows"], lambda row: (row["source"], row["arm"], row["case"]),
                        "comparison row")
    saved_repetitions = unique(repetitions["rows"],
                               lambda row: (row["source"], row["arm"], row["case"], row["repetition"]),
                               "repetition row")
    keys = {(source, arm, case) for source in SOURCES for arm in ("A", "B") for case in expected}
    repeat_keys = {(source, arm, case, repetition) for source, arm, case in keys
                   for repetition in (1, 2, 3)}
    if set(saved_rows) != keys or set(saved_repetitions) != repeat_keys:
        raise ValueError("saved result coverage")
    count = repeat_matches = 0
    for source in SOURCES:
        rows = sources[source]
        extra = supplement(rows)
        normalized = json.loads((folder / f"{source}-B-normalized.json").read_text())
        normalized_cases = unique(normalized["cases"], lambda row: row["case_id"],
                                  "normalized case")
        if set(normalized_cases) != set(expected):
            raise ValueError(f"normalized case coverage: {source}")
        for arm in ("A", "B"):
            for repetition in (1, 2, 3):
                name = (f"{source}-{arm}-raw.json" if repetition == 1 else
                        f"{source}-{arm}-r{repetition}-raw.json")
                report = json.loads((folder / name).read_text())
                native = labels(report, arm, rows)
                if arm == "B" and repetition == 1:
                    for reported in report["cases"]:
                        events = normalized_cases[reported["case_id"]]["events"]
                        if [{key: value for key, value in event.items() if key != "currency"}
                                for event in events] != reported["timeline"]:
                            raise ValueError(f"normalized/raw timeline mismatch: {source} {reported['case_id']}")
                for case, truth in expected.items():
                    actual = {**native[case], **extra[case]}
                    saved = saved_repetitions[(source, arm, case, repetition)]
                    if (actual != truth or saved.get("observed") != actual or
                            saved.get("expected") != truth or saved.get("match") is not True or
                            saved.get("repetition") != repetition):
                        raise ValueError(f"saved repetition mismatch: {source} {arm} {case} {repetition}")
                    repeat_matches += 1
                    if repetition == 1:
                        row = saved_rows[(source, arm, case)]
                        if row != {key: value for key, value in saved.items() if key != "repetition"}:
                            raise ValueError(f"saved report mismatch: {source} {arm} {case}")
                        count += 1
    negative_rows = unique(archived["negatives"], lambda row: row["source"], "negative control")
    if set(negative_rows) != set(NEGATIVES):
        raise ValueError("saved negative coverage")
    for source, reason in zip(NEGATIVES, NEGATIVE_REASONS):
        try:
            normalize(json.loads((FIX / f"{source}.json").read_text()))
        except ValueError as error:
            if str(error) != reason:
                raise ValueError(f"negative reason changed: {source}") from error
        else:
            raise ValueError(f"negative accepted: {source}")
        if negative_rows[source] != {"source": source, "rejected": True,
                                    "expected_reason": reason, "reason": f"ValueError: {reason}"}:
            raise ValueError(f"saved negative mismatch: {source}")
    if (archived.get("matched") != count or archived.get("total") != len(keys) or
            archived.get("repetition_matched") != repeat_matches or
            archived.get("repetition_total") != len(repeat_keys) or
            repetitions.get("matched") != repeat_matches or
            archived.get("negative_rejections") != len(NEGATIVES)):
        raise ValueError("saved summary mismatch")
    csv_rows = list(csv.DictReader(io.StringIO((folder / "results.csv").read_text())))
    expected_csv = {(source, arm, case, check) for source, arm, case in keys
                    for check in expected[case]}
    csv_map = unique(csv_rows, lambda row: (row["source"], row["arm"], row["case"], row["check"]),
                     "CSV row")
    if set(csv_map) != expected_csv or any(
            row["expected"] != str(saved_rows[(source, arm, case)]["expected"][check]) or
            row["observed"] != str(saved_rows[(source, arm, case)]["observed"][check]) or
            row["match"] != "True"
            for (source, arm, case, check), row in csv_map.items()):
        raise ValueError("saved CSV mismatch")
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    count = check(args.folder)
    print(f"offline saved report verification: {count}/{count}")


if __name__ == "__main__":
    main()
