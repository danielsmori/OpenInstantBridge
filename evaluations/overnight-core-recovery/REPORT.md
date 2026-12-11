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

Amounts and balances below are USD; raw traces use integer minor units. The
`trace` column names one of three fresh-account repetitions for each row.
`pass` is an evaluator verdict on trace completeness, expected router decision,
once-only synthetic core postings and rail attempt count. It is **not** a
system-safety verdict. Every displayed row has denominator 3/3 with no
decision variation across repetitions; all 36 traces were evaluable.

| Policy | Core state | Amount | Observed decision/reason | Ledger effect | Simulated rail attempts | Window after decision | Verdict | Trace |
|---|---|---:|---|---|---:|---|---|---|
| Shipped | online control | 300 + 250 | ACSC, ACSC | 1000 → 450 | 2 | closed | pass 3/3 | [`shipped-online_control-1`](evidence/raw/shipped-online_control-1.json) |
| Shipped | offline | 300 + 250 | RJCT TS01, RJCT TS01 | 1000 → 1000 | 0 | closed | pass 3/3 | [`shipped-offline_settled-1`](evidence/raw/shipped-offline_settled-1.json) |
| Uncapped | offline | 300 + 250 | ACSC, ACSC | 1000 → 450 | 2 | no cap window | pass 3/3 | [`uncapped-offline_settled-1`](evidence/raw/uncapped-offline_settled-1.json) |
| Capped at 500 | offline | 300 + 250 | ACSC, RJCT AM04 | 1000 → 700; second has no debit | 1 | open at 300 | pass 3/3 | [`capped-offline_settled-1`](evidence/raw/capped-offline_settled-1.json) |
| Shipped | core reachable, before poll | 250 probe | ACSC | cached 1000 → 750 | 1 total for outage + probe | closed | pass 3/3 | [`shipped-offline_settled-1`](evidence/raw/shipped-offline_settled-1.json) |
| Uncapped | core reachable, before poll | 250 probe | ACSC | cached 450 → 200 | 3 total | no cap window | pass 3/3 | [`uncapped-offline_settled-1`](evidence/raw/uncapped-offline_settled-1.json) |
| Capped at 500 | core reachable, before poll | 250 probe | RJCT AM04 | remains 700 | 1 total | open at 300 | pass 3/3 | [`capped-offline_settled-1`](evidence/raw/capped-offline_settled-1.json) |
| Capped at 500 | offline, lost confirmation | 300 + 250 | HTTP 503, RJCT AM04 | reserved 300; later bridge 1000 vs core 700 | 1 | open until second cycle, then closed | pass 3/3, balance gap | [`capped-offline_unknown-1`](evidence/raw/capped-offline_unknown-1.json) |
| Uncapped | offline, lost confirmation | 300 + 250 | HTTP 503, ACSC | later bridge 500 vs core 200 after probe and confirmation | 3 with probe | no cap window | pass 3/3, balance gap | [`uncapped-offline_unknown-1`](evidence/raw/uncapped-offline_unknown-1.json) |
| Shipped | offline, hidden other-channel 600 debit | 300 + 250 | RJCT TS01 twice | bridge 1000, core 400 until reconnection | 0 | closed | pass 3/3 | [`shipped-external_debit_hidden-1`](evidence/raw/shipped-external_debit_hidden-1.json) |
| Uncapped | offline, hidden other-channel 600 debit | 300 + 250 | ACSC twice | bridge 450, synthetic core −150 before probe | 2 | no cap window | pass 3/3; no funds guarantee | [`uncapped-external_debit_hidden-1`](evidence/raw/uncapped-external_debit_hidden-1.json) |
| Capped at 500 | offline, hidden other-channel 600 debit | 300 + 250 | ACSC, RJCT AM04 | bridge 700, core 100 before poll | 1 | open at 300 | pass 3/3; no funds guarantee | [`capped-external_debit_hidden-1`](evidence/raw/capped-external_debit_hidden-1.json) |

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
