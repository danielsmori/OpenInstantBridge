# Provider-facing report: overnight core recovery

**Practical decision (December 11, 2026).** In this synthetic evaluation, the
shipped OpenInstantBridge policy refused both outage sends and made no rail
submission. Enabling outage sends allowed two distinct instructions through
when no aggregate cap was set; a USD 500 per-account cap allowed the USD 300
instruction and declined the USD 250 instruction and a later USD 250 recovery
probe. The cap bounded only activity it counted. Neither the cap nor the
shipped guard established cross-channel funds availability: the bridge had no
feed for an unrelated core-side debit, and the shipped policy resumed an online
send before the automatic reconciliation poll. An unknown rail outcome also
left a USD 300 core/bridge balance gap after later synthetic confirmation,
even where the automatic marker cleared. A provider should keep outage sends
disabled pending institution-controlled balance and outcome-recovery testing.

The base is `f97d218b028879a9a11bb9eb31ca22b9ae6219f6`, the December 10
`main` cited by the handoff. This branch adds an observer and evidence; it
does not change production routing. Existing tests already pin the guard,
aggregate debit and automatic marker behavior. The incremental observations
here are the common event history across all three policies, the separate
core-side debit, the before-poll probe, and the post-confirmation balance
comparison.

## Comparison

The [per-trace result table](evidence/TRACE-RESULTS.md) reports routing,
final-balance agreement, and evidence completeness **separately for all
36 runs**, with both USD balances and the signed bridge-minus-core
difference. The table below groups identical three-repetition results;
each linked trace is the first repetition. All 36 routing decisions
matched the predeclared fixture; 30 final balances agreed and six
complete lost-confirmation traces had the bridge USD 300.00 above the
synthetic core. The verifier reads each final balance from the terminal
observation named by that scenario's ordered fixture. A complete mismatch is a
valid experimental result.

| Policy / case | Observed decisions | Final bridge | Final synthetic core | Bridge minus core | Routing | Balance | Evidence | Example trace |
|---|---|---:|---:|---:|---|---|---|---|
| shipped / online_control | ACSC, ACSC | $450.00 | $450.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [shipped-online_control-1](evidence/raw/shipped-online_control-1.json) |
| shipped / offline_settled | RJCT:TS01, RJCT:TS01, ACSC | $750.00 | $750.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [shipped-offline_settled-1](evidence/raw/shipped-offline_settled-1.json) |
| shipped / offline_unknown | RJCT:TS01, RJCT:TS01, ACSC | $750.00 | $750.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [shipped-offline_unknown-1](evidence/raw/shipped-offline_unknown-1.json) |
| shipped / external_debit_hidden | RJCT:TS01, RJCT:TS01, ACSC | $150.00 | $150.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [shipped-external_debit_hidden-1](evidence/raw/shipped-external_debit_hidden-1.json) |
| uncapped / online_control | ACSC, ACSC | $450.00 | $450.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [uncapped-online_control-1](evidence/raw/uncapped-online_control-1.json) |
| uncapped / offline_settled | ACSC, ACSC, ACSC | $200.00 | $200.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [uncapped-offline_settled-1](evidence/raw/uncapped-offline_settled-1.json) |
| uncapped / offline_unknown | HTTP:503, ACSC, ACSC | $500.00 | $200.00 | +$300.00 USD | expected 3/3 | mismatch 3/3 | complete 3/3 | [uncapped-offline_unknown-1](evidence/raw/uncapped-offline_unknown-1.json) |
| uncapped / external_debit_hidden | ACSC, ACSC, ACSC | -$400.00 | -$400.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [uncapped-external_debit_hidden-1](evidence/raw/uncapped-external_debit_hidden-1.json) |
| capped / online_control | ACSC, ACSC | $450.00 | $450.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [capped-online_control-1](evidence/raw/capped-online_control-1.json) |
| capped / offline_settled | ACSC, RJCT:AM04, RJCT:AM04 | $700.00 | $700.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [capped-offline_settled-1](evidence/raw/capped-offline_settled-1.json) |
| capped / offline_unknown | HTTP:503, RJCT:AM04, RJCT:AM04 | $1,000.00 | $700.00 | +$300.00 USD | expected 3/3 | mismatch 3/3 | complete 3/3 | [capped-offline_unknown-1](evidence/raw/capped-offline_unknown-1.json) |
| capped / external_debit_hidden | ACSC, RJCT:AM04, RJCT:AM04 | $100.00 | $100.00 | +$0.00 USD | expected 3/3 | agree 3/3 | complete 3/3 | [capped-external_debit_hidden-1](evidence/raw/capped-external_debit_hidden-1.json) |

