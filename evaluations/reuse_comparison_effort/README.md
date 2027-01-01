# Synthetic implementation effort comparison

Run from a clean checkout of the evaluated commit:

```sh
python3 evaluations/reuse_comparison_effort/verify.py
```

The verifier runs all regression tests, checks the [v2 saved evidence](evidence/v2/manifest.md) and hashes, and compares a clean rerun's deterministic files byte for byte. The [v1 archive](evidence/v1/manifest.md) is retained. The runner verifies frozen input and published ZIP hashes, extracts the shipped kit, runs the existing standalone reporter and kit reporter over three synthetic interface formats, and retains raw reports for every repetition, normalized kit input, 36 comparison rows, separate per-repetition checks, JSON/CSV, a printable PDF and volatile timing samples. It exits nonzero for a wrong label in any repetition or failed negative control. [Protocol](PROTOCOL.md) and [v2 clarification](CLARIFICATION-v2.md) define the task and measurement boundaries.

The ingress and supplemental duplicate-settlement/reference checks are shared custom work. Neither existing reporter provides those two checks. Native assessment labels are derived from input observations; the separate frozen labels are comparison expectations. This author-run synthetic comparison does not measure human engineering time or validate a bank/provider integration.
