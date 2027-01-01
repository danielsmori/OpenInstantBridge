# Synthetic payment recovery audit protocol v1

Frozen before implementation measurement. All amounts, identifiers, observations and
responses are invented local fixtures. This is an offline audit of recovery decisions,
not a PayCenter, FedNow, bank, or jXchange integration test.

## Boundaries

An instruction owns one or more attempts. Each attempt has a distinct client request
ID; provider tracking IDs and original provider references are separate typed fields.
Only an exact original provider reference linked to that instruction can connect a
duplicate response to a prior attempt. Amount, currency and a newly returned provider
ID are never substitutes for that link. A 202 or duplicate error is not settlement
evidence. Missing or conflicting references remain unresolved.

The common financial scorer reads independent submission, settlement, posting and
ledger-effect records. A clean paid result requires one submission, one settlement,
one posting and one debit for the instruction, a matching currency/amount, no
unreleased hold, and complete accessible feeds. Duplicate settlement fails even
when a final balance happens to match. An unavailable feed yields inconclusive,
not an empty successful feed. A blocked result requires an observed unresolved
payment, retained hold, no replacement submission, and an explicit escalation
decision. A later linked inquiry may resolve the original without a second debit.

## Case matrix

The exact case IDs and expected verdicts are in fixtures/v1/cases.json.
Paired legacy and pipa responses must produce equal normalized findings under
the same financial scorer. The two equal-amount instructions in E must retain
distinct identities. F is deliberately unsafe; G deliberately lacks evidence.
The local service cases C and D must record observed HTTP response, operation
state, hold, effects, rail submissions, inquiry, rejected changed-payload retry
and eventual linked resolution. The local simulator's 504 is emitted after its
durable synthetic effect. The pre-existing socket-loss and 503 modes remain covered
by their existing tests.

## Pass criteria

Every case must equal its predeclared verdict; paired mappings must agree; no
inconclusive or blocked case may be reported clean. The one-command runner exits
nonzero on mismatch, writes raw and normalized evidence, and supports offline
rescoring of saved traces. Financial, identity-linkage and evidence-availability
findings are separate fields. A saved trace may be altered and still count as
an expected experimental result.
