# Additive synthetic reconciliation criteria v2

Frozen before v2 scorer corrections. The v1 protocol, fixtures and evidence remain historical. Twelve isolated review probes cover the following obligations.

1. Replacement: observed final failure of the linked original must precede approval. Approval must precede linked replacement submission, settlement and final completion. Missing or late authority/effects cannot yield reconciled, even when the runner detects a broken scenario contract.
2. Queue retry: queued, request and temporary block must refer to one instruction. Retry must occur within the declared queue interval; a final successful outcome requires linked retry and completion. Evaluate only events visible by the snapshot time.
3. Financial identity: every visible hold, release, debit, posting and settlement must have a unique event identity, matching account, currency, instruction and amount. A distinct offsetting credit is permitted but never masks a duplicate settlement.
4. Closing: a closing observation must be final for its reporting period before reconciliation. A partial statement feed cannot alone prove a closing mismatch. Independently proved duplicate or identity discrepancies stay visible. Legitimate holiday posting and late closing remain timing differences until their windows end.

Each altered probe must produce a specific non-clean evaluator result and nonzero offline CLI match. The frozen unmodified case matrix retains its existing outcomes. No live provider or bank claims follow.
