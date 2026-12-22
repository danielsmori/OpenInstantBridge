# Contributing to OpenInstantBridge

OpenInstantBridge is a synthetic reference project for legacy-core and instant-payment integration. Public code is available under [Apache License 2.0](LICENSE) without a service engagement. Local fixture results are not evidence of a live rail, vendor, or bank deployment. Read [governance](GOVERNANCE.md) and [security reporting](SECURITY.md) before submitting work.

## Start with a reviewable scope

1. Search existing issues and pull requests. For a significant change, open an issue describing the payment impact, reuse case, assumptions, and proposed evaluation.
2. Fork the repository and use a focused branch. Preserve existing source, evidence, history, and author attribution.
3. Use synthetic fixtures. Never upload credentials, customer data, restricted vendor specifications, or private engagement material. For authorized provider access, identify product, environment, API version, and claim limits without posting secrets.
4. Run the tests that cover the affected behavior. For a payment outcome, rerun the relevant scenarios and inspect state, balance, holds, and submission counts. Record failed and unavailable observations.
5. Submit a PR using the [template](.github/pull_request_template.md). Include exact commands, tested commit, outputs, limits, and rollback. The maintainer may request changes; authorship remains credited in Git history and applicable release notes.

## Local setup

Use Java 17, Maven, Python 3, and Docker with Compose for the service integration tests. From a clone:

```sh
python3 scripts/preflight.py
docker compose up -d
mvn -B test --no-transfer-progress
mvn -B test -Dgroups=integration -DexcludedGroups= --no-transfer-progress
```

The app runs with `mvn spring-boot:run`; see [README.md](README.md) for the demo and local-only fixture gates. The published [provider toolkit](evaluations/provider_toolkit/README.md) runs offline without Docker. Do not claim provider validation from its mock exports.

## Review and release practice

Payment-impacting changes should come with a regression test and source-linked evidence. Use the [release checklist](docs/reliability/RELEASE-CHECKLIST.md) when preparing a versioned release. The checklist guides future work and does not certify older releases. Keep original failed evidence when publishing a corrected bundle. Record a durable design decision under [`docs/adr/`](docs/adr/) when behavior or claim boundaries change.

Standard Java conventions apply. Document public APIs and keep identifiers stable unless a migration is justified. Existing historical names in artifacts and code may remain for traceability.
