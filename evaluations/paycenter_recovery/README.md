# Local synthetic payment recovery audit

Run from a clean checkout with Python 3 and no provider credentials:

    python3 evaluations/paycenter_recovery/verify.py

The command checks pinned source hashes, runs the regression tests, starts the
existing local reference target and separate SQLite rail simulator, regenerates
all 24 traces, rescores the archived traces offline, compares the reports and
checks SHA-256 hashes. The output is
[consistency evidence/v3](evidence/v3); [v1](evidence/v1) and
[v2](evidence/v2) remain historical. A direct run can write to a chosen directory:

    python3 evaluations/paycenter_recovery/run.py --output target/paycenter-audit

An offline-only rescore does not start services:

    python3 evaluations/paycenter_recovery/run.py --traces evaluations/paycenter_recovery/evidence/v3/traces --output target/paycenter-audit-offline

The [original frozen protocol](PROTOCOL.md), [case matrix](fixtures/v1/cases.json)
and [additive v2 criteria](CRITERIA-v2.md) plus
[v3 consistency criteria](CRITERIA-v3.md) define the expected outcomes. The results distinguish clean, altered,
inconclusive and blocked conclusions. A correctly detected altered or blocked
case matches its expectation; it is not a safe payment. The PDF and Markdown
report show every case and mapping, and results.json contains separate financial,
linkage, evidence and policy findings.

The two mapping profiles are read-only examples of the public field-name
migration: nested CreditTransfer.Id/Status and
CreditTransfer.OriginalTransactionDetails.Id versus PmtHubTrakId/Status and
OriginalTransactionDetails.PmtHubTrakId. Client X-Request-ID, attempt and provider
tracking IDs remain distinct. Error values such as example-code-1 are inert
fixture placeholders, not Jack Henry response codes. The profile shapes follow
the [Payment API overview](https://api.payments.jackhenry.com/docs/pay-center-ipa/PaymentAPI/overview/),
[Testing Guide](https://api.payments.jackhenry.com/docs/pay-center-ipa/DeveloperTools/testing/)
and [migration guide](https://api.payments.jackhenry.com/docs/pay-center-ipa/Migration/FedNowIPAMigration/Payment/fed-to-ipa-ct/).
The earlier jXchange adapter is a separate SOAP integration.

The local simulator's gateway_timeout fault persists an invented payment
effect, then returns a literal HTTP 504. The reference target holds funds,
looks up the original request, blocks a changed-destination retry, and either
resolves the original or retains an unknown/investigation state. The escalation
decision in the trace is an evaluation policy observation; the reference
target itself has no customer-notice workflow. Local posting and debit are two
views of one reference-target POST effect; no independent bank statement
posting is observed in this audit. This audit makes no PayCenter
compatibility, provider validation, bank validation or production safety claim.
