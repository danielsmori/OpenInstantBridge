#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
  echo "usage: ./reproduce.sh EXISTING_REPO_PATH EMPTY_OUTPUT_DIRECTORY" >&2
  exit 2
fi

source_repo=$1
output_dir=$2
base=f97d218b028879a9a11bb9eb31ca22b9ae6219f6
bundle_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$output_dir"
git clone --quiet --no-hardlinks "$source_repo" "$output_dir/checkout"
git -C "$output_dir/checkout" checkout --quiet "$base"
git -C "$output_dir/checkout" apply "$bundle_dir/observer.patch"
cd "$output_dir/checkout"
mvn -B test -Dtest=MessageRouterBridgeSendsGuardTest,MessageRouterAggregateCapTest,BridgeModeAggregateCapTest,ReconciliationAggregateWindowTest -DfailIfNoTests=false -Dgroups= -DexcludedGroups= > "$output_dir/baseline-unit.log" 2>&1
mvn -B test -Dtest=AutomaticReconciliationIntegrationTest,ReconciliationLostUpdateIntegrationTest,ReconciliationQueryIntegrationTest -Dgroups=integration -DexcludedGroups= > "$output_dir/baseline-integration.log" 2>&1
mvn -B test -Dtest=OvernightShippedPolicyTest,OvernightUncappedPolicyTest,OvernightCappedPolicyTest -Dgroups=integration -DexcludedGroups= > "$output_dir/observer.log" 2>&1
python3 evaluations/overnight-core-recovery/evaluate.py evaluations/overnight-core-recovery/fixture.json target/overnight-core-recovery/raw "$output_dir/assessment.json"
echo "reproduction complete: $output_dir/assessment.json"
