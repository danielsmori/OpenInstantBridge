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

The updated evaluator separates the results: 36/36 expected routing decisions,
30/36 agreeing final balances, 6/36 complete observed balance mismatches, and
36/36 complete evidence sets. The six capped and uncapped lost-confirmation
runs each have a USD +300.00 signed bridge-minus-core difference. The
completeness control removed one rail-attempt observation from an in-memory
copy and returned `undetermined` routing with incomplete evidence; the
original trace remained unchanged. The public-checkout reproduction procedure
and tested PR commit are recorded in the PR description.

The verifier now requires scenario-specific recovery observations in fixture
order and reads final balances only from the named terminal observation. A
regression copy of `capped-offline_unknown-1` with `second_auto_recovery`
removed retains earlier balances but exits nonzero with incomplete final-balance
evidence and an `undetermined` balance verdict. Seven evaluator tests pass,
including an out-of-order recovery control. Both the original committed traces
and the previously generated public-checkout traces were rescored unchanged:
each dataset still has 36 expected routing outcomes, 30 agreeing balances,
six +USD 300.00 bridge-minus-core lost-confirmation mismatches, and 36 complete
evidence sets. The original raw trace files were not edited.
