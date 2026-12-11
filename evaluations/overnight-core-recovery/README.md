# Overnight core recovery evaluation

This is a synthetic evaluation of the existing OpenInstantBridge outbound
`MessageRouter.routeOutbound` and `AvailabilityBridge.pollCoreAvailability` paths.
The Java core adapter and FedNow client are controlled test doubles. PostgreSQL,
Redis and RabbitMQ are real Testcontainers services. No FedNow service, vendor
core, bank account, or customer data was used.

## Reproduce

Base revision: `f97d218b028879a9a11bb9eb31ca22b9ae6219f6` (remote main on
2026-12-10). The tested PR commit is recorded in the PR description and the
reproduction record. The observer is the Java test source, fixture, and Python
evaluator in this checkout. **No local patch, ZIP, or Mac path is required.**

Prerequisites: Git, Python 3, Docker daemon, Maven with a Java 17+ runtime.
The tested environment used Maven 3.9.16 with Homebrew Java 27, Python 3.15.2,
Docker Engine 29.7.2 on macOS arm64. Maven dependencies resolve from `pom.xml`
and the pinned parent/BOM; container image tags are `redis:7-alpine`,
`rabbitmq:3-management`, and `postgres:16-alpine` as specified in
`AbstractInfrastructureIntegrationTest`. These tags are versioned but not digest
pinned, so an external registry update can change the exact container build.

From a **new empty directory**, with Docker running, copy the full tested
commit SHA from the recovery-fix PR
into `tested_commit` and run exactly:

```sh
git clone https://github.com/danielsmori/OpenInstantBridge.git
cd OpenInstantBridge
git fetch origin fix/late-core-confirmation-recovery
tested_commit=PASTE_THE_40_CHARACTER_SHA_FROM_PR_DESCRIPTION
git checkout --detach "$tested_commit"
./evaluations/overnight-core-recovery/reproduce.sh
```

The script runs existing unit and container-backed integration tests, evaluator
negative checks, and the three observer JUnit methods. It writes 36 new traces
under `target/overnight-core-recovery/raw/`, then strictly verifies the new
traces against `after-fixture.json` and the 36 original committed traces under
`evidence/raw/` against the original `fixture.json`. It also writes a
per-scenario `BEFORE-AFTER.md` comparison in the reproduction output. The command
exits nonzero if a trace is missing, duplicated, incomplete, or differs from the
predeclared routing or balance result. The separate copied-trace completeness
control must make routing `undetermined` and evidence `incomplete`.
The generated assessment includes separate `routing`, `balance`, and `evidence`
objects per run. `evidence/TRACE-RESULTS.md` presents those fields as a table.
`fixture.json` declares the required observation sequence for each scenario
(and policy where recovery differs). The verifier requires that order and reads
the final balances only from its named terminal observation. Removing a later
recovery step cannot turn a preceding balance snapshot into a final verdict.

The preserved before set has routing expected 36, final balances agree 30 /
mismatch 6, evidence complete 36. The corrected after set has routing expected
36, final balances agree 36, evidence complete 36. All six original mismatches
are the three capped and three uncapped lost-confirmation runs, each with
`bridge minus synthetic core = +30000` USD minor units. A complete mismatch is
a valid experimental result. `pass` is not used as a combined safety verdict.
The first baseline executed 35 tests and the second executed 22 container-backed
tests, all with zero failures/errors/skips in the original run.

## Fixture and provenance

`fixture.json` predeclares the cases, policy values, and expected decisions.
Each trace uses a fresh synthetic USD account starting at 100000 minor units.
Two distinct outage instructions are 30000 and 25000 minor units. A third
25000-unit probe occurs after the core becomes reachable and before the
automatic poll. The optional cap is 50000 minor units per account. An external
debit case removes 60000 minor units from the synthetic core only; there is no
supported cross-channel feed to provide that event to the bridge during the
outage. The visible-event variant is therefore untested and its runtime verdict
remains open.

Accepted synthetic rail responses post to the separate core-side balance once
per transaction ID. The unknown response does not post until an explicit later
synthetic confirmation event, also exactly once. The bridge's own balance is
read from Redis and its audit/saga/reconciliation rows from PostgreSQL. Raw
JSON fields mark sources and include timestamps, logical sequence, account and
transaction identifiers, minor-unit balances, window count, marker state,
rail attempts, audit rows, saga states and reconciliation run IDs. The Python
evaluator does not create, modify, or repair payments.

## Effective configuration

| Policy | `allow-sends` | `max-aggregate-send-amount` | `auto-on-core-recovery` |
|---|---:|---:|---:|
| Shipped | false | unset | true |
| Uncapped comparator | true | unset | true |
| Capped comparator | true | USD 500.00 | true |

For all three: availability poll interval 3600 seconds so the test controls
polls; automatic retry backoff initial/max 1 second; all other values inherit
`application.yml`. The observer directly calls the same poll method used by
the scheduled path. No wall-clock overnight wait is needed.

See `REPORT.md` for the original observation and
`evidence/BEFORE-AFTER.md` for the corrected comparison. The original raw
traces under `evidence/raw/` are unchanged; corrected raw traces are under
`evidence/after/raw/`. Both datasets use a synthetic core and rail.
