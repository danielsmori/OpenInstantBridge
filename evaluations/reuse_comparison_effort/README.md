# Synthetic implementation effort comparison

Run from a clean checkout of the evaluated commit:

```sh
python3 evaluations/reuse_comparison_effort/run.py --output target/reuse-effort/reproduced
python3 evaluations/reuse_comparison_effort/test_effort.py
python3 evaluations/reuse_comparison_effort/verify_saved.py evaluations/reuse_comparison_effort/evidence/v1
```

The runner verifies frozen input and published ZIP hashes, extracts the shipped kit, runs the existing standalone reporter and kit reporter over three synthetic interface formats, and retains raw reports, normalized kit input, per-case JSON/CSV, a printable PDF and volatile timing samples. It exits nonzero for a wrong independent label or failed negative control. [Protocol](PROTOCOL.md) and [saved evidence](evidence/v1/manifest.md) define the task, measurements, commands, limitations and reproducibility checks.

The ingress and supplemental duplicate-settlement/reference checks are shared custom work. Neither existing reporter provides those two checks. This author-run synthetic comparison does not measure human engineering time or validate a bank/provider integration.
