# Corrected synthetic payment recovery audit — 2026-12-29

Tested source: 129cca22ba787a38e738261da1d838157cded0e6
Original protocol: b13117f; additive v2 criteria: 3aef0d1.
Author run: Python 3.15 and disposable SQLite loopback services. The source
hashes and environment record are in manifest.json. This is a synthetic local
evaluation, not an outside or provider run.

## One-command clean reproduction

    python3 evaluations/paycenter_recovery/verify.py

The command runs 14 regression tests, compares source hashes, checks the
original v1 and corrected v2 archives, generates fresh traces against running
services, rescores saved v2 traces offline, and compares raw traces,
normalized observations, JSON, CSV, Markdown and PDF byte for byte. The
direct generation command is:

    python3 evaluations/paycenter_recovery/run.py --output target/paycenter-audit

## Change from v1

| Check | Original v1 | Corrected v2 |
| --- | ---: | ---: |
| Predeclared traces matched | 24/24 | 24/24 |
| Seven independently mutated traces incorrectly accepted | 7/7 | 0/7 |
| Seven mutations rejected for their specified reason | 0/7 | 7/7 |
| Verdicts | 8 clean, 2 altered, 12 inconclusive, 2 blocked | unchanged |

The rejected changes were conflicting replay tracking ID, absent mapped
identity, remaining final hold, missing unresolved hold, unlinked later
inquiry, wrong rail HTTP event, and different operation on repeat. Extra
regressions cover null, inaccessible and malformed ledger feeds; a proved
duplicate despite missing ledger evidence; wrong observed amounts; and
broken account, operation and event-order links.

results.json and results.csv carry each expected and observed verdict,
reason code and finding category. normalized/ preserves the mapped responses
and financial observations beside raw traces/. report.md and report.pdf are
printable summaries. SHA256SUMS covers generated outputs. The source-to-test
map is in manifest.json. The outside-review.md record is blank.

## Limits

The response mappings use public field names with invented values. The
reference target's POST effect supplies both the local posting and ledger
debit; these are one source, not independent bank-statement proof. The
escalation row is an evaluation policy decision, not application notice.
The test establishes no PayCenter, bank, rail or production compatibility.
