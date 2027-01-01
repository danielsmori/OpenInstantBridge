# Synthetic queued cancellation and authorized replacement

This offline exercise tests a provider **queue** cancellation before settlement. It is separate from a rail recall/return after settlement and from loss of a payment-send confirmation. The [frozen protocol](PROTOCOL.md) explains the public incident context and claim limits. All subsequent cases are project-created hypotheses.

From a clean checkout with Python 3.9+:

```sh
python3 -m unittest discover -s evaluations/queued_cancel -p 'test_*.py'
python3 evaluations/queued_cancel/run.py --output /tmp/queued-cancel-reproduced
python3 evaluations/queued_cancel/run.py --traces evaluations/queued_cancel/evidence/v4/traces --output /tmp/queued-cancel-offline
cmp evaluations/queued_cancel/evidence/v4/results.json /tmp/queued-cancel-offline/results.json
(cd evaluations/queued_cancel/evidence/v4 && shasum -a 256 -c SHA256SUMS)
```

The runner generates nine raw traces and checks them against the [v4 criteria](AMENDED-CRITERIA-v4.md) and [expected outcomes](expected-v4.json), frozen before the v4 correction. It exits nonzero on a missing or different result, required or forbidden scenario observation, malformed ordering, or undetected unsafe control. The second run re-scores saved traces without the simulator. The [v4 evidence manifest](evidence/v4/manifest.md) records tested source, commands, results and checksums. The [v1](evidence/v1/manifest.md), [v2](evidence/v2/manifest.md) and [v3](evidence/v3/manifest.md) evidence remain intact as prior records.

Each trace separates bank decisions, provider submissions/queue/cancellation/settlement/posting, and account ledger holds/releases/debits. Shared validation rejects malformed tick or order values before scoring; identical event IDs are deduplicated only when all nested JSON values match with the same types. Explicit integer order resolves legitimate same-tick dispatch and submission. The generic evaluator checks causal authorization, per-attempt reservations, and complete inquiry claims against independent settlement, posting, debit, cancellation and queue records. The offline runner separately checks frozen required and forbidden events, exact typed fields and counts after deduplication, and scenario-specific causal windows, including restart and lost-reply controls. An observed financial effect remains visible even if the policy decision or supporting evidence is incomplete. No route, provider call, rail call or customer notification is implemented here.
