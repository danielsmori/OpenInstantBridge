# Additive synthetic reconciliation criteria v3

Frozen before v3 scorer corrections. The v1 and v2 protocols, fixtures and evidence remain historical.

1. A successful queued original requires a same-instruction retry, settlement and final completion in event-time order: retry <= settlement <= completion. Equal instants are permitted. Observation may arrive later, but cannot make an unseen event available to an earlier as-of snapshot.
2. Every visible settlement, statement posting, closing balance, ledger event and queue event requires a nonblank string identity in its corresponding `settlement_id`, `posting_id`, `closing_id` or `event_id` field. Missing, null, whitespace-only and other types are incomplete evidence. Check identity presence before uniqueness.
3. Replacement approval is an authorization event whose `at` time records the authority decision. Its `observed_at` is a downstream export time. An approval that occurred after observed original failure and before submission is valid even if exported after submission; the record must still be visible by the assessed snapshot. Approval before observed failure remains unauthorized.
4. A failed original's hold must be released before the replacement is reserved or submitted. Delaying the release until after replacement settlement is a lifecycle discrepancy. For each paid instruction, its hold must occur no later than its debit. Equal timestamps are accepted; observation may be delayed.

The five reviewed false passes and adjacent controls must be tested in the scorer and offline runner. Unchanged case expectations and synthetic-only claim limits remain as published.
