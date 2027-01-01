# Synthetic asynchronous statement reconciliation v2 — 2027-01-01

Tested source `3636099c50ee8039b1a27df6ee4d87e760f3c7f3`, based on `main` after #185. The additive [criteria](../../CRITERIA-v2.md) were committed at `4f68860` before correction. [manifest.json](manifest.json) records source hashes, environment, commands and source-to-test links. The v1 archive remains unchanged.

## Reproduce

From a clean checkout of this revision:

```sh
python3 evaluations/async_statement/verify.py
```

The command checks the pinned source and both archive hashes, runs 14 test methods including all 12 isolated review probes, regenerates the 10 raw traces and 15 as-of snapshots, rescoring archived traces offline, and compares JSON, CSV, Markdown and PDF byte for byte. Offline-only scoring is:

```sh
python3 evaluations/async_statement/run.py --traces evaluations/async_statement/evidence/v2/traces --output target/async-statement-v2-offline
```

## Results and change from v1

| Measure | Reviewed v1 | Corrected v2 |
| --- | ---: | ---: |
| Unchanged snapshots matched | 15/15 | 15/15 |
| Isolated review probes with nonzero offline CLI | 3/12 | 12/12 |
| Independently observed false passes | 9/12 | 0/12 |
| Verdicts | 5 reconciled, 2 timing, 2 blocked, 3 unavailable, 3 discrepancy | unchanged |

The v2 evaluator requires observed original failure, authorization and ordered replacement effects; queue retry inside its interval with linked request, block and completion; per-instruction account, currency, amount and event identity; and period-final closing evidence. The incomplete statement/closing contradiction is unavailable pending feed coverage, while R09's fully observed closing mismatch remains a discrepancy. R08's double settlement remains a discrepancy despite its separate offsetting credit. R02's holiday posting and R03's delayed close retain their legitimate timing behavior. The [case JSON](results.json), [CSV](results.csv), [raw traces](traces), [normalized snapshots](normalized), [printable report](report.pdf) and `SHA256SUMS` retain the result and provenance. The outside review record is blank.

## Limits

All records and policy windows are synthetic. The data is local to one account per case and has no provider, bank, statement-feed or live rail validation. The author performed this reproduction; no outside engineer has yet reviewed it.
