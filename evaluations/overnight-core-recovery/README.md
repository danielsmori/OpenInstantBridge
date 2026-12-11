# Overnight core recovery evaluation

This is a synthetic evaluation of the existing OpenInstantBridge outbound
`MessageRouter.routeOutbound` and `AvailabilityBridge.pollCoreAvailability` paths.
The Java core adapter and FedNow client are controlled test doubles. PostgreSQL,
Redis and RabbitMQ are real Testcontainers services. No FedNow service, vendor
core, bank account, or customer data was used.

## Reproduce

Base revision: `f97d218b028879a9a11bb9eb31ca22b9ae6219f6` (remote main on
2026-12-10). The observer is the Java test source and Python evaluator in this
directory and `src/test/java/io/openfednow/shadowledger/Overnight*PolicyTest.java`
plus `OvernightRecoveryObserver.java`. The accompanying ZIP contains a patch
against the base and `reproduce.sh` for a clean extraction.

Prerequisites: Git, Python 3, Docker daemon, Maven with a Java 17+ runtime.
The tested environment used Maven 3.9.16 with Homebrew Java 27, Python 3.15.2,
Docker Engine 29.7.2 on macOS arm64. Maven dependencies resolve from `pom.xml`
and the pinned parent/BOM; container image tags are `redis:7-alpine`,
`rabbitmq:3-management`, and `postgres:16-alpine` as specified in
`AbstractInfrastructureIntegrationTest`. These tags are versioned but not digest
pinned, so an external registry update can change the exact container build.

From this branch checkout, with Docker running:

```sh
mvn -B test -Dtest=MessageRouterBridgeSendsGuardTest,MessageRouterAggregateCapTest,BridgeModeAggregateCapTest,ReconciliationAggregateWindowTest -DfailIfNoTests=false -Dgroups= -DexcludedGroups=
mvn -B test -Dtest=AutomaticReconciliationIntegrationTest,ReconciliationLostUpdateIntegrationTest,ReconciliationQueryIntegrationTest -Dgroups=integration -DexcludedGroups=
mvn -B test -Dtest=OvernightShippedPolicyTest,OvernightUncappedPolicyTest,OvernightCappedPolicyTest -Dgroups=integration -DexcludedGroups=
python3 evaluations/overnight-core-recovery/evaluate.py evaluations/overnight-core-recovery/fixture.json target/overnight-core-recovery/raw target/overnight-core-recovery/assessment.json
```

The first baseline executed 35 tests and the second executed 22 container-backed
tests, all with zero failures/errors/skips. The observer executed three JUnit
methods, each writing 12 independently reset traces: 36 traces total. Test
methods and scenario repetitions have distinct denominators; the evaluation
result concerns 36 traces, not 36 JUnit methods. The final evaluator prints
`{"pass": 36}` for trace/fixture agreement and writes a completeness control
that must read `undetermined` when an observation is removed from a trace copy.
`pass` here means the trace is complete and the observed decision matches the
predeclared fixture. It does **not** mean cross-channel funds availability is
safe or the bridge and core balances agree after every recovery branch.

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

See `REPORT.md` for the observed operational results and limits, and
`EVIDENCE-SUMMARY.md` for a plain-language citation. The source branch contains
the machine-readable traces under `evidence/raw/` and the evaluator output
under `evidence/`.
