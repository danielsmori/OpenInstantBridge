# Evaluated release checklist

Use this before a future tag or release. A checked item means the referenced artifact was inspected for that release; this document does not claim older releases followed the process.

- [ ] Pin the source commit, dependency versions, fixture/schema versions, and any container image digest. Record the environment and whether every component is synthetic, provider-hosted, or live.
- [ ] Select scenarios based on changed payment behavior. Rerun them and preserve exact commands, raw inputs, raw outputs, tests, failures, and unavailable specifications. Inspect routing, state, balances, holds, and rail submission counts where applicable.
- [ ] Verify independent expectations and negative controls. Mark undetermined outcomes when evidence is incomplete; do not infer success from a missing observation.
- [ ] Publish a versioned evidence directory with a manifest, SHA-256 checksums, evaluated source revision, result table, claim limits, and an outside-engineer reproduction command. Keep prior failed bundles immutable when issuing corrections.
- [ ] Check local links and exemplar evidence hashes: `python3 scripts/check_governance_evidence.py`. Then run the relevant project tests and a clean-checkout reproduction. Record which checks passed, failed, or were unavailable.
- [ ] Document a rollback path for code, configuration, and any evidence correction. Do not erase a published failed result.
- [ ] Review contributor credit, security/private-work boundaries, and release notes before a tag. A dry run of `.github/workflows/release.yml` is available via `workflow_dispatch`; a tag publishes externally.

Existing examples to inspect, without claiming retroactive compliance: the [S02 comparison manifest](evidence/s02-comparison-2026-11-10/manifest.md), its [checksums](evidence/s02-comparison-2026-11-10/SHA256SUMS), and the [versioned provider kit](../../evaluations/provider_toolkit/README.md).
