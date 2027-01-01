"""Regression checks for repetitions, coverage, archived semantics and ingress."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import ingest
import run
import verify_saved


def rehash(folder):
    names = sorted(path.name for path in folder.iterdir() if path.is_file() and
                   path.name not in ("SHA256SUMS", "timings-volatile.json"))
    (folder / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256((folder / name).read_bytes()).hexdigest()}  {name}\n"
        for name in names))


def fixture(name):
    return run.read(run.FIX / f"{name}.json")


class ReviewV2(unittest.TestCase):
    def test_every_repetition_is_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "run"
            result = run.run(output)
            self.assertEqual((result["repetition_matched"], result["repetition_total"]), (108, 108))
            self.assertEqual(len(run.read(output / "repetitions.json")["rows"]), 108)
            original = run.invoke
            calls = 0

            def inject(args):
                nonlocal calls
                response = original(args)
                if str(args[1]).endswith("standalone.py"):
                    calls += 1
                    if calls == 2:
                        report = run.read(Path(args[-1]))
                        report["cases"][0]["observed_checks"]["extra_submission"] = "issue"
                        run.write(Path(args[-1]), report)
                return response

            with patch.object(run, "invoke", inject), self.assertRaisesRegex(
                    ValueError, "native checks contradict observations"):
                run.run(Path(temp) / "mutated")

    def test_live_duplicate_cases_and_assessment_checks(self):
        rows = ingest.normalize(fixture("alpha"))
        for arm in ("A", "B"):
            report = run.read(run.HERE / f"evidence/v1/alpha-{arm}-raw.json")
            duplicate = copy.deepcopy(report["cases"][0])
            if arm == "A":
                duplicate["observed_checks"]["extra_submission"] = "issue"
            report["cases"].insert(0, duplicate)
            with self.subTest(arm=arm), self.assertRaisesRegex(ValueError, "duplicate ID"):
                run.labels(report, arm, rows)
        report = run.read(run.HERE / "evidence/v1/alpha-B-raw.json")
        report["cases"][0]["assessment_units"].insert(
            0, copy.deepcopy(report["cases"][0]["assessment_units"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            run.labels(report, "B", rows)

    def test_archived_rehashed_contradictions(self):
        original = run.HERE / "evidence/v2"
        with tempfile.TemporaryDirectory() as temp:
            for name, file, mutate, reason in (
                    ("raw_duplicate_A", "alpha-A-raw.json",
                     lambda x: x["cases"].insert(0, copy.deepcopy(x["cases"][0])), "duplicate ID"),
                    ("raw_duplicate_B", "alpha-B-raw.json",
                     lambda x: x["cases"].insert(0, copy.deepcopy(x["cases"][0])), "duplicate ID"),
                    ("core_A", "alpha-A-raw.json",
                     lambda x: x["cases"][0]["financial_effect"].update(core_minor=99900), "financial effect"),
                    ("core_B", "alpha-B-raw.json",
                     lambda x: x["cases"][0]["financial_effect"].update(core_minor=99900), "financial effect"),
                    ("balance_A", "alpha-A-raw.json",
                     lambda x: x["cases"][0]["observed_checks"].update(final_balance="issue"), "native checks"),
                    ("balance_B", "alpha-B-raw.json",
                     lambda x: x["cases"][0]["assessment_units"][0].update(observed="issue"), "native checks"),
                    ("duplicate_row", "results.json",
                     lambda x: x["rows"].insert(0, dict(x["rows"][0], match=False)), "duplicate comparison row"),
                    ("negative", "results.json",
                     lambda x: x["negatives"][0].update(rejected=False), "saved negative mismatch"),
                    ("late_rep", "alpha-A-r2-raw.json",
                     lambda x: x["cases"][0]["observed_checks"].update(extra_submission="issue"), "native checks")):
                with self.subTest(name=name):
                    folder = Path(temp) / name
                    shutil.copytree(original, folder)
                    path = folder / file
                    data = run.read(path)
                    mutate(data)
                    run.write(path, data)
                    rehash(folder)
                    with self.assertRaisesRegex(ValueError, reason):
                        verify_saved.check(folder)

    def test_required_hash_coverage(self):
        original = run.HERE / "evidence/v2"
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "saved"
            shutil.copytree(original, folder)
            self.assertEqual(verify_saved.check(folder), 36)
            sums = (folder / "SHA256SUMS").read_text().splitlines()
            (folder / "SHA256SUMS").write_text("\n".join(sums[:-1]) + "\n")
            with self.assertRaisesRegex(ValueError, "checksum coverage"):
                verify_saved.check(folder)

    def test_shallow_checkout_uses_pinned_file_hashes(self):
        archive = run.HERE / "evidence/v2"
        with patch.object(verify_saved.subprocess, "run") as probe:
            probe.return_value.returncode = 1
            self.assertEqual(verify_saved.check(archive), 36)

    def test_blank_reference_and_missing_submission(self):
        for source in run.SOURCES:
            raw = fixture(source)
            for field in ("references", "submission"):
                altered = copy.deepcopy(raw)
                if source == "alpha":
                    obs = altered["records"][0]["observations"]
                    obs[field] = ["  "] if field == "references" else None
                elif source == "beta-v1":
                    rail = altered["rail"][0]
                    rail["original_ids" if field == "references" else "submission_count"] = (
                        ["  "] if field == "references" else None)
                else:
                    rail = altered["records"][0]["transaction"]["rail"]
                    rail["original" if field == "references" else "submissions"] = (
                        [{"kind": "provider", "value": "  "}] if field == "references" else None)
                with self.subTest(source=source, field=field), self.assertRaisesRegex(
                        ValueError, "reference/feed type" if field == "references" else
                        "submission count required"):
                    ingest.normalize(altered)


if __name__ == "__main__":
    unittest.main()
