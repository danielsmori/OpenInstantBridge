# Synthetic queued cancellation and authorized replacement

This offline exercise tests a provider **queue** cancellation before settlement. It is separate from a rail recall/return after settlement and from loss of a payment-send confirmation. The [frozen protocol](PROTOCOL.md) explains the public incident context and claim limits. All subsequent cases are project-created hypotheses.

From a clean checkout with Python 3.9+:

```sh
python3 -m unittest discover -s evaluations/queued_cancel -p 'test_*.py'
python3 evaluations/queued_cancel/run.py --output /tmp/queued-cancel-reproduced
python3 evaluations/queued_cancel/run.py --traces evaluations/queued_cancel/evidence/v2/traces --output /tmp/queued-cancel-offline
cmp evaluations/queued_cancel/evidence/v2/results.json /tmp/queued-cancel-offline/results.json
(cd evaluations/queued_cancel/evidence/v2 && shasum -a 256 -c SHA256SUMS)
```

The runner generates nine raw traces and checks them against the [v2 amended criteria](AMENDED-CRITERIA-v2.md) and [expected outcomes](expected-v2.json), frozen before this correction. It exits nonzero on a missing or different result, required scenario observation, or undetected unsafe control. The second run re-scores saved traces without the simulator. The [v2 evidence manifest](evidence/v2/manifest.md) records tested source, commands, results and checksums. The [original v1 evidence](evidence/v1/manifest.md) remains intact as the pre-correction record.

Each trace separates bank decisions, provider submissions/queue/cancellation/settlement/posting, and account ledger holds/releases/debits. The evaluator deduplicates exact repeated events and checks durable instruction and attempt identity after a simulated restart. Explicit event order resolves legitimate same-tick dispatch and submission. It requires a prior cancel request, uncontradicted final cancellation, a later complete nonsettlement inquiry, and a matching destination approval before replacement submission. Per-attempt holds, releases, debits and financial effects must link causally. The offline runner independently checks the scenario-defining observations, including the restart and repeated/reordered event fixture. A missing or contradictory observation cannot establish a safe replacement. No route, provider call, rail call or customer notification is implemented here.
