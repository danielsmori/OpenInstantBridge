package io.openfednow.shadowledger;

import com.fasterxml.jackson.databind.ObjectMapper;
import io.openfednow.acl.core.CoreBankingAdapter;
import io.openfednow.gateway.FedNowClient;
import io.openfednow.gateway.MessageRouter;
import io.openfednow.infrastructure.AbstractInfrastructureIntegrationTest;
import io.openfednow.iso20022.Pacs002Message;
import io.openfednow.iso20022.Pacs008Message;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;

import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.reset;
import static org.mockito.Mockito.when;

/**
 * Evidence observer for the actual outbound router and automatic recovery path.
 * It writes traces; the separate evaluator judges them against the predeclared
 * fixture. These mocks are explicitly synthetic core and rail interfaces.
 */
abstract class OvernightRecoveryObserver extends AbstractInfrastructureIntegrationTest {
    @Autowired private MessageRouter router;
    @Autowired private AvailabilityBridge bridge;
    @Autowired private ShadowLedger ledger;
    @Autowired private ReconciliationPendingMarker pending;
    @Autowired private StringRedisTemplate redis;
    @Autowired private JdbcTemplate jdbc;
    @Autowired private ObjectMapper mapper;
    @MockBean private CoreBankingAdapter core;
    @MockBean private FedNowClient rail;

    abstract String policy();

    @Test
    void observeThreeFreshRunsOfEachCase() throws Exception {
        Path output = Path.of("target", "overnight-core-recovery", "raw");
        Files.createDirectories(output);
        for (String scenario : List.of("online_control", "offline_settled", "offline_unknown", "external_debit_hidden")) {
            for (int repetition = 1; repetition <= 3; repetition++) {
                String run = policy() + "-" + scenario + "-" + repetition;
                Map<String, Object> trace = observe(run, scenario);
                mapper.writerWithDefaultPrettyPrinter().writeValue(output.resolve(run + ".json").toFile(), trace);
            }
        }
    }

