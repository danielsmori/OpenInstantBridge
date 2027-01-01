# Local synthetic asynchronous statement reconciliation

Run from a clean checkout with Python 3:

    python3 evaluations/async_statement/verify.py

This checks pinned source hashes and the [v2 evidence](evidence/v2), while
[v1](evidence/v1) remains historical. It
runs regression tests, regenerates all 10 case traces and 15 as-of snapshots,
rescores saved traces offline, and compares JSON, CSV, PDF, raw and normalized
observations byte for byte. Direct generation and offline rescoring:

    python3 evaluations/async_statement/run.py --output target/async-statement
    python3 evaluations/async_statement/run.py --traces evaluations/async_statement/evidence/v2/traces --output target/async-statement-offline

The [frozen protocol](PROTOCOL.md), [v2 criteria](CRITERIA-v2.md) and
[matrix/config](protocol-v1.json) set
the New York reporting cutoff, calendar holiday, posting and closing windows,
as-of dates, expected verdicts and exact reasons. The runner accepts a
different config with --config; a changed policy is evaluated against the
frozen expectations and can fail. The deterministic clock filters every
record and source-availability observation at each as-of time.

Invented settlement records, bank-style statement posting rows, account-level
closing records, local ledger effects and RTP queue events are distinct
inputs. The statement rows are authored separately and never generated from
ledger debits. The test catches missing posting after a complete header-only
feed, incomplete feeds, double settlement concealed by an offsetting credit,
a signed closing-balance mismatch, and premature or unauthorized replacement
while a queued RTP retry is still possible. It also preserves legitimate
settlement-to-posting and closing-balance delays.

The public [Newline transaction reconciliation guide](https://developers.newline53.com/docs/transaction-reconciliation)
distinguishes settlement, statement posting and closing balance; the
[queueing guide](https://developers.newline53.com/docs/instant-payments-queueing)
describes RTP-only retry during a configured queue interval and possible
failure. This evaluation's dates, windows, approval rules and fixture data
are our synthetic policy assumptions. The cited BVNK incident page was
inaccessible during design and supplies no fixture or validation claim.
No provider, bank, statement feed or live rail was contacted.
