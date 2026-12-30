# Synthetic asynchronous statement reconciliation — 2026-12-29

Tested source: 54a2304cdeebccd2504ffb454337b3f1096a4647.
Base: 552b40603d0908605ad7ad0f15ff3898dcf37c3a.
Protocol was frozen in afbb060, e3978bc and 015e3db before measurement.
The environment, source hashes and source-to-test mapping are in manifest.json.
This author run used only deterministic local fixtures and Python stdlib.

## One-command clean reproduction

    python3 evaluations/async_statement/verify.py

The verifier runs 13 regression tests, checks the source hashes, generates all
raw and as-of normalized observations, rescores saved traces offline, compares
the JSON, CSV, Markdown and PDF byte for byte, and checks SHA256SUMS. To
generate into a separate directory:

    python3 evaluations/async_statement/run.py --output target/async-statement

## Results

Ten synthetic cases produced 15 as-of snapshots. All 15 matched the frozen
verdict and exact reason: 5 reconciled, 2 legitimate timing differences,
2 blocked queued replacement decisions, 3 unavailable conclusions and
3 confirmed discrepancies. R08 reports two independently recorded
settlements even though an offsetting statement credit leaves the observed
closing difference at zero. R09 reports a signed -300 minor-unit closing
difference. R04 treats the header-only but complete statement feed as proof
that the expected posting is missing after the configured window. R07 keeps
the same absence inconclusive because the feed does not cover that window.

The raw traces are in traces/. normalized/ contains the records actually
visible at each as-of instant, with source availability and reporting
coverage. results.json and results.csv show each expected and observed
verdict, reason, source counts, closing difference and contract failure.
report.md and report.pdf are concise printable summaries. SHA256SUMS covers
the generated files. outside-review.md is deliberately blank.

## Limits

Statement rows are independently authored synthetic fixtures; no bank
statement was obtained. Settlement, statement, closing, ledger and queue
records are separate modeled sources. The New York cutoff, holiday and
business-day windows are test policy assumptions. Queue replacement approval
is synthetic and never switches rails automatically. The specific BVNK
incident page referenced for context was inaccessible during design, and no
details from it were used. This work does not validate Newline, BVNK, an
institution, any network or a production reconciliation workflow.
