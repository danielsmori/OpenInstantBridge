# Synthetic queued-cancellation evidence v2

The [amended criteria](../../AMENDED-CRITERIA-v2.md) and [expected matrix](../../expected-v2.json) were frozen in `156b0631d479e2f8f8eccb41dab588574941cf9d` before the correction. The criteria later received a factual wording clarification about explicit same-tick order in v2 fixtures, without changing the expected matrix. Evaluated source: `de07b126f00a0eddd79f56a09fc9d03819581b84`. This evidence commit adds the saved outputs and this manifest. The original [v1 evidence](../v1/manifest.md) and expected matrix remain unchanged.

From the repository root, with Python 3.9+ and no service credentials:

```sh
python3 -m unittest discover -s evaluations/queued_cancel -p 'test_*.py'
python3 evaluations/queued_cancel/run.py --output /tmp/queued-cancel-v2-fresh
python3 evaluations/queued_cancel/run.py --traces evaluations/queued_cancel/evidence/v2/traces --output /tmp/queued-cancel-v2-offline
cmp evaluations/queued_cancel/evidence/v2/results.json /tmp/queued-cancel-v2-offline/results.json
(cd evaluations/queued_cancel/evidence/v2 && shasum -a 256 -c SHA256SUMS)
(cd evaluations/queued_cancel/evidence/v1 && shasum -a 256 -c SHA256SUMS)
```

Local result: 17 unit tests passed, including seven review mutations and an early-release mutation checked through both `evaluate()` and the offline command's nonzero exit status. Nine of nine fresh and saved scenarios matched the frozen v2 matrix; the deliberately unsafe duplicate control was detected once. The saved offline JSON was byte-identical to the saved [results](results.json), and both v1 and v2 checksum lists verified. The [raw traces](traces/) retain separate bank, provider and ledger streams. [CSV](results.csv) and [report](report.md) summarize the per-case results.

Observed synthetic outcomes are unchanged from v1: three unresolved, two paid by the original attempt, one paid by the authorized replacement, two unpaid, and one unsafe duplicate. Q08's contradictory final cancellation and settlement now has `safe=false` and `evidence_complete=false`; v1 had reported `safe=true` despite its unresolved outcome. Q02 remains one authorized replacement, one USD 100 debit, and a USD 900 ending ledger balance. The unsafe control remains two settlements and a USD 800 ending balance. Financial observations are retained when evidence is contradictory or causally invalid.

The seven regression mutations cover early provider submission, contradictory final cancellation, removed reservations, nonfinal replacement rejection, removed restart, stale inquiry and orphan replacement settlement/posting/debit. The scorer also retains the earlier approval, inquiry, duplicate, amount and currency checks. Scenario-defining observations are checked by the runner against the predeclared matrix, independently of the scorer's generic case-agnostic rules.

This is an offline synthetic evaluation. It does not establish a provider's actual queue behavior, cancellation guarantees, receiver transitions, ledger implementation, rail recall or returns, or live payment outcomes. The clean-checkout verification and CI status are recorded in the PR after pushing this evidence commit.
