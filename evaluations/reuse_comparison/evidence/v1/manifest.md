# Reuse comparison evidence v1

## Provenance and reproduction

- Frozen protocol and fixture commit: `450c654b6bb1b782fc8e704b2039b30dd096b82c`.
- Standalone implementation commit: `7399fd3a5b9bd1620e1c64f1a2c0972c7c4cd118`.
- Measured source commit (runner and CI included): `fe69ef7e7c59c7c167a508cd14da0f7eb5fec46b`.
- Published toolkit: `provider-evaluation-kit-v1.1.1.zip`, SHA-256 `a165a48dfd3c200c8984f15e24ae2379cac30f93a90dc676f24a07ddd0de1d9c`; no kit source or archive edits.
- Fixture manifest SHA-256: `d3b987b14dd0b257137f8941cee26f06a4e786070d696c24b6305ac5cd55457e`.
- Measurement host: macOS arm64, Python 3.15.2. The exact command was `python3 evaluations/reuse_comparison/compare.py --output evaluations/reuse_comparison/evidence/v1/raw`. A clean public-checkout rerun is recorded below.
- Verify: `cd evaluations/reuse_comparison/fixtures && shasum -a 256 -c SHA256SUMS`; then `cd ../evidence/v1 && shasum -a 256 -c SHA256SUMS`. Reproduce outputs with `python3 evaluations/reuse_comparison/compare.py --output target/reuse-comparison/reproduced` from repository root. Runtime values will vary; semantic projections must match.

An outside-style reproduction used a new `/tmp` directory and `git clone --depth 1 --branch eval/provider-reuse-comparison https://github.com/danielsmori/OpenInstantBridge.git`. The public clone was at `b80ef597d271c5484024a04ded9fe455800c15a9`. From its root, `python3 evaluations/reuse_comparison/compare.py --output target/reuse-comparison/public-clone` returned `6/6 variants passed`; both fixture and evidence SHA-256 manifests passed; every saved variant pass result matched the fresh result. This was performed by the project author, not an independent engineer.

## Observed outcomes

Each positive variant has four cases and 12 assessment units. `mismatch` is +USD 300 (bridge minus core) despite a completed transaction; `missing_core` has an undetermined final balance while posting and submission checks remain clean; `duplicate` has an extra rail submission. These are constructed synthetic records, not provider or middleware measurements.

| Input | Standalone A | Shipped toolkit B | Parity and independent expectation | A process ms | B total process ms |
| --- | --- | --- | --- | ---: | ---: |
| Primary format A | 4/4 cases | 4/4 cases | Pass | 32.17 | 72.94 |
| Renamed format B | 4/4 cases | 4/4 cases | Pass | 28.14 | 78.44 |
| Reordered holdout A | 4/4 cases | 4/4 cases | Pass | 33.90 | 60.04 |
| Reordered, renamed holdout B | 4/4 cases | 4/4 cases | Pass | 33.81 | 102.48 |
| Unallowlisted customer field | Rejected | Rejected | Pass; no report | 33.61 | 28.99 |
| Contradictory expectation | Rejected | Rejected | Pass; no report | 32.00 | 97.86 |

The complete [comparison JSON](raw/comparison.json) stores each command, exit code, sanitized diagnostic, semantic projection, and elapsed nanoseconds. Raw A and B reports and B normalized inputs are in each variant subdirectory. There were no non-equivalent or blocked variants in this bounded task.

## Counting rules and measured integration surface

Count nonblank, noncomment physical lines, including docstrings, in newly authored Python files. Count configuration as UTF-8 file bytes. Count each subprocess invocation in the comparison JSON; a failed import does not trigger the B report command. Count setup actions separately. Existing source and shared evaluation machinery do not count as either arm's newly authored integration code. No generated glue was used.

| Measure | A: standalone | B: unchanged toolkit |
| --- | ---: | ---: |
| Newly authored integration Python | 108 lines (`standalone.py`, 122 physical) | 0 lines |
| Column mapping used | 2 frozen JSON files, 551 + 687 = 1,238 bytes | Same 2 files, 1,238 bytes |
| Commands per positive input | 1 | 2 (import, report) |
| Commands over six variants | 6 | 11 |
| Direct new third-party dependencies | 0 | 0; published 180,385-byte ZIP is an existing input |
| Setup | Python 3; no extraction | Python 3; verify checksum and extract one ZIP |
| Existing reusable components invoked | None | importer, input model, scorer, generic report builder |

Shared work is reported separately: fixture generator 76 counted lines, comparison runner 122 counted lines, protocol, fixtures, expectations, and this report. Manual decisions during measurement: zero; the task, four cases, two column formats, two negative controls, projection fields, and pass criteria were predeclared in the frozen protocol. Setup is described above; all 6 A and 11 B process invocations are in the raw transcript. This is a descriptive code-and-command comparison, not a measured time saving. Runtime is process wall-clock time on one host and should not be interpreted as authoring time.

## Limits and corrections

One author designed and ran both paths, and had inspected the toolkit while planning; the implementations are not independent developers or blinded human trials. The standalone implementation is scoped to the frozen USD, terminal-phase task. B has broader existing capabilities that this comparison does not measure. The holdouts were kept out of implementation inputs until the standalone commit, but they are public in the final repository. The fixtures, expectations, and feed are project-created, and neither path called a vendor, bank, or payment rail. No PDF or production operation was evaluated. Retain this v1 evidence if a later correction changes the test.
