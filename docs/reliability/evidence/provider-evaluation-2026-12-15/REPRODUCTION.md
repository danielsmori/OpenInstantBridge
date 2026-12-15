# Provider evaluation evidence, 2026-12-15

Base/source revision: `d9cffbac96577789c566eb4ff020e40394a1c79f` (merged overnight PRs #167 and #168). No original overnight raw trace, fixture, evaluator or historical report changed. `BASELINE-SHA256SUMS.txt` records 78 preserved files and was verified after the new work. `SHA256SUMS.json` covers the 37 generated evidence and documentation files including inputs, scores and PDFs. The compact result is `results/results-summary.json`.

The portable archive is `evaluations/provider_toolkit/dist/provider-evaluation-kit-v1.1.1.zip`; its SHA-256 is in the adjacent `.sha256` file. Reproduction from a fresh directory outside the repository:

```sh
mkdir -p /tmp/openinstantbridge-kit-check
cd /tmp/openinstantbridge-kit-check
unzip /path/to/OpenInstantBridge/evaluations/provider_toolkit/dist/provider-evaluation-kit-v1.1.1.zip
python3 evaluations/provider_toolkit/example.py
```

The command verifies the archive's internal hashes and produced 36 original and 36 corrected scored cases, six original +USD 300 mismatches, and a matching incident JSON. It produced synthetic-control TP=2, FN=2, FP=1, TN=1; project and differently shaped mock export results were identical; partial-export final balance was undetermined. Complete native historical alert feeds were unavailable, so 369 assessment units per historical dataset were excluded from alert-quality scoring. These are separate from financial balance findings.

Full local regeneration of the dated bundle (PDF rendering requires optional `reportlab==4.4.5`):

```sh
python3 evaluations/provider_toolkit/generate_evidence.py docs/reliability/evidence/provider-evaluation-2026-12-15
```

The JSON report is deterministic from the traces. The renderer uses ReportLab invariant PDF mode and was byte-identical on two local runs with 4.4.5. The overnight PDF has three US Letter pages; pages 1–3 were rendered and visually checked, with 36 paired IDs in the appendix and working source annotations. The general project and partial-export PDFs each have two US Letter pages and were rendered and checked for clipping. A different ReportLab version may change PDF bytes without changing findings.

Local tests: 17 toolkit tests, 10 overnight tests, 9 portable profile tests and 4 S02 comparison tests passed. Sixty-one relevant Java reconciliation unit tests and 24 reconciliation integration tests passed. The initial `harness/smoke_profile.py --all` run returned BLOCKED for S01/S02/S06/S16 with `execution_or_observation_unavailable`, but the old report did not retain its exception or child readiness; its exact cause is unavailable. A later run and 12 consecutive repeats passed all four cases against the supported Python reference target. Sanitized readiness and transport-control reports are in `diagnostics/`. No institution test, cross-channel authorization test, or native alert capture was performed.

The original before/after comparison remains 36/36 expected routing in both datasets, 30/36 original and 36/36 corrected terminal balance agreement. The six original mismatches were three capped and three uncapped lost-confirmation runs, each bridge minus core = +USD 300. Negative synthetic balances in the uncapped external-debit-hidden runs remain in the report. A final outcome must be visible in the core balance for the terminal comparison to be meaningful. Financial agreement after recovery does not establish spending authorization during the outage.
