#!/bin/sh
# Run in a clean, pinned public checkout; see README.md for the checkout command.
set -eu
repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$repo_root"
output=target/overnight-core-recovery-reproduction
mkdir -p "$output"

mvn -B test -Dtest=MessageRouterBridgeSendsGuardTest,MessageRouterAggregateCapTest,BridgeModeAggregateCapTest,ReconciliationAggregateWindowTest -DfailIfNoTests=false -Dgroups= -DexcludedGroups= > "$output/baseline-unit.log" 2>&1
mvn -B test -Dtest=AutomaticReconciliationIntegrationTest,ReconciliationLostUpdateIntegrationTest,ReconciliationQueryIntegrationTest -Dgroups=integration -DexcludedGroups= > "$output/baseline-integration.log" 2>&1
python3 -m unittest discover -s evaluations/overnight-core-recovery -p 'test_*.py' > "$output/evaluator-tests.log" 2>&1
mvn -B test -Dtest=OvernightShippedPolicyTest,OvernightUncappedPolicyTest,OvernightCappedPolicyTest -Dgroups=integration -DexcludedGroups= > "$output/observer.log" 2>&1
# Verify the preserved before evidence and the freshly observed after run
# against their separate, predeclared expectations.
python3 evaluations/overnight-core-recovery/evaluate.py evaluations/overnight-core-recovery/fixture.json evaluations/overnight-core-recovery/evidence/raw "$output/before-assessment.json"
python3 evaluations/overnight-core-recovery/evaluate.py evaluations/overnight-core-recovery/after-fixture.json target/overnight-core-recovery/raw "$output/after-assessment.json"
python3 evaluations/overnight-core-recovery/compare.py evaluations/overnight-core-recovery/evidence/raw target/overnight-core-recovery/raw "$output/BEFORE-AFTER.md"
echo "Reproduction complete: $output/before-assessment.json, $output/after-assessment.json, and $output/BEFORE-AFTER.md"
