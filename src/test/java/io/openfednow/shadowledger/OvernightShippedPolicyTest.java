package io.openfednow.shadowledger;

import org.springframework.test.context.TestPropertySource;

@TestPropertySource(properties = {
        "openfednow.bridge-mode.allow-sends=false",
        "openfednow.bridge-mode.max-aggregate-send-amount=",
        "openfednow.reconciliation.auto-on-core-recovery=true",
        "openfednow.shadow-ledger.reconciliation-poll-interval-seconds=3600",
        "openfednow.reconciliation.auto-retry-backoff-initial-seconds=1",
        "openfednow.reconciliation.auto-retry-backoff-max-seconds=1"
})
class OvernightShippedPolicyTest extends OvernightRecoveryObserver {
    @Override String policy() { return "shipped"; }
}
