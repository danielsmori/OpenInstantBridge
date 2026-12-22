# Governance

OpenInstantBridge is a maintainer-led project published under [Apache License 2.0](LICENSE). Anyone may read, use, fork, evaluate, and contribute to the public code without a service engagement. Repository access does not imply access to a bank, vendor, payment rail, or private specifications.

## Roles and credit

- **Maintainer.** Daniel Stelzer Mori ([@danielsmori](https://github.com/danielsmori)) reviews changes, makes repository decisions, and publishes releases and evidence.
- **Contributors.** Anyone may propose an issue or pull request. Preserve the author's Git attribution. Credit accepted work in release notes or the changelog where applicable; review does not guarantee acceptance.
- **Evaluators.** Anyone may reproduce public experiments and report failures. Publish a report with its author's permission and retain its limits.

## Decisions and priorities

Use issues and pull requests for reviewable proposals. Record decisions with lasting architectural or evidence consequences in [`docs/adr/`](docs/adr/). State alternatives, assumptions, affected payment outcomes, and a way to revisit the decision. The maintainer decides after review, including when contributors disagree; disclose a relevant personal or commercial conflict in the proposal so reviewers can assess it. A contributor with a conflict should not be the sole reviewer of that change.

Triage first by potential effect on funds availability, duplicate submission, recovery, or other payment outcomes; then by likely reuse and the cost of a reproducible correction. A cosmetic issue may wait while an uncertain outcome is unresolved. This is a prioritization method, not a service-level promise.

## Review and evidence

Use the [pull request template](.github/pull_request_template.md). Changes that may alter payment behavior require relevant scenario reruns and a check of state, balance, holds, and simulator submission counts as applicable. Record failures and unavailable observations rather than replacing them with a successful narrative. Public evidence should identify the tested source revision, commands, fixture versions, raw results, checksums, limitations, and any rollback path; use the [release checklist](docs/reliability/RELEASE-CHECKLIST.md). Keep failed original artifacts when publishing corrections, and label the before and after versions. An example of versioned correction is the [cross-channel recovery archive](evaluations/cross_channel_recovery/evidence/).

Quarterly evaluated releases are a planning target, subject to review and available evidence. They are not a deadline or SLA. A handoff should identify the current maintainer, open risks, reproducible commands, pending decisions, and release evidence so another engineer can continue the work. Changes to this document require a pull request.

## Public and private boundaries

Do not put customer or third-party personal data, institution or vendor credentials, restricted specifications, or confidential evaluation records in the repository, issues, logs, screenshots, or artifacts. Publish a synthetic reproduction or interface clarification only with the relevant permission. Public review and credit do not transfer ownership of a private engagement or authorize access to its materials. Report security concerns through the coordinated private process in [SECURITY.md](SECURITY.md), without public exploit details.
