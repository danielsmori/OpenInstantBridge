# Frozen synthetic reuse effort protocol

Status: freeze this file, `fixtures/`, and `make_fixtures.py` in a commit before writing the adapters or recording measurements. This is an author-run engineering comparison, not a productivity or vendor study.

## Task and inputs

For each synthetic payment, report final bridge/core balance agreement, missing posting, extra rail submission, duplicate settlement, and whether the original response reference is unambiguous. Preserve an undetermined result when required evidence is absent. Both arms receive exactly the same sanitized raw exports and predeclared native-toolkit assessment units. Expected labels are stored separately and are never loaded by an implementation. The comparison runner alone checks them.

Integration Alpha uses nested event envelopes and decimal dollar strings. Integration Beta uses split account, rail and posting feeds, typed IDs and integer minor units. Beta v2 migrates to nested transaction objects, integer micro units and millisecond timestamps. The same six cases are encoded in each. Beta v2 is a held-out interface change: the common scoring logic and Alpha/Beta v1 adapters must be committed before its adapter is implemented or measured. All input is synthetic.

| Case | Final balance | Missing posting | Extra submission | Duplicate settlement | Reference |
| --- | --- | --- | --- | --- | --- |
| clean | agree | clean | clean | clean | linked |
| lost_confirmation | agree | clean | issue | clean | linked |
| missing_posting | agree | issue | clean | clean | linked |
| balanced_double_settlement | agree | clean | clean | issue | linked |
| incomplete | undetermined | undetermined | clean | undetermined | unavailable |
| ambiguous_reference | agree | clean | clean | clean | ambiguous |

The balanced duplicate has a source-reported count of two settlements and an explicitly observed synthetic offsetting credit; the closing balance still agrees. `lost_confirmation` has an explicit lost-response flag and two submissions. `incomplete` has no terminal core balance or complete posting feed. `ambiguous_reference` has two candidate original IDs for one reply. Negative controls: unknown personal-data field, malformed money unit, and conflicting duplicate event ID. These must fail closed at shared ingress before either arm emits a report. Order permutations must leave labels unchanged.

## Arms and fairness

Arm A uses the existing standalone reporter from `evaluations/reuse_comparison/standalone.py`, without OpenInstantBridge toolkit imports. Arm B uses the unchanged published `provider-evaluation-kit-v1.1.1.zip` importer and generic reporter. Both use the same source-neutral ingress adapter, which is measured separately as shared authored integration code. A small shared supplement checks duplicate settlement and reference ambiguity because neither reporter has those native checks. This is disclosed as shared logic, never credited to the kit. Both arms use the same expectations and alert feed. No toolkit changes are allowed. This comparison can therefore produce neutral adaptation effort; it must not force a favorable kit result.

## Measurements and pass rules

For every integration and arm report correct detections, misses, false positives, undetermined, malformed errors, and case-level semantic parity. Track setup and incremental migration separately. Count physical added/deleted lines and files using `git diff --numstat` between frozen protocol, common-v1, and migration commits; count nonblank, noncomment authored Python lines and JSON configuration bytes separately. Include shared ingress, supplement, runner, tests and generated glue as separate categories. Existing standalone and ZIP contents have zero newly authored lines but report their file count, bytes and SHA-256 as reused code. Record dependencies and all commands. Run three fresh repetitions per arm from separate temporary directories; record setup and execution wall time as volatile measurements only. Do not derive person-hours, savings, adoption or independent reproduction from them.

Pass requires all positive case labels to match the independently frozen expected labels for each format, both arms to reject negative controls, unchanged published kit hash, and fresh versus saved deterministic output equality. All misses or blocked cases remain in the report. An author clean-checkout rerun is required; a blank outside-review record is included. No live provider or bank access is in scope.