    private Map<String, Object> observe(String run, String scenario) throws Exception {
        clearState();
        reset(core, rail);
        String account = "EVAL-" + policy().charAt(0) + scenario.charAt(0)
                + run.charAt(run.length() - 1);
        AtomicBoolean online = new AtomicBoolean(true);
        AtomicLong coreMinor = new AtomicLong(100000);
        AtomicInteger railAttempts = new AtomicInteger();
        List<String> postedIds = new ArrayList<>();
        when(core.isCoreSystemAvailable()).thenAnswer(inv -> online.get());
        when(core.getAvailableBalance(anyString()))
                .thenAnswer(inv -> BigDecimal.valueOf(coreMinor.get(), 2));
        when(rail.submitCreditTransfer(any())).thenAnswer(inv -> {
            Pacs008Message m = inv.getArgument(0);
            railAttempts.incrementAndGet();
            if (scenario.equals("offline_unknown") && m.getTransactionId().endsWith("-S1")) {
                throw new IllegalStateException("synthetic rail confirmation lost");
            }
            assertThat(postedIds).doesNotContain(m.getTransactionId());
            postedIds.add(m.getTransactionId());
            coreMinor.addAndGet(-m.getInterbankSettlementAmount().movePointRight(2).longValueExact());
            return Pacs002Message.builder()
                    .originalEndToEndId(m.getEndToEndId())
                    .originalTransactionId(m.getTransactionId())
                    .transactionStatus(Pacs002Message.TransactionStatus.ACSC)
                    .creationDateTime(OffsetDateTime.now()).build();
        });
        ledger.seedBalance(account, new BigDecimal("1000.00"));
        List<Map<String, Object>> steps = new ArrayList<>();
        steps.add(snapshot("seed", account, coreMinor, railAttempts));
        if (!scenario.equals("online_control")) {
            online.set(false);
            bridge.pollCoreAvailability();
            await(() -> pending.currentToken().isPresent());
            steps.add(snapshot("core_offline", account, coreMinor, railAttempts));
        }
        if (scenario.equals("external_debit_hidden")) {
            coreMinor.addAndGet(-60000);
            steps.add(snapshot("other_channel_debit_core_only", account, coreMinor, railAttempts));
        }
        ResponseEntity<Pacs002Message> first = router.routeOutbound(message(run, account, "S1", "300.00"));
        steps.add(decision("send_1", first, account, coreMinor, railAttempts));
        ResponseEntity<Pacs002Message> second = router.routeOutbound(message(run, account, "S2", "250.00"));
        steps.add(decision("send_2", second, account, coreMinor, railAttempts));
        if (!scenario.equals("online_control")) {
            online.set(true);
            steps.add(snapshot("core_reachable_before_poll", account, coreMinor, railAttempts));
            ResponseEntity<Pacs002Message> probe = router.routeOutbound(
                    message(run, account, "S3", "250.00"));
            steps.add(decision("recovery_probe", probe, account, coreMinor, railAttempts));
            bridge.pollCoreAvailability();
            await(() -> runCount() >= 1 && openRuns() == 0);
            // The trigger's marker decision follows the closed SQL run row.
            Thread.sleep(100);
            steps.add(snapshot("first_auto_recovery", account, coreMinor, railAttempts));
            if (scenario.equals("offline_unknown") && first.getStatusCode().value() == 503) {
                // Provider/rail investigation is a separate synthetic event.
                // Resolve as settled, posting the debit once to the core fixture.
                String transactionId = "TXN-" + account + "-S1";
                assertThat(postedIds).doesNotContain(transactionId);
                postedIds.add(transactionId);
                coreMinor.addAndGet(-30000);
                jdbc.update("UPDATE saga_state SET state = 'COMPLETED' WHERE transaction_id = ?", transactionId);
                steps.add(snapshot("external_confirmation_of_unknown", account, coreMinor, railAttempts));
                Thread.sleep(1100); // configured automatic retry backoff is one second
                bridge.pollCoreAvailability();
                if (pending.currentToken().isPresent()) {
                    await(() -> runCount() >= 2 && openRuns() == 0);
                }
                Thread.sleep(100);
                steps.add(snapshot(runCount() >= 2 ? "second_auto_recovery" : "second_poll_no_cycle",
                        account, coreMinor, railAttempts));
            }
        }
        Map<String, Object> trace = new LinkedHashMap<>();
        trace.put("schema", "overnight-core-recovery-trace-v1");
        trace.put("run_id", run);
        trace.put("policy", policy());
        trace.put("case", scenario);
        trace.put("currency", "USD");
        trace.put("sources", Map.of("bridge", "running Java service", "core", "synthetic mock with separate balance", "rail", "synthetic mock", "infrastructure", "PostgreSQL Redis RabbitMQ containers"));
        trace.put("account_id", account);
        trace.put("posted_once_transaction_ids", postedIds);
        trace.put("steps", steps);
        return trace;
    }

    private Map<String, Object> decision(String name, ResponseEntity<Pacs002Message> response,
                                         String account, AtomicLong coreMinor, AtomicInteger attempts) {
        Map<String, Object> row = snapshot(name, account, coreMinor, attempts);
        row.put("http_status", response.getStatusCode().value());
        row.put("payment_status", response.getBody() == null ? null : response.getBody().getTransactionStatus().name());
        row.put("reason", response.getBody() == null ? null : response.getBody().getRejectReasonCode());
        row.put("record_type", "bridge-observed");
        return row;
    }

