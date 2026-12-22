# Frozen protocol: provider report reuse comparison

Status: frozen before either implementation or measurement. This experiment uses synthetic records only. The tested kit is the already published `evaluations/provider_toolkit/dist/provider-evaluation-kit-v1.1.1.zip`, whose existing `.sha256` file must verify. It is not modified for this experiment.

## Task and boundaries

Produce a machine-readable export-to-report result for four pseudonymous cases from a flat event export, independent expectations, and a complete empty alert feed. Report per case: transaction outcome, terminal bridge/core balances and signed difference or undetermined, and the observed status for final balance, missing posting, and extra submission. Reject malformed input and contradictory predeclared expectations. Preserve case order independence. Run the identical task for format A and renamed format B. The second format changes column names only.

**A:** A competent minimal standalone Python 3 standard-library implementation, without importing or copying OpenInstantBridge code or opening its toolkit. It may use normal public Python documentation. **B:** The unchanged, pinned ZIP kit's `import_generic.py` and `report_generic.py` with only mapping/configuration supplied for these exports. Neither implementation reads holdout files during development. A shared runner may project each implementation's full report to the agreed semantic fields; it is counted separately, not as integration code.

Both implementations receive the same export, expectations, and alert feed. The full report need not be byte-identical; the predeclared semantic projection must match. No PDF is required. Each command must exit nonzero on malformed or contradictory inputs without creating a successful report.

## Fixed cases and expectations

| Case | Final balances, USD minor units | Posting count | Rail submission count | Expected projection |
| --- | --- | ---: | ---: | --- |
| clean | bridge 100000, core 100000 | 1 | 1 | agree, 0; clean, clean, clean |
| mismatch | bridge 100000, core 70000 | 1 | 1 | mismatch, +30000; issue, clean, clean |
| missing_core | bridge 100000, core absent | 1 | 1 | undetermined, no difference; undetermined, clean, clean |
| duplicate | bridge 100000, core 100000 | 1 | 2 | agree, 0; clean, clean, issue |

Each case also has a complete terminal `COMPLETED` outcome. The feed is explicitly complete and empty, so an observed issue has no matching alert; alert quality is not a performance claim about the middleware. The holdout reverses record order; a second holdout renames columns. Two negative controls add an unallowlisted `customer_name` column or contradict a clean balance expectation. Exact fixture bytes and SHA-256 hashes are frozen in `fixtures/SHA256SUMS` before implementation.

## Pass and measurement rules

Pass requires A and B to match the independent expected projection for every case and both formats, including the undetermined case. Both must reject the two negative controls. Holdouts are run after the implementations are frozen. Any non-equivalence or blocked case stays in the report.

Count newly authored nonblank, noncomment Python lines in each implementation and mapping/configuration bytes separately. Include generated glue if used. Existing kit code and shared fixture/runner/test code are separate categories; do not credit them as newly authored B integration. Count commands and manual decisions from the recorded command transcript and decision log. Record direct new dependencies, setup steps, reused components, raw outputs, source and ZIP revisions, and hashes. Runtime is wall-clock process runtime only, not engineering time. No productivity, savings, adoption, provider validation, or outside reproduction claim follows from this test.

The comparison is a single author-run engineering exercise. It does not randomize developer assignment or isolate human learning; the two implementations are therefore descriptive, not causal evidence. Reproduce from a clean public checkout with the command in the final manifest.
