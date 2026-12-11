# Build and run record — December 11, 2026

Base source revision: `f97d218b028879a9a11bb9eb31ca22b9ae6219f6`.
Observer revision: see the commit containing this file. All commands ran in an
isolated worktree on macOS arm64 with Maven 3.9.16 (its Java 27 runtime),
Python 3.15.2, Docker Engine 29.7.2. Maven used the repository `pom.xml`;
container image tags are documented in the evaluation README.

| Step | Command class/inputs | Exit | Executed | Failed | Skipped |
|---|---|---:|---:|---:|---:|
| Existing policy/reconciliation baseline | `mvn -B test -Dtest=MessageRouterBridgeSendsGuardTest,MessageRouterAggregateCapTest,BridgeModeAggregateCapTest,ReconciliationAggregateWindowTest -DfailIfNoTests=false -Dgroups= -DexcludedGroups=` | 0 | 35 | 0 | 0 |
| Existing infrastructure baseline | `mvn -B test -Dtest=AutomaticReconciliationIntegrationTest,ReconciliationLostUpdateIntegrationTest,ReconciliationQueryIntegrationTest -Dgroups=integration -DexcludedGroups=` | 0 | 22 | 0 | 0 |
| Final observer, three Spring contexts | `mvn -B test -Dtest=OvernightShippedPolicyTest,OvernightUncappedPolicyTest,OvernightCappedPolicyTest -Dgroups=integration -DexcludedGroups=` | 0 | 3 JUnit methods / 36 traces | 0 | 0 |
| Trace evaluator and completeness control | `python3 evaluations/overnight-core-recovery/evaluate.py evaluations/overnight-core-recovery/fixture.json target/overnight-core-recovery/raw target/overnight-core-recovery/assessment.json` | 0 | 36 traces | 0 decision mismatches | 0 missing |

The first observer attempt exited 1: the fixture used account/payment IDs over
the database's 35-character bound, and it incorrectly assumed the uncapped
unknown-outcome branch must schedule a second automatic cycle. The next attempt
exited 1 at test compilation because the observer referenced
`BridgeAggregateView` as a nested class instead of its top-level class. Both
were observer errors. The initial failure logs were retained outside the
committed evidence under `target/overnight-baseline/`; the final source uses
short synthetic IDs and records the absence of a second cycle. No production
code was changed. Intermediate successful runs preceded the final
before-reconciliation probe; only the final 36 traces are in `evidence/raw/`.

The final evaluator result is 36 `pass` trace/fixture verdicts. The evaluator's
completeness control removed one rail-attempt observation from an in-memory
copy of a trace and returned `undetermined`; the original trace remained
unchanged. A `pass` does not imply balance safety: the report calls out
negative and stale-balance observations separately.
