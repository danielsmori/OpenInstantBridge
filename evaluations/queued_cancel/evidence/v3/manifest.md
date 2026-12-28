# Synthetic queued-cancellation evidence v3

Generated on 2026-12-28 UTC from tested source `9c48adc38a8b3c02ecaf176b6bd93612b2d0cafd`. The additive [v3 criteria](../../AMENDED-CRITERIA-v3.md) and [expected matrix](../../expected-v3.json) were frozen first in `9ed6a0a13ba05f088094c9c29d044ae9b88ca5d9`. The [v1](../v1/manifest.md) and [v2](../v2/manifest.md) protocol, matrices and evidence are unchanged. This evidence commit adds the saved output files and this manifest.

From a clean checkout of this PR at the evidence commit, run from the repository root with Python 3.9+:

```sh
python3 -m unittest discover -s evaluations/queued_cancel -p 'test_*.py'
python3 evaluations/queued_cancel/run.py --output /tmp/queued-cancel-v3-fresh
python3 evaluations/queued_cancel/run.py --traces evaluations/queued_cancel/evidence/v3/traces --output /tmp/queued-cancel-v3-offline
cmp evaluations/queued_cancel/evidence/v3/results.json /tmp/queued-cancel-v3-fresh/results.json
cmp evaluations/queued_cancel/evidence/v3/results.json /tmp/queued-cancel-v3-offline/results.json
(cd evaluations/queued_cancel/evidence/v3 && shasum -a 256 -c SHA256SUMS)
(cd evaluations/queued_cancel/evidence/v2 && shasum -a 256 -c SHA256SUMS)
(cd evaluations/queued_cancel/evidence/v1 && shasum -a 256 -c SHA256SUMS)
```

Local source verification: 29 tests passed, including each of the eight new mutations through both the generic scorer and the offline runner's nonzero exit status. The unchanged synthetic matrix matched 9/9 in a fresh run and in offline rescoring, with one deliberately unsafe control detected. Fresh and offline `results.json` files were byte-identical to the saved [JSON](results.json). All three evidence checksum lists verified. The [raw traces](traces/) separate bank, provider and ledger records; the [CSV](results.csv) and [report](report.md) show outcome, final balance and hold, safety, evidence completeness and scenario assertions.

Before this correction, diagnostic mutations 8–12 and 14 still returned 9/9 from the v2 runner. Mutations 13 and 15 changed outer totals and returned 8/9, but the scorer incorrectly labeled each safe and evidence-complete. After correction, each of the eight independently returns 8/9 for its intended causal, terminal, receiver-state or reservation reason. The current regression suite constructs equivalent mutations itself; the local diagnostic archive is not a reproduction dependency and is not included in this repository.

| Review mutation | Scorer finding | Observed outcome | Safe | Evidence complete | Offline matrix |
| --- | --- | --- | --- | --- | --- |
| 8: inquiry after B dispatch | `inquiry_after_replacement_dispatch` | paid replacement | false | false | 8/9, exit 1 |
| 9: B rejection before submit | `rejection_before_submit` | unresolved | false | false | 8/9, exit 1 |
| 10: B rejected and settled | `terminal_outcome_conflict` | unresolved | false | false | 8/9, exit 1 |
| 11: restart after settlement | `restart_after_terminal` | paid original | false | false | 8/9, exit 1 |
| 12: incomplete inquiry, replacement blocked | `invalid_cancel_inquiry` | unpaid | true | false | 8/9, exit 1 |
| 13: A terminal release missing | `terminal_release_missing` | paid replacement | false | false | 8/9, exit 1 |
| 14: initial queued receiver marked available | `invalid_initial_queue` | unresolved | false | false | 8/9, exit 1 |
| 15: B terminal release missing | `terminal_release_missing` | unresolved | false | false | 8/9, exit 1 |

Unchanged synthetic outcomes remain three unresolved, two paid by the original attempt, one paid by the authorized replacement, two unpaid and one unsafe duplicate. Q02's valid replacement has one B submission, one USD 100 debit and a USD 900 final balance. Q06's definitive B rejection is unpaid with zero outstanding hold. Q08 remains unresolved and evidence-incomplete despite its observed USD 900 balance. Q09 remains unsafe, with two settlements and USD 800 final balance.

The evaluation is offline and synthetic. It does not validate a provider's cancellation, queue, receiver, settlement or posting semantics; a bank's actual reservation handling; rail recall/returns; or live funds movement. Clean public checkout verification and CI status are reported on the PR after pushing this evidence commit.