    private Map<String, Object> snapshot(String name, String account, AtomicLong coreMinor, AtomicInteger attempts) {
        Map<String, Object> row = new LinkedHashMap<>();
        row.put("sequence", name);
        row.put("record_type", "bridge-observed + simulated-core + simulated-rail");
        row.put("observed_at", OffsetDateTime.now().toString());
        row.put("core_available_minor", coreMinor.get());
        row.put("bridge_available_minor", ledger.getAvailableBalance(account).movePointRight(2).longValueExact());
        BridgeAggregateView view = ledger.getAggregateView(account);
        row.put("window_open", view != null);
        row.put("aggregate_counted_minor", view == null ? 0 : view.totalCounted().movePointRight(2).longValueExact());
        row.put("pending", pending.currentToken().isPresent());
        row.put("rail_attempts", attempts.get());
        row.put("debit_rows", count("SELECT COUNT(*) FROM shadow_ledger_transaction_log WHERE account_id = ? AND transaction_type = 'DEBIT'", account));
        row.put("unconfirmed_rows", count("SELECT COUNT(*) FROM shadow_ledger_transaction_log WHERE account_id = ? AND core_confirmed = FALSE", account));
        row.put("ledger_rows", jdbc.queryForList(
                "SELECT id, transaction_id, transaction_type, amount, balance_before, balance_after, core_confirmed "
                        + "FROM shadow_ledger_transaction_log WHERE account_id = ? ORDER BY id", account));
        row.put("saga_rows", jdbc.queryForList(
                "SELECT transaction_id, end_to_end_id, state FROM saga_state "
                        + "WHERE transaction_id LIKE ? ORDER BY transaction_id", "TXN-" + account + "%"));
        row.put("reconciliation_run_ids", jdbc.queryForList("SELECT id FROM reconciliation_run ORDER BY id", Long.class));
        row.put("reconciliation_runs", jdbc.queryForList(
                "SELECT id, triggered_by, successful, discrepancies_detected, summary "
                        + "FROM reconciliation_run ORDER BY id"));
        return row;
    }

    private Pacs008Message message(String run, String account, String suffix, String amount) {
        String id = account + "-" + suffix;
        return Pacs008Message.builder().messageId("MSG-" + id).endToEndId("E2E-" + id)
                .transactionId("TXN-" + id).interbankSettlementAmount(new BigDecimal(amount))
                .interbankSettlementCurrency("USD").debtorAccountNumber(account)
                .creditorAccountNumber("EVAL-CREDITOR").debtorAgentRoutingNumber("021000021")
                .creditorAgentRoutingNumber("021000089").debtorName("Synthetic Debtor")
                .creditorName("Synthetic Creditor").numberOfTransactions(1)
                .creationDateTime(OffsetDateTime.now()).build();
    }

    private void clearState() {
        for (String pattern : List.of("balance:*", "balance:version:*", "idempotency:*", "bridge:aggregate:*")) {
            Set<String> keys = redis.keys(pattern);
            if (keys != null && !keys.isEmpty()) redis.delete(keys);
        }
        redis.delete("reconciliation:pending");
        jdbc.update("DELETE FROM shadow_ledger_transaction_log");
        jdbc.update("DELETE FROM saga_state");
        jdbc.update("DELETE FROM idempotency_keys");
        jdbc.update("DELETE FROM reconciliation_run");
    }

    private int count(String sql, String account) {
        return jdbc.queryForObject(sql, Integer.class, account);
    }

    private int runCount() {
        return jdbc.queryForObject("SELECT COUNT(*) FROM reconciliation_run", Integer.class);
    }

    private int openRuns() {
        return jdbc.queryForObject("SELECT COUNT(*) FROM reconciliation_run WHERE completed_at IS NULL", Integer.class);
    }

    private void await(java.util.function.BooleanSupplier condition) throws InterruptedException {
        long until = System.nanoTime() + java.util.concurrent.TimeUnit.SECONDS.toNanos(15);
        while (System.nanoTime() < until) {
            if (condition.getAsBoolean()) return;
            Thread.sleep(50);
        }
        throw new AssertionError("observer timed out waiting for the automatic path");
    }
}
