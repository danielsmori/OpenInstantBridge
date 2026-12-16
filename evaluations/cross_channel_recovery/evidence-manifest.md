# Cross-channel recovery evidence manifest

- Current dataset: `evidence/v4`, generated 2026-12-16
- Tested source revision: `26cfb675182f8ad886d85a61a6012911cfc3cb8` (PR #172)
- Saved v4 evidence data revision: `de7c4ce1553aa5753727328a160315ebdbfef127` (PR #173 ancestor)
- Final PR head: subsequent documentation and CI revision; inspect `git rev-parse HEAD` after checkout
- Preserved v1–v3 archives: byte-for-byte identical to reviewed PR #173 head `d3ceb0a1df1c05ac0c19a3ae714b71b9b8fa93ce`
- Seed: `cross-channel-v1-2026-12-16`; three fresh SQLite executions per case
- Dependencies: Python 3.9+ standard library including SQLite; no external services or packages

From a clean checkout of PR #173:

```sh
python3 evaluations/cross_channel_recovery/run.py --output /tmp/openinstantbridge-cross-channel-v4
python3 evaluations/cross_channel_recovery/run.py --traces evaluations/cross_channel_recovery/evidence/v4/traces --output /tmp/openinstantbridge-cross-channel-v4-offline
cd evaluations/cross_channel_recovery/evidence/v4 && sha256sum -c SHA256SUMS
```

On macOS use `shasum -a 256 -c SHA256SUMS`. The v4 sample contains `CC02-r1.json` and `CC04-r1.json`. `results.json` includes per-instruction balances, settlements, debits, corrections and outstanding holds **by currency**, as well as policy and scenario assertions. CI compares offline JSON and PDF byte for byte and checks all four archive hashes. The generated PDF was rendered and visually inspected; its six verdict names and counts, including unpaid and unresolved, are legible. A regression generates more than one page and verifies that long and late text is retained.

**Currency review:** On the prior combined head, three separate changes to a copy of CC03-r1—deleting the debit currency, changing a hold to EUR, or changing a release to EUR—each still passed the 30-trace evaluation. On the tested source above, each mutated dataset scores 29/30 and exits nonzero. The debit without currency is a ledger mismatch with incomplete financial evidence; an EUR hold or release leaves reservation integrity invalid while the observed payment outcome remains `paid_once`. The evaluator never nets amounts across currencies. A separate correction test confirms that an EUR correction does not offset a USD debit.

The unchanged v4 execution remains 30/30 expected outcomes: 12 paid once, 6 duplicate settlements, 3 unpaid, 3 unresolved, 3 linkage gaps and 3 ledger mismatches. Six unsafe B dispatches are labeled isolated fault controls; 24 are policy compliant. Three unresolved traces retain a pending USD 100 hold; the other 27 have zero outstanding hold. Twelve clean controls produce zero financial false positives. Zero external/provider runs were attempted. Mutation tests are excluded from the 30 execution count.

Historical S02 and provider-toolkit evidence remain untouched. This evaluation uses a synthetic bank and two local channel logs. It cannot validate production middleware, a Fiserv core, FedNow, or an actual provider workflow. Currency codes are checked for three uppercase letters and equality with the registered instruction; no FX conversion or external currency registry is modeled.
