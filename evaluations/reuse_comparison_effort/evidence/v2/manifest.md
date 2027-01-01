# Synthetic reuse comparison evidence v2 — 2027-01-01

## Provenance and reproduction

Tested source: `2d8d8b699fa1a8841c9d4195503bfda8e11f6135`, based on current `main` after #185. [The v2 clarification](../../CLARIFICATION-v2.md) was frozen at `e94743a8787b07b9ab193ee0b2300da1106af0ef` before the fixes. The original [protocol](../../PROTOCOL.md), fixtures and [v1 archive](../v1/manifest.md) remain unchanged. [manifest.json](manifest.json) records source, fixture, toolkit and historical archive hashes. `SHA256SUMS` covers every deterministic file here, including both manifest files; volatile local timings are retained separately.

From a clean checkout of the evidence revision:

```sh
python3 evaluations/reuse_comparison_effort/verify.py
```

The verifier checks source file hashes in both full and shallow checkouts; a full checkout also checks those bytes against the recorded source commit. It tests the four corrected failure groups, rejects rehashed contradictions in temporary archives, checks the saved raw reports and all 108 repetition rows offline, and reruns the 36-row comparison. It compares every regenerated deterministic file with this archive byte for byte. Offline review alone is:

```sh
python3 evaluations/reuse_comparison_effort/verify_saved.py evaluations/reuse_comparison_effort/evidence/v2
```

## Results and change from v1

| Measure | Reviewed v1 | Corrected v2 |
| --- | ---: | ---: |
| First-repetition comparison rows | 36/36 | 36/36 |
| Individually retained, verified repetition rows | not retained | 108/108 |
| Negative ingress controls rejected | 3/3 | 3/3 |
| Rehashed contradictions from review probes rejected | 0/5 | 5/5 |

Six cases, three formats and two reporter implementations yield 36 rows. Three runs of each arm and format yield 108 per-case verification rows. The clean, lost-confirmation, missing-posting, balanced-duplicate, incomplete and ambiguous-reference outcomes remain the same in both arms and all formats. Missing core balance and incomplete posting remain undetermined. The balanced duplicate settlement remains an issue even though the account balance agrees. The shared supplement, rather than either reporter's native alert matching, labels duplicate settlement and reference ambiguity.

[results.json](results.json) and [results.csv](results.csv) retain expected versus observed labels for the 36 comparison rows. [repetitions.json](repetitions.json) records every repetition and match separately; all 18 raw reporter outputs are saved, alongside three normalized kit inputs. [report.pdf](report.pdf) is printable; [report.md](report.md) contains the same case list. [timings-volatile.json](timings-volatile.json) records local process time only and is not a deterministic artifact. The blank [outside-review form](../../OUTSIDE-REVIEW.md) remains unfilled.

The reviewed baseline allowed a wrong second repetition, duplicate report and result IDs, rehashed financial and native-check contradictions, a false negative-control result, whitespace references and a null submission crash. The v2 tests now assert nonzero or controlled rejection for each. Native assessment labels are generated from input observations; `fixtures/expected.json` is the separately frozen comparison truth and never passed to either scorer. The source observations and both saved reporters are cross-checked before interpreting their output.

The corrected source added validation, per-repetition retention, archived rescoring and tests. `git diff --numstat e94743a 2d8d8b6` gives the physical changes: shared ingress +2/-1, runner +84/-9, saved verifier +164/-23, new verification script +42 and regression tests +143; CI and README were updated. These are correction and evaluation lines, not arm-specific integration effort. The earlier measured adaptation surface remains shared and neutral between arms. The existing standalone and published kit are unchanged by hash. The three v2 median process times (A/B) were Alpha 21.90/43.16 ms, Beta v1 21.71/43.36 ms and Beta v2 21.66/42.90 ms on this author machine; these are volatile runtime samples, not development time.

## Limits

This is one author-run, synthetic exercise. Shared ingress and supplemental checks serve both arms, so the comparison cannot isolate either reporter's native alert effectiveness or demonstrate comparative labor savings. Source-provided submission and settlement counts do not prove real network outcomes. There are no provider calls, bank data, independent reproduction, adoption or productivity measurements.
