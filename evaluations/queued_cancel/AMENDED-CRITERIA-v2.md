# Frozen v2 review criteria

This amendment is frozen before evaluator or runner changes. Keep `expected-v1.json` and `evidence/v1/` unchanged. The v2 runner checks `expected-v2.json` and required scenario observations independently of the generic scorer. The generic scorer must never branch on case ID.

1. A durable dispatch precedes each same-attempt provider submit; submit precedes settlement, posting and debit. Same-tick events need an explicit order. The original v1 fixtures have none; corrected v2 fixtures add explicit order for same-tick hold, dispatch, submit, posting and release. Evaluate B authorization when the provider actually submits, not only when the bank dispatches.
2. A cancellation is final only with exactly one definitive, valid result after a bank cancel request. Conflicting final results or inquiries make cancellation evidence incomplete and keep a replacement unauthorized. Retain observed financial effects and mark the workflow unresolved where evidence conflicts.
3. Each submitted attempt requires exactly one USD 100 hold before submission, and exactly one matching release after a definitive terminal result. A debit follows a settlement and posting. Net zero alone cannot prove reservation integrity.
4. An unpaid B outcome requires a definitive final rejection and matching release. Nonfinal rejection leaves the instruction unresolved and the reservation pending.
5. Runner obligations are predeclared by scenario, independent of observed traces: queue pending, cancel request and lost reply, final result, independent inquiry, approval or block decision, receiver return, restart, repeated and reordered records, and unsafe control as applicable. Missing a defining observation fails the runner even if aggregate financial totals match.
6. A complete nonsettlement inquiry must follow confirmed cancellation and precede B dispatch/submit. Stale, incomplete, missing or contradictory inquiries cannot authorize replacement.
7. Every settlement, posting and debit must link to a prior same-attempt dispatch and submit. Orphan B financial effects remain visible in counts and balance but cannot be labeled safely authorized or evidentially complete.

The v2 matrix keeps the historical v1 payment results except Q08's `safe` verdict becomes false because contradictory cancellation and settlement evidence cannot establish a safe conclusion. Q08 remains financially observed and workflow-unresolved. The amended matrix explicitly tests evidence completeness and required observation coverage. The deliberately unsafe Q09 remains a detected failure control, not a successful payment.

Wording correction after the criteria freeze: item 1 originally said "these fixtures have none." That described the retained v1 traces but incorrectly described the planned corrected v2 traces. The causal rule and expected matrix did not change; the generated v2 traces now carry explicit same-tick order.
