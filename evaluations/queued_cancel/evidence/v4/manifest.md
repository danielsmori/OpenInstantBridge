# Synthetic queued-cancellation evidence v4

Regenerated on 2026-12-28 UTC from tested source `6c3d38de41db8b6faef161a5183359197b15cb30`. The additive [v4 criteria](../../AMENDED-CRITERIA-v4.md) and [expected matrix](../../expected-v4.json) were frozen first in `b6297443a524d667c32a4318cf90d06eaa1f2a71`. The v1–v3 protocols, expected matrices and evidence remain unchanged. The regenerated v4 traces, JSON, CSV, report and checksum list are byte-identical to the prior v4 archive; the source and regression record in this manifest were updated.

From a clean public checkout of this PR, run from the repository root with Python 3.9+:

```sh
python3 -m unittest discover -s evaluations/queued_cancel -p 'test_*.py'
python3 evaluations/queued_cancel/run.py --output /tmp/queued-cancel-v4-fresh
python3 evaluations/queued_cancel/run.py --traces evaluations/queued_cancel/evidence/v4/traces --output /tmp/queued-cancel-v4-offline
cmp evaluations/queued_cancel/evidence/v4/results.json /tmp/queued-cancel-v4-fresh/results.json
cmp evaluations/queued_cancel/evidence/v4/results.json /tmp/queued-cancel-v4-offline/results.json
cmp evaluations/queued_cancel/evidence/v4/results.csv /tmp/queued-cancel-v4-fresh/results.csv
cmp evaluations/queued_cancel/evidence/v4/results.csv /tmp/queued-cancel-v4-offline/results.csv
cmp evaluations/queued_cancel/evidence/v4/report.md /tmp/queued-cancel-v4-fresh/report.md
cmp evaluations/queued_cancel/evidence/v4/report.md /tmp/queued-cancel-v4-offline/report.md
diff -r evaluations/queued_cancel/evidence/v4/traces /tmp/queued-cancel-v4-fresh/traces
(cd evaluations/queued_cancel/evidence/v4 && shasum -a 256 -c SHA256SUMS)
(cd evaluations/queued_cancel/evidence/v3 && shasum -a 256 -c SHA256SUMS)
(cd evaluations/queued_cancel/evidence/v2 && shasum -a 256 -c SHA256SUMS)
(cd evaluations/queued_cancel/evidence/v1 && shasum -a 256 -c SHA256SUMS)
```

Local source verification: 39 tests passed, including equivalent versions of all six prior review mutations, both orders of type-conflicting duplicate records, exact duplicates and nested type checks. The unchanged synthetic matrix matched 9/9 in fresh generation and offline rescoring, with one deliberately unsafe duplicate control detected. Fresh and offline JSON, CSV and report files were byte-identical to the saved outputs; fresh traces matched the archive, and all four checksum lists verified. The [raw traces](traces/) separate bank, provider and ledger records; the [CSV](results.csv) and [report](report.md) expose the financial outcome, final balance and hold, safety, evidence completeness and scenario match independently.

The new duplicate validation regression outcomes are:

| Duplicate pair and order | Reviewed behavior | Corrected scorer and offline runner |
| --- | --- | --- |
| Same ID, `final: 1` before `final: true` | 9/9, exit 0 | `conflicting duplicate event`, exit 1 |
| Same ID, `final: true` before `final: 1` | 8/9, exit 1 after last-write overwrite | `conflicting duplicate event`, exit 1 |
| Same ID, `false` versus `0`, both orders | type-coercive equality could accept | explicit conflict, exit 1 |
| Same ID, integer versus float, both orders | type-coercive equality could accept | explicit conflict, exit 1 |
| Same ID, nested boolean/integer/float differences, both orders | type-coercive equality could accept | explicit conflict, exit 1 |
| Identical duplicates with reversed JSON object-key order, both orders | accepted | accepted, 9/9, exit 0 |

Exact event-ID repeats still deduplicate to one observation. The shared recursive comparator distinguishes JSON value types and ignores object-key order. The malformed conflicting copies are rejected before financial scoring or scenario matching; they cannot change the chosen observation based on stream order.

Before the correction, all six supplied mutations returned 9/9 and exit 0 from the v3 runner. The v4 regressions reconstruct equivalent trace changes using the same `queued-cancel-trace-v1` schema; no external diagnostic file is needed to reproduce them. Expected versus observed results are:

| Review case | Expected failure | Observed scorer | Observed scenario or validation | Offline result |
| --- | --- | --- | --- | --- |
| 16: settled original, inquiry says cancelled | independent inquiry conflict | unresolved, unsafe, incomplete; USD 900 balance retained | inquiry typed fields mismatch | 8/9, exit 1 |
| 17: restart without cancel lifecycle | required request and final result absent | observed original paid; generic scorer has no scenario label | request/result count and required observation failures | 8/9, exit 1 |
| 18: blocked no-approval case gains approval | forbidden approval | observed unpaid; generic scorer has no scenario label | B approval forbidden observation | 8/9, exit 1 |
| 19: string-valued same-tick ordering | malformed event order | rejected before scoring | `invalid event tick or order` | exit 1 |
| 20: original paid, cancel rejection nonfinal | definitive rejection required for this scenario | observed original paid; generic scorer has no scenario label | cancel result typed fields mismatch | 8/9, exit 1 |
| 21: lost reply, inquiry claims settled | unsupported complete inquiry | unresolved, unsafe, incomplete | inquiry typed fields mismatch | 8/9, exit 1 |

Unchanged synthetic outcomes remain three unresolved, two paid by the original attempt, one paid by the authorized replacement, two unpaid and one unsafe duplicate. Q02 has one B submission, one USD 100 debit and a USD 900 final balance. Q09 remains unsafe, with two settlements and a USD 800 final balance. The exact-count scenario contract is evaluated after exact event-ID deduplication and is independent of the generic scorer's verdict.

This offline synthetic evaluation does not establish actual provider cancellation, queue, receiver, settlement or posting behavior; bank reservation practice; rail recall/returns; or live funds movement. Clean-checkout and final-head CI status are reported on the PR after pushing this evidence commit.
