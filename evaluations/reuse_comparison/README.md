# Synthetic provider report reuse comparison

The [protocol](PROTOCOL.md) and [fixtures](fixtures/) were frozen in commit `450c654b6bb1b782fc8e704b2039b30dd096b82c`, before the standalone implementation (`7399fd3a5b9bd1620e1c64f1a2c0972c7c4cd118`) or measurements. Both paths process the same sanitized synthetic flat event export, independent expectations, and empty complete alert feed. Format B renames all export columns; the behavior is unchanged.

From a clean checkout containing the comparison, run:

```sh
python3 evaluations/reuse_comparison/compare.py --output target/reuse-comparison/reproduced
```

The runner verifies the frozen fixture hashes and the checksum of the unchanged published provider toolkit ZIP, extracts the ZIP, and runs both paths for four positive variants and two negative controls. It exits nonzero on a projection mismatch, failed rejection, or changed pinned input. The exact source, results, counting rules, and limitations are in [evidence/v1/manifest.md](evidence/v1/manifest.md). Raw reports and per-command outcomes are in [evidence/v1/raw/](evidence/v1/raw/).

The toolkit ZIP is used as shipped. The comparison does not establish engineering hours, productivity savings, bank adoption, provider validation, or live payment behavior.
