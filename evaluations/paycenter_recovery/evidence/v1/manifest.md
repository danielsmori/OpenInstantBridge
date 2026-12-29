# Synthetic payment recovery audit — 2026-12-29

Source commit: 823d169ef2771cab3e6d6db95050aff682431f33
Frozen protocol commit: b13117f
Author environment: Python 3.15, macOS, local loopback SQLite simulator and
reference target. No provider or bank connection was used. The exact Python
version and source file hashes are in manifest.json.

## Reproduce

From a clean checkout of this PR at or after the evidence commit:

    python3 evaluations/paycenter_recovery/verify.py

This command checks source hashes and archived SHA-256 values, runs 10 audit
regression tests, regenerates all traces with the local services, rescoring the
archive offline, and compares raw trace bytes, JSON, CSV, Markdown and PDF.
The runner itself is:

    python3 evaluations/paycenter_recovery/run.py --output target/paycenter-audit

## Results

Fourteen scenarios produced 24 traces: 24/24 matched written expectations.
The verdict counts are clean 8, altered 2, inconclusive 12, blocked 2.
Both altered traces are the double-settlement control with a misleading
single-debit balance and replayed response. Inconclusive results include
missing/conflicting/unrelated original references and each unavailable feed.
The blocked results retain an unresolved hold after failed or unrelated
original-request inquiry. A later linked inquiry settled the original
without an additional rail submission or debit.

Raw synthetic observations are in traces/. results.json and results.csv give
expected and observed verdicts plus separate financial, linkage, evidence and
policy findings. report.md and report.pdf are concise printable summaries.
SHA256SUMS covers the generated traces and reports; manifest.json records
source file hashes. The blank outside-review.md is for a later reviewer and
contains no fabricated external finding.

## Limits and corrections

The response examples use public field names with inert placeholder values;
none are provider responses. The 504 is a local post-effect fault. The local
target has no customer-notice workflow; the escalation trace records an
evaluation policy decision. This does not establish PayCenter compatibility,
bank validation, FedNow settlement, production safety or independent
reproduction. No correction to a prior evidence archive was needed.
