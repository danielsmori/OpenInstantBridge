# Synthetic queued cancellation and authorized replacement

This offline exercise tests a provider **queue** cancellation before settlement. It is separate from a rail recall/return after settlement and from loss of a payment-send confirmation. The [frozen protocol](PROTOCOL.md) explains the public incident context and claim limits. All subsequent cases are project-created hypotheses.

From a clean checkout with Python 3.9+:

```sh
python3 -m unittest discover -s evaluations/queued_cancel -p 'test_*.py'
python3 evaluations/queued_cancel/run.py --output /tmp/queued-cancel-reproduced
python3 evaluations/queued_cancel/run.py --traces evaluations/queued_cancel/evidence/v3/traces --output /tmp/queued-cancel-offline
cmp evaluations/queued_cancel/evidence/v3/results.json /tmp/queued-cancel-offline/results.json
(cd evaluations/queued_cancel/evidence/v3 && shasum -a 256 -c SHA256SUMS)
```

The runner generates nine raw traces and checks them against the [v3 amended criteria](AMENDED-CRITERIA-v3.md) and [expected outcomes](expected-v3.json), frozen before the v3 correction. It exits nonzero on a missing or different result, required scenario observation, or undetected unsafe control. The second run re-scores saved traces without the simulator. The [v3 evidence manifest](evidence/v3/manifest.md) records tested source, commands, results and checksums. The [v1](evidence/v1/manifest.md) and [v2](evidence/v2/manifest.md) evidence remains intact as prior records.

Each trace separates bank decisions, provider submissions/queue/cancellation/settlement/posting, and account ledger holds/releases/debits. The evaluator deduplicates exact repeated events and checks durable instruction and attempt identity after a simulated restart. Explicit event order resolves legitimate same-tick dispatch and submission. It requires a prior cancel request, uncontradicted final cancellation, a later complete nonsettlement inquiry **before dispatch**, and a matching destination approval before replacement submission. A final rejection must follow its provider submission; contradictory final outcomes and missing per-attempt terminal releases leave evidence incomplete. Per-attempt holds, releases, debits and financial effects must link causally. The offline runner independently checks the scenario-defining fields and ordering, including the restart and repeated/reordered event fixture. A missing or contradictory observation cannot establish a safe replacement. No route, provider call, rail call or customer notification is implemented here.
