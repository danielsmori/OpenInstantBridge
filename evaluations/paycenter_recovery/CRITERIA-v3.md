# Additive local recovery consistency criteria v3

Frozen before the v3 scorer and evidence run. The v1/v2 protocols, matrices and archives remain historical. The 24 expected verdicts and reason codes remain those in expected-v2.json; v3 adds consistency requirements for the local C/D observations.

1. The independent rail read and remote-effect event must agree on the outcome. A settlement feed record requires a settled remote effect. Contradictory statuses are incomplete evidence, not a clean recovery.
2. Instruction account and operation IDs must agree with the account, operation, observation and financial records. A mutation to one copy must fail linkage.
3. An HTTP 409 changed-destination response and its `replacement_blocked` decision must agree. The replacement must be blocked for these recovery cases.
4. Before the first original-request inquiry, the initial submit and same-request replay must remain outcome-unknown. A later linked resolution cannot rewrite the earlier failed inquiry.
5. The local scenario obligations distinguish C's final first inquiry, D's first unknown/investigation inquiry, and D's later final inquiry. These obligations are independent of the scorer's generic cross-record checks.

Each of the six single-field review mutations must fail with a specific finding, non-clean conclusion and nonzero offline runner exit. Analogous contradictions in related C/D cases must fail. v3 remains an offline, synthetic evaluation; local posting and debit share one POST source.
