# Synthetic queued cancellation and authorized replacement

This offline exercise tests a provider **queue** cancellation before settlement. It is separate from a rail recall/return after settlement and from loss of a payment-send confirmation. The [frozen protocol](PROTOCOL.md) explains the public incident context and claim limits. All subsequent cases are project-created hypotheses.

From a clean checkout with Python 3.9+:

```sh
python3 -m unittest discover -s evaluations/queued_cancel -p 'test_*.py'
python3 evaluations/queued_cancel/run.py --output /tmp/queued-cancel-reproduced
python3 evaluations/queued_cancel/run.py --traces evaluations/queued_cancel/evidence/v1/traces --output /tmp/queued-cancel-offline
```

The runner generates nine raw traces and checks them against [predeclared results](expected-v1.json). It exits nonzero on a missing or different result, or if the unsafe cross-channel control is not detected. The second run re-scores saved traces without the simulator. The [evidence manifest](evidence/v1/manifest.md) records tested source, commands, results and checksums.

Each trace separates bank decisions, provider submissions/queue/cancellation/settlement/posting, and account ledger holds/releases/debits. The evaluator deduplicates exact repeated events and checks durable instruction and attempt identity after a simulated restart. It requires explicit final cancellation, a complete nonsettlement inquiry, and a matching destination approval before replacement. A missing or contradictory observation leaves replacement blocked. No route, provider call, rail call or customer notification is implemented here.
