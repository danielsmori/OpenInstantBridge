# Synthetic asynchronous statement reconciliation v3 — 2027-01-01

The tested source is `e359cb89ffa05351ba70bdc43723eca27e157efe`, based on `main` after #185. Additive [v3 criteria](../../CRITERIA-v3.md) were frozen at `2849db2` before correction. [manifest.json](manifest.json) contains source hashes, environment, commands and source-to-test links. The v1 and v2 archives are retained unchanged.

## Reproduce

From a clean checkout of this revision:

```sh
python3 evaluations/async_statement/verify.py
```

This checks pinned source and all three archive hashes, runs 18 test methods including 12 previous review probes, five new false-pass probes, 35 required-ID variants and policy controls, regenerates 10 raw cases and 15 as-of snapshots, rescores the saved traces offline, and compares JSON, CSV, Markdown, PDF, raw and normalized observations byte for byte. Direct offline scoring is:

```sh
python3 evaluations/async_statement/run.py --traces evaluations/async_statement/evidence/v3/traces --output target/async-statement-v3-offline
```

## Results and change from v2

| Measure | Reviewed v2 | Corrected v3 |
| --- | ---: | ---: |
| Unchanged snapshots matched | 15/15 | 15/15 |
| Five isolated false passes with nonzero offline CLI | 0/5 | 5/5 |
| Prior review probes with specific expected failures | 12/12 | 12/12 |
| Verdicts | 5 reconciled, 2 timing, 2 blocked, 3 unavailable, 3 discrepancy | unchanged |

The two invalid R05 settlement times now report `retry_settlement_completion_order_invalid`. The missing debit ID, blank settlement ID and null posting ID now report `ledger_event_id_missing`, `settlement_id_missing` and `statement_posting_id_missing`, respectively, when the affected record is visible. Absent, null, empty, whitespace-only and wrong-type IDs are also tested across settlement, statement, closing, ledger and queue records. The [JSON results](results.json), [CSV](results.csv), [raw traces](traces), [normalized snapshots](normalized), [printable report](report.pdf) and `SHA256SUMS` contain the preserved financial outcomes and provenance.

Synthetic policy controls: an approval decision after observed original failure and before submission remains valid when its downstream export arrives after submission; a release after replacement reservation is a discrepancy; a hold after debit is a discrepancy. Event-time equality at retry/settlement, release/reservation and hold/debit is allowed. Delayed observation cannot change an earlier as-of snapshot. The positive control still rejects approval before observed original failure. R03 is unavailable before the closing balance arrives and reconciled in its later snapshot.

## Limits

All records, windows and ordering rules are synthetic. This is author-run local validation without provider, bank, statement-feed, network, production or independent outside validation. The outside-review record remains blank.
