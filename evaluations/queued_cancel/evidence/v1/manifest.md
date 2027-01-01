# Queued cancellation synthetic evidence v1

The [protocol and expected outcomes](../../PROTOCOL.md) were frozen at `6945df32b23092a8abe53cbb5f9baa550a99e624`, before implementation or measurement. The expected matrix SHA-256 is `d6f06de1ad08ee781466e5ffd16519ffc95ea0b19d2a0c5c88c051072db4740c`. The evaluated source commit is `cce5f21c8b6da124668f3afd7d50b616e0bf150c` (Python standard library, no provider or rail access). The evidence commit adds only the saved outputs and this manifest.

From the repository root:

```sh
python3 -m unittest discover -s evaluations/queued_cancel -p 'test_*.py'
python3 evaluations/queued_cancel/run.py --output /tmp/queued-cancel-fresh
python3 evaluations/queued_cancel/run.py --traces evaluations/queued_cancel/evidence/v1/traces --output /tmp/queued-cancel-offline
cmp evaluations/queued_cancel/evidence/v1/results.json /tmp/queued-cancel-offline/results.json
cd evaluations/queued_cancel/evidence/v1 && shasum -a 256 -c SHA256SUMS
```

The saved run produced 9/9 expected scenarios and detected the one deliberately unsafe control. The nine tests passed; offline rescoring of the saved traces was byte-identical in `results.json`. [Raw traces](traces/) are separate bank, provider, and ledger streams. [Results JSON](results.json) contains per-attempt submission, settlement, posting, debit, hold and release counts, final balance and hold, unauthorized attempts, unresolved status, findings and expected-versus-observed comparison. The [CSV](results.csv) and [table](report.md) summarize the same run.

A separate clean public shallow clone of `eval/queued-cancel-replacement` at `aa9f7805701cd2de1edfbc98d92b2d617940bedc` ran the nine tests, generated 9/9 fresh traces, re-scored the saved traces to byte-identical JSON, and verified every SHA-256 entry. This was performed by the project author, not an independent engineer.

Outcomes: three unresolved (queued pending, lost cancellation reply, contradictory cancellation/settlement), two paid by the original attempt, one paid by the authorized replacement, two unpaid, and one duplicate unsafe control. Only the unsafe control submitted both attempts without valid replacement authorization; it has one submission per channel yet two logical settlements and a USD 800 final balance. In the valid replacement case the original cancellation was final, a complete independent queue inquiry found no settlement or posting, and a matching destination approval preceded the B dispatch. A lost cancellation reply did not permit a retry. The restart case used reversed and repeated events and retained one A submission.

All values are synthetic. This does not establish provider queue semantics, cancellation guarantees, actual receiver behavior, rail recall/returns, bank funds-availability practice, or live payment outcomes. The Modern Treasury note is only a prompt for our hypotheses and reports none of the unsafe outcomes shown here. If a later correction changes these results, retain this original version and publish a new evidence directory.
