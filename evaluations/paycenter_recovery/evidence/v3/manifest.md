# Local synthetic recovery audit v3 — 2026-12-31

Tested source: `b5468548228352812eec05b0e343f4c7c1a0fa55`. Original protocol and v1/v2 evidence are retained. Additive v3 criteria were frozen at `632c88b` before correction. Source hashes, historical archive hashes and environment are in [manifest.json](manifest.json).

## Reproduce from a clean checkout

```sh
python3 evaluations/paycenter_recovery/verify.py
```

The command checks pinned source and all three archive checksums, runs 17 regression tests, generates local-service traces, rescoring saved traces offline, and compares raw traces, normalized records, JSON/CSV, Markdown and PDF byte for byte. To inspect offline only:

```sh
python3 evaluations/paycenter_recovery/run.py --traces evaluations/paycenter_recovery/evidence/v3/traces --output target/paycenter-v3-offline
```

## Before and after

| Measure | Reviewed v2 | Corrected v3 |
| --- | ---: | ---: |
| Unchanged expected traces matched | 24/24 | 24/24 |
| Six single-field contradictions incorrectly matched | 6/6 | 0/6 |
| Six contradictions rejected for the expected reason | 0/6 | 6/6 |
| Additional related-case contradictions rejected | unavailable | 5/5 |
| Verdicts | 8 clean, 2 altered, 12 inconclusive, 2 blocked | unchanged |

The six corrected contradictions concern the remote effect status, independent rail status, HTTP 409 blocking decision, instruction/account link, pre-inquiry repeat state and first failed inquiry before later resolution. Each fails the evaluator with a specific non-clean finding and makes the offline CLI exit nonzero. The five related-case regressions cover the same rules in other C/D traces. The earlier seven review mutations and missing-ledger controls remain in the test suite. [Raw traces](traces), [normalized observations](normalized), [per-case JSON](results.json), [CSV](results.csv) and [printable report](report.pdf) are retained; `SHA256SUMS` covers generated artifacts. The outside-review record is blank.

## Limits

This is a local synthetic evaluation, not a PayCenter or bank test. The simulator's literal post-effect HTTP 504 is not a provider contract. Local posting and debit are two views of one POST effect, with no separate bank statement corroboration. The escalation row is an evaluation decision rather than an application customer notice. No live provider, core or rail access or outside reproduction is claimed.
