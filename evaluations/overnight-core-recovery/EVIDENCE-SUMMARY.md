# OpenInstantBridge overnight core recovery: evidence summary

**December 11, 2026.** The OpenInstantBridge project ran a controlled,
synthetic evaluation of its outbound payment router during a simulated core
maintenance window and recovery. PostgreSQL, Redis and RabbitMQ ran as real
local containers; the banking core and payment rail were test doubles. No
bank account, live FedNow message, vendor environment or customer record was
involved.

The shipped setting declined two outage sends (USD 300 and USD 250) with TS01
and made zero rail attempts in all three repetitions of each relevant case.
An opt-in USD 500 aggregate cap allowed the first send, then declined the
second and a USD 250 probe after the core became reachable but before
reconciliation. The uncapped comparator allowed both outage sends. These
outcomes came through the actual middleware outbound router, not a separate
reference-payment endpoint. The predeclared fixture, 36 complete raw traces, separate verdicts and
evaluator assessment are in `fixture.json` and `evidence/`. Routing was expected
in 36/36, final balances agreed in 30/36 and differed in 6/36, and evidence was
complete in 36/36. All six differences were +USD 300.00 (bridge minus core) in
the capped and uncapped lost-confirmation repetitions.

The limit matters for a provider's decision. A separate synthetic USD 600
debit reached the core fixture during the outage but was invisible to the
bridge; the bridge could not establish available funds across channels. The
uncapped synthetic rail accepted payments that drove its deliberately
permissive core fixture below zero. In another branch, a lost confirmation
left a USD 300 gap between the core and bridge balances after later
confirmation, even when automatic pending work cleared. The observer records
that result in `capped-offline_unknown-1` and
`uncapped-offline_unknown-1`; it is a reason to investigate recovery logic,
not a statement about a real institution's loss.

**Candidate filing sentence:** “On December 11, 2026, the OpenInstantBridge
project evaluated its middleware outbound router and automatic core-recovery
path across 36 synthetic, container-backed traces; the shipped policy rejected
outage sends (`evidence/raw/shipped-offline_settled-1.json`), an opt-in USD 500
cap stopped a second send and pre-reconciliation probe
(`evidence/raw/capped-offline_settled-1.json`), and later confirmation of an
unknown outcome exposed a USD 300 core/bridge balance gap
(`evidence/raw/capped-offline_unknown-1.json`).”

This is local project evidence. Institution-controlled validation would need
an authorized test core, bank-supplied account balances and other-channel
events, a real rail outcome/status mechanism, and reconciliation review. It
does not establish production operation, third-party adoption, bank savings
or nationwide impact. Daniel controls any petition editing or public deposit.
