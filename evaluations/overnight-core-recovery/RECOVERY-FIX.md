# Lost-confirmation recovery correction

## Root cause

The first automatic reconciliation read the synthetic core before the lost
confirmation's debit posted there. It treated that snapshot as final evidence
for an `OUTCOME_UNKNOWN` payment, corrected the bridge balance upward, and
marked the debit `core_confirmed`. When the late posting arrived, the capped
path only swept its aggregate window; it did not reread the core balance.
The uncapped path had already cleared its pending marker, so it ran no second
cycle. Both paths ended with the bridge USD 300 above the synthetic core.

## Correction

Reconciliation now defers an account while it has an unconfirmed debit whose
saga is not terminal, including `SUBMITTING` and `OUTCOME_UNKNOWN`. It captures
the exact eligible ledger IDs before reading the core, checks again for newly
unresolved debits after the read, and confirms only those captured IDs. It
leaves an unresolved debit unconfirmed and the recovery marker pending. The
aggregate window also stays in force when enabled. After the saga resolves,
the next automatic cycle rereads the core and confirms the debit only after
that read and any required bridge correction. A failed core read leaves the
account for a later cycle.

The integration regression simulates a USD 400 send with a lost rail response:
the first core read is USD 10,000, and a later resolution changes it to
USD 9,600. It checks that the first pass keeps the debit and marker pending,
then that the second pass confirms the debit, clears the cap, and leaves the
bridge at USD 9,600. Two additional container-backed regressions cover a
`SUBMITTING` debit already in the ledger and a new unresolved debit arriving
during the core read. Both remain unconfirmed with recovery pending, then
reconcile on a later cycle after final outcome and an available core balance.
The 36-scenario observer exercises the lost-confirmation path for both capped
and uncapped policies with a USD 300 send.

## Evidence and limits

The [per-scenario comparison](evidence/BEFORE-AFTER.md) reports router verdicts,
bridge and synthetic-core final balances, signed differences, and evidence
completeness independently. Original raw traces remain in `evidence/raw/`;
the corrected raw traces are in `evidence/after/raw/`. The original fixture
expects the six observed USD +300 differences; `after-fixture.json` expects
zero final difference in the corrected run. The verifier fails if any expected
scenario is missing, duplicated, incomplete, or different. A missing terminal
core observation yields an **undetermined** final-balance verdict.

This is a synthetic core and rail evaluation, not a live FedNow or vendor-core
validation. It assumes a saga becomes terminal only after the core posting is
durably observable; a provider that reports terminal status before its balance
read reflects the posting needs a separate consistency contract. The change
does not automatically reopen debits already marked `core_confirmed` by the
old code before deployment. Those in-flight cases require an authoritative
core balance check or operator reconciliation. Cross-channel debit feeds and
institution-level integration remain untested.
