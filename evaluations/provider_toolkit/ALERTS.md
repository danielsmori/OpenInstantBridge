# Offline alert evaluation contract (v1)

This is a project-run, synthetic evaluation. The historical overnight records contain reconciliation summaries, not a complete native alert stream. Their financial results can be verified; their native alert performance is **undetermined**. `control.py` creates separate synthetic alert inputs to test the scorer itself.

Run the scorer with Python 3.10+ and no third-party packages:

```sh
python3 evaluations/provider_toolkit/control.py /tmp/provider-control
python3 evaluations/provider_toolkit/run.py /tmp/provider-control/control-observations.json /tmp/provider-control/control-expectations.json /tmp/provider-control/control-alerts.json /tmp/provider-control/control-score.json
```

`model.py` is the strict input validator; `schema/provider-evaluation-v1.schema.json` is the portable observations schema. Inputs are separate JSON files with the same dataset ID: observations, predeclared expectations, and independently supplied alert feeds. No expected label is inserted into an event or alert. Each event has a pseudonymous case/correlation key, operation, source, phase, currency, completeness flag, source reference and time basis. Money uses integer minor units. `source_ref` is an allowlisted repository-relative path. The importer rejects extra fields, including raw provider payloads and account numbers.

| Check | Unit and trigger | Required independent observation | Issue rule |
|---|---|---|---|
| `final_balance` | case/account at named terminal recovery | one complete bridge and one complete core available balance in same currency | amounts differ; signed difference is bridge minus core |
| `missing_posting` | case/operation at terminal | complete core posting count and predeclared reference count | observed count below reference |
| `duplicate_posting` | case/operation at terminal | same counts | observed count above reference |
| `extra_submission` | case/operation at terminal | complete rail submission-attempt count | more than one submission attempt; this is not a settlement or customer debit count |
| `unresolved_outcome` | case/operation at declared review checkpoint | complete bridge outcome at that checkpoint | outcome is not final; a normal pending hold before review is not an error |

Assessment windows are inclusive in phase order (`submission`, `pending`, `recovery`, `terminal`). A candidate alert must match case feed, correlation key, operation, check and window. Matching considers all complete, scorable windows in that group at once and maximizes the number of one-to-one matches. Narrower windows take priority when a single alert fits multiple units; stable phase, time representation and alert ID break ties. Only after matching are unused alerts classified: an alert eligible for an already matched window is a duplicate; one after every eligible window is late; the rest are unmatched. An out-of-order file has the same result. An incomplete observation cannot consume an alert needed by a complete window. Wall-clock and simulated ticks are never compared; delay is unavailable across time bases, without a timestamp, or when an alert appears to precede the trigger. Simulated delay is labeled in ticks, not seconds.

An issue with a timely alert is TP; without one it is FN. A clean unit with a timely alert is FP; without one it is TN. A missing or incomplete alert feed, an incomplete required observation, or an undetermined expected result is excluded and reported as undetermined. A complete feed with zero alerts permits FN or TN. Recall = TP/(TP+FN), precision = TP/(TP+FP), and false-positive rate = FP/(FP+TN); zero denominators display as unavailable. These are counts of defined assessment units, not incident frequencies.

The six-case control gives TP=2, FN=2, FP=1, TN=1, one duplicate and one late alert. The 36 historical cases in each dataset have 369 defined units and 369 excluded alert classifications because their feeds are missing. This says nothing about actual provider monitoring.