The balance comparison is based on final snapshots. The simulated
rail and core are deliberately permissive test doubles; a balance
mismatch or negative synthetic balance does not assert a real bank
would post those payments. The evaluator also checks once-only core
posting IDs, arithmetic and rail attempt counts.

## Annotated timeline

[`capped-offline_unknown-1`](evidence/raw/capped-offline_unknown-1.json) is the
most revealing recovery trace. Values are USD 1000.00 initially; all source
records are in the JSON.

1. `seed` and `core_offline`: the bridge and synthetic core both show 1000.00;
   the automatic pending marker is set by the ordinary availability poll.
2. `send_1`: the router debits 300.00, opens a 300.00 aggregate window, calls
   the synthetic rail once, and gets a simulated lost confirmation. It answers
   HTTP 503; the saga is `OUTCOME_UNKNOWN`. The core fixture has not posted
   this instruction yet, so its balance remains 1000.00.
3. `send_2` and `recovery_probe`: both 250.00 requests receive AM04 without a
   new debit or rail call. The latter occurs after the core is reachable but
   before the automatic poll; the 300.00 window still constrains it.
4. `first_auto_recovery`: scheduled reconciliation run 22 records a discrepancy
   and corrects the bridge balance to the then-known core 1000.00, while the
   unknown instruction keeps the window and pending marker open.
5. `external_confirmation_of_unknown`: the synthetic investigation posts the
   original 300.00 once and changes its saga to `COMPLETED`; core becomes
   700.00. This is an explicit fixture event, not an actual rail status query.
6. `second_auto_recovery`: scheduled run 23 closes the window and marker but
   finds no remaining unconfirmed account row. It does not reread the now
   700.00 core balance. The bridge still says 1000.00. This is an observed
   recovery gap, not proof of any production bank balance.

The uncapped variant has an even shorter path: in
[`uncapped-offline_unknown-1`](evidence/raw/uncapped-offline_unknown-1.json),
the first run corrects the bridge to the core's then-known 500.00 and clears
pending. After the first instruction is externally confirmed, the core is
200.00, while the bridge remains 500.00; the next poll creates no second run.

## Interpretation and limits

The strongest positive result is the cap's one-attempt, no-side-effect AM04
boundary for the second outage instruction and the before-poll probe, with the
first instruction counted at 300.00. The strongest negative result is that
unknown-outcome confirmation can leave the bridge 300.00 above the synthetic
core after recovery. In the hidden external-debit case, the uncapped synthetic
rail accepts instructions despite the synthetic core reaching −150.00 before
the probe and −400.00 afterward. That rail behavior is a deliberately
permissive test double; it does not claim a real FedNow or bank core would
allow an overdraft. The exercise demonstrates that this middleware did not
have the other-channel debit at decision time. A visible other-channel feed
was not available in the repository interface, so that comparison remains
unrun rather than inferred.

All three policies use a real Java service and container-backed PostgreSQL,
Redis, and RabbitMQ. Core availability, core balance, rail settlement and the
later unknown-outcome confirmation are synthetic. There was no vendor-hosted
core, bank-controlled data, production transaction or live rail. The observer
does not establish operational savings, institution adoption, or nationwide
effects. A second institution can replay the decision table with its own
test core and supply independent account-available balance snapshots,
other-channel debit events, durable rail status for unknown submissions,
reconciliation run IDs and permitted-send decisions. It must test whether the
core's posting and reservation APIs prevent double charges and stale
authorization before permitting downtime sends or treating a closed marker as
a funds-availability assurance.

The evaluator's completeness control removed the second send's rail-attempt
observation from a copy of a finished trace. The result was `undetermined`;
the source trace was preserved. Fixture/dependency details and exact commands
are in [`README.md`](README.md), raw traces in `evidence/raw/`, and the
machine-readable verdicts in [`assessment.json`](evidence/assessment.json).
