# Cross-channel recovery exercise v4

This is a **synthetic, harness-only evaluation**. It does not drive the Java payment service, a provider core, FedNow, or production failover. It preserves the S02 single-rail experiment and historical v1.1.1 evidence. The two channel logs, bank register, attempt mapping, account ledger, clock and operator decisions are fixtures run by Python and SQLite.

The question comes from [Burak Oktenli's comment C44, pp. 2–3, on docket OP-1880](https://www.federalreserve.gov/apps/proposals/comments/FR-2026-0030-01-C44). The [proposed guide § IV.C.4](https://www.govinfo.gov/content/pkg/FR-2026-09-15/html/2026-18852.htm) is context. These are a hypothetical exercise and a proposal, respectively; they do not describe an actual incident, a binding rule, an endorsement, or provider validation.

## Reproduce

From a clean public checkout with Python 3.9+ and SQLite support:

```sh
python3 evaluations/cross_channel_recovery/run.py --output /tmp/openinstantbridge-cross-channel
```

The command creates 30 fresh synthetic executions, three per case, and writes raw JSON traces, expected-versus-observed JSON/CSV, a report, a paginated US Letter PDF and SHA-256 file hashes. It exits nonzero if any case is missing, duplicated, or differs from [the current predeclared expectations](expected-v4.json), including financial outcome, recovery policy, reservation integrity, evidence completeness and [scenario obligations](scenarios-v2.json). The PDF wraps all report text and never silently discards lines. It uses only the Python standard library. Run unit tests with `python3 -m unittest discover -s evaluations/cross_channel_recovery -p 'test_*.py'`.

Rescore saved traces without running the simulator:

```sh
python3 evaluations/cross_channel_recovery/run.py --traces /path/to/saved/traces --output /tmp/openinstantbridge-cross-channel-offline
```

The trace files, scenario register and expectations are versioned separately. The evaluator imports no simulator truth or expected labels. The runner consults expectations only after evaluation to decide whether the observed results match the predeclared matrix. `sha256sum -c SHA256SUMS` in the evidence directory validates all saved files. The JSON results include per-instruction correlation tables and ledger counts. The archived evidence manifest records source and evidence revisions.

## Decision and reconciliation contract

Each instruction has an immutable ID, synthetic beneficiary token, USD 100 amount, currency and tick-50 deadline. The bank persists an attempt-to-instruction map before sending on A or B. The channel logs are separate SQLite stores. A's response is withheld and its hidden settlement or rejection is unavailable to the decision component at tick 20. The identical observable snapshot always produces `hold`; an empty lookup, timeout or missing feed cannot establish rejection. A definitive bank-side rejection observation followed by a matching operator authorization before the deadline permits B retry. Dispatch and offline review share the same authority, instruction, channel, ordering and deadline rule. CC08 reopens the bank store before confirmation, then reopens bank and B stores after B dispatch but before its final response; replay produces one B acceptance. The offline runner verifies both restart stages against the saved bank and channel records. The intentionally unsafe B attempt occurs only in CC02/CC07 fault controls and is explicitly labeled.

Reconciliation starts with the instruction register, so zero-settlement instructions remain visible. Events are deduplicated by `(channel, event_id)`, while equal local IDs across channels remain distinct. Channel events join only through the bank's prior attempt map; amount, time and beneficiary cannot substitute for that map. The evaluator reports the attempt, distinct settlement, provider-posting, hold, debit and correction counts and amounts, account balance by currency, financial evidence completeness, reservation integrity, policy result and findings. Every financial amount must carry a valid matching currency. Settlement, debit, correction, hold and release totals are kept per currency; unlike currencies are never netted. A missing debit currency makes payment evidence incomplete and produces a ledger mismatch. A hold or release in another currency leaves reservation integrity invalid even if the numeric amounts cancel. A proven duplicate remains visible after a correction. Missing or ambiguous coverage remains unresolved or a linkage gap, with other proven findings retained. A `paid_once` financial outcome requires a mapped settlement for the authorized amount and currency, a matching debit and provider posting, final outcomes for all correlated attempts, and complete feeds. A payment can still have a separate policy or reservation violation. The runner independently checks the predeclared instruction count, both CC08 restart stages, and required escalation and notice decisions at their deadline.

The provider-local baseline compares each channel's accepted, settlement and posting event counts by its own attempt ID. It has no instruction register, cross-channel correlation or bank ledger. It therefore can report both channels clean when one instruction settles twice (CC02/CC07), or clean when an instruction remains unpaid (CC04). This is a deliberately narrow comparator, **not** a claim about any actual vendor's controls.

## Limits

The ledger and provider records are controlled fixtures. They do not prove that a real bank, vendor or rail offers the status, idempotency, mapping or account views assumed here. CC09/CC10 discrepancies and CC07 replay are offline mutations of otherwise live synthetic traces and are labeled as such. CC05 includes unavailable or incomplete channel observations, which prevent a final financial conclusion. Operator authorization and customer notice are logged fixture decisions; nothing is sent externally. No blocked external capability is scored as a successful run.
