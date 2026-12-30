# UK Faster Payments resilience lab · v1.4.1

An opt-in offline exercise for a PSP reconciling sponsor records with its customer ledger. No network, credentials, service startup, routing, real payments or customer data. Use fictional data only. Python 3.10+ standard library, run inside this checkout. The comparison imports the existing cross-channel evaluator read-only.

[Five-minute review](REVIEWER_GUIDE.md) · [Offline demo](demo.html) · [Architecture](ARCHITECTURE.md) · [Recovery comparison](STUDY.md) · [Release build](RELEASE.md)

## Reproduce

From the repository root run

```sh
cd uk
python3 -B -m unittest
python3 -B fps.py benchmark | cmp - report.json
python3 -B fps.py simulate 1 --griffin | python3 -B fps.py check /dev/stdin
python3 -B fps.py simulate 3 | python3 -B fps.py check /dev/stdin
```

Use cases 1–23. Without a pipe, save simulate stdout to a new local JSON file and pass its path to check. Check emits raw and normalized events plus a timeline at every observation and cutoff. Inspect UK01 at seconds 5, 7 and 8. Cash returns first, the customer receives one credit, then status changes without a second credit. The tool reads postings and never generates corrective entries. Errors in supported input validation produce a nonzero exit. A financial finding is a successful analysis, so inspect verdicts.

For a blind review, freeze this version and have a reviewer independently prepare a fictional export and separate truth file. Run `python3 -B fps.py check unseen.json` before revealing truth, then `python3 -B fps.py check unseen.json --truth expected.json`. Supply one value from [truth.json](truth.json), for example `[5, {"i1":["excess_credit",0,10000]}]`. The first number is the first observable signal in simulated seconds. For each intended instruction give its expected verdict, signed customer debit error and signed customer credit error in pence. Positive means excess, negative means short, null means unverifiable. An optional fourth item maps each cash entry ID to its signed allocation error in pence, as in UK16–21. Only scoring reads these labels. Each authorised £100 instruction permits one £100 debit when executed and customer credits equal to the total linked cash returned, capped at £100. UK05 expects no money movement observed at the cutoff. No independent reviewer case was supplied.

## Input contract

Use simulate output as a template. One JSON object represents one synthetic account and clock. Instructions map independently authorised IDs to positive integer GBP pence. Complete has boolean cash and ledger coverage through cutoff. An unavailable feed is false even when its rows are empty. Events have these fields.

| Fields | Meaning |
|---|---|
| source, state | client timeout or 410, lookup/status processing, accepted, delivered or returned, cash/ledger debit or credit, scheme qualified, receiver posted |
| observed, occurred | Integer seconds since local start, occurrence ≤ observation ≤ cutoff. Use distinct occurrence times for successive status changes. |
| instruction, attempt, channel, payment | Trusted local register and attempt join, app or support, stable provider resource ID. An inbound cash credit uses its own payment ID and null instruction and attempt. Never infer intent from equal amounts. |
| scheme, original | Exact outbound scheme identifier and return's original identifier. Use null when unavailable. Preserve padding. |
| event, entry | Source-scoped delivery identity and durable posting identity. Use null entry for nonfinancial observations. Replays keep event ID and occurrence. Distinct notifications for one posting keep entry ID. Conflicting reuse is rejected. |
| currency, pence | GBP and positive integer magnitude. State carries direction. Nonfinancial events carry the referenced payment amount. |

The adapter expects trusted synthetic joins and one full outbound debit per instruction. UK13–21 are synthetic accounting policies, with no claim that a provider supports partial returns. Give each distinct posting its own entry ID. Link each inbound cash leg to the original outbound scheme reference and each customer credit to the authorised instruction. Replays of a posting count once.

A matched return below principal is partially_restored. The unreturned principal remains debited. A matched full refund is restored regardless of posting count. A customer shortfall is pending until cutoff, then missing_credit. An overpayment is excess_credit. Linked cash beyond principal is cash_mismatch even if the ledger mirrors it. The evaluator checks both cumulative totals and individual return legs.

### Refund allocations

In both formats, set refund_leg on each customer ledger credit to the durable entry ID of the corresponding inbound cash credit. This is a local accounting join. It differs from original, which links the cash credit to the outbound payment. Multiple distinct customer entries may share a leg. A replay cannot change that assignment. When exactly one linked return exists, a missing reference defaults to that sole leg for compatibility. This assumption is reevaluated as events arrive.

Run `python3 -B fps.py simulate 16 | python3 -B fps.py check /dev/stdin`. Under detail → i1 → legs, compare cash, ledger, contributing entries and error (ledger minus cash). At cutoff, balanced instruction totals with unequal legs produce allocation_mismatch. At cutoff the fallback preserves explicit references and subtracts assigned amounts from each cash leg. For multiple legs it requires complete, linked evidence and a reconciled outbound debit. Each missing posting must fit wholly into one leg. For multiple legs a unique arithmetic fit is only a candidate in inferred_entries. Unconfirmed entries remain in unassigned_entries, contribute nothing to verified leg totals and leave allocation_unknown at cutoff. Aggregate ledger totals still include them. Explicit invalid references, zero or multiple solutions, or exhaustion of the search budget (64 missing entries maximum, 10,000 candidate checks) leave balanced totals allocation_unknown. See unassigned_entries for the affected postings. Unverified leg errors are null. Prior to cutoff these differences remain pending. Aggregate financial findings take precedence. Gross leg totals overlap the instruction totals and must be read separately.

### Optional posting register

Supply an independent local posting journal as a top-level array in any export format. For example, adding this field to UK18 corroborates the missing second assignment.

```json
"allocation_register": [{"entry":"x7","cash_entry":"x6","observed":19}]
```

Use ledger credit IDs, inbound cash entry IDs and simulated observation seconds. Links apply only after observation and within the same instruction. Repeated evidence is idempotent. Conflicting or nonexistent cash links cannot override explicit references. See register_links for observed references. The tool cannot authenticate the journal. Never populate it by fitting amounts. If the journal is unavailable, omit it.

The evaluator relies on trusted source IDs. It cannot authenticate a register, verify feed completeness, resolve contradictory authorities or infer missing identifiers. One ambiguous inbound credit conservatively blocks restoration attribution across the account. The account object reports unmatched pence once. Each instruction lists simultaneous findings, including linkage uncertainty alongside proven duplicates. Receiver proof requires a single distinct full posting matching the debit’s scheme, resource, channel and attempt. Partial or contradictory receipts cannot establish availability. Missing statement totals are observed subtotals only. Customer delta is relative to opening balance. Errors are evaluated at cutoff against authorised posted principal and linked cash. Review gross errors alongside the primary verdict when faults overlap.

### Starling account feed extract

Use `python3 -B fps.py simulate 16 --starling`. The [Starling AISP feed documentation](https://developer.starlingbank.com/docs/aisp) describes single-item identification, unsigned amounts, separate direction and cleared status. This synthetic joined export maps feedItemUid to the posting entry, amount.currency and amount.minorUnits to GBP pence, direction IN or OUT to credit or debit, and accepts only SETTLED. Reject pending rows before reconciliation. These are four mapped field groups. The fixture uses short local identifiers and a simplified amount object. Provider integration time was not measured.

Only the cash rows change. Local records must supply payment, original reference, scheme, authorisation, timing, channel and completeness. An incoming feed item alone proves neither an FPS return nor its attribution. This adapter assumes a preselected synthetic feed. No provider response or end-to-end portability has been validated.

### Griffin extract

The Griffin format is a flattened local join, not a webhook decoder. Mapping effort for one profile comprises five provider field groups plus the local fields above. No external implementation time was measured. For cash, lookup and status rows map payment-url to its last component, unique-scheme-identifier to scheme, original-unique-scheme-identifier to original, payment-amount currency and two-decimal value to GBP pence, and submission-status or joined cash direction to state. Lookup delivered is summarized as accepted in UK05. Raw values remain visible. Local instrumentation supplies timeout, 410, timing, identities, statement coverage, ledger and receiver evidence. Neither 410 nor delivered proves beneficiary availability. The scheme and receiver fixtures are independent of Griffin. All profiles use the same independent ledger.

Public references checked 28 December 2026

- [Griffin sending payments, retry guidance](https://docs.griffin.com/docs/guides/sending-payments/) distinguishes retrying a submission on one resource from creating a new payment. After 410, consult the submissions list. UK05 simulates the result locally.
- [Griffin FPS, returned payments and reconciling failures and returns](https://docs.griffin.com/docs/guides/send-an-fps-payment/) describes best-effort original identifiers and out-of-order credits. This pack models inbound returns only. Same-resource failed-payment reversals require separate handling.
- [Pay.UK FPS Principles v11, page 18](https://www.wearepay.uk/wp-content/uploads/2026/02/Pay.UK-Faster-Payments-System-Principles-v-11-Jan-2026.pdf#page=18) separates qualified acceptance from beneficiary availability. Only explicit receiver posting establishes availability here. The 20-second cutoff is an experiment setting.

## Results

[Machine-readable report](report.json) includes expected values, observed gross movements, evidence IDs, errors, model verdicts, counts and simulated seconds. Each row counts once across formats. The last column measures elapsed time from the specified signal to the first stable matching UK label. For controls the signal is the comparison event. A missing match has null latency. The clock measures evidence arrival, not runtime or actual service recovery.

| Case | Provider handler | Existing financial label | UK finding | Seconds |
|---|---|---|---|---:|
| 01 Early credit | return observed | paid once | restored | 2 |
| 02 Replay | return observed | paid once | restored | 2 |
| 03 Extra restoration | return observed | paid once | £100 excess credit | 4 |
| 04 Missing reference | unlinked | paid once | unlinked, two candidates | 0 |
| 05 Timeout and retry | accepted | pending | accepted on lookup | 5 |
| 06 Two channels | paid once per resource | duplicate debit | £100 excess debit | 0 |
| 07 Equal authorisations | paid once each | paid once each | paid once each | 1 |
| 08 Qualified | availability unknown | paid once | availability unknown | 0 |
| 09 Receiver evidence | available | paid once | available | 14 |
| 10 Stale processing | paid once | paid once | paid once | 0 |
| 11 Missing statement | return observed | pending | incomplete | 0 |
| 12 No restoration | return observed | paid once | £100 short at cutoff | 15 |
| 13 Partial return | return observed | paid once | £37.50 restored, £62.50 still debited | 2 |
| 14 Split ledger | return observed | paid once | two £50 credits restore £100 | 4 |
| 15 Split cash and ledger | return observed | paid once | £40 then £60 restore £100 | 6 |
| 16 Offsetting allocations | return observed | paid once | £40/£60 cash allocated £30/£70 | 15 |
| 17 Split second leg | return observed | paid once | £20 and £40 correctly cover £60 | 7 |
| 18 Missing leg reference | return observed | paid once | £60 candidate remains unverified | 15 |
| 19 Equal legs | return observed | paid once | two assignments, unknown | 15 |
| 20 Unique split | return observed | paid once | unique fit, allocation unknown | 15 |
| 21 Ambiguous split | return observed | paid once | £40 or £30 plus £10 can cover £40, unknown | 15 |
| 22 Duplicate plus unmatched cash | unlinked | duplicate debit | duplicate debit and unresolved attribution | 0 |
| 23 One penny receiver proof | available | paid once | availability unknown | 0 |

All three receive identical normalized prefixes. The provider comparator is a local resource-level example with event and posting deduplication, lookup, original-reference matching and receiver updates. It cannot verify the customer's ledger. The existing evaluator receives app/support as A/B, outbound cash as settlement and provider post from one observation, and ledger credits as corrections. These two outbound roles have no independent corroboration. Its v1 financial label has no inbound return or receiver dimension. Pending maps from unresolved and duplicate debit from duplicate settlement. Its retry policy and synthetic balance are outside this comparison.

Exact whole-case label matches were 6/23, 4/23 and 23/23 respectively. These measure coverage of this deliberately UK-specific vocabulary. A correct outbound result can miss a UK label. Neither baseline quantifies UK restoration errors. Missed duplicate effects were 3, 1 and 0. All had zero duplicate alerts on the legitimate repeat. The resource baseline falsely inferred availability in UK23. An outbound paid-once label makes no such claim. Unresolved instruction labels numbered 18, 2 and 12 respectively, counting pending, unlinked, incomplete, unknown availability, missing credit, return observed, unknown allocations and allocation mismatches. Different scopes limit direct comparisons.

Fourteen of 25 fixture instructions had exceptions or unknowns under the UK model. Four had unknown credit discrepancies. UK04 and UK22 each have £100 unattributed cash. UK22 also has a £100 excess debit. UK03, UK06 and UK12 each had a separate £100 discrepancy. UK16 contributes £10 each to gross leg shortfalls and excesses (£110 each across all cases) while its net discrepancy is zero. Independent adoption, real incident rates, savings, compliance and provider performance remain untested. Regression tests cover replays, incomplete evidence, unmatched references, excess cash and one-penny discrepancies. Fees remain outside the model.

## Isolation checks

Baseline a7d75cb and UK worktree, macOS, Homebrew JDK 17 and Python 3.15.2. Ran before and after from the repository root.

```sh
export JAVA_HOME=/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home
export PYTHONDONTWRITEBYTECODE=1
mvn -B test --no-transfer-progress '-Dtest=*FedNow*,*Rtp*'
mvn -B test --no-transfer-progress
for d in scripts harness evaluations/cross_channel_recovery evaluations/provider_toolkit evaluations/overnight-core-recovery
do
  python3 -B -m unittest discover -s "$d"
done
git diff --exit-code HEAD
git status --short -uall
```

Targeted 91 tests across 11 suites and default 704 across 73 passed with identical per-suite counts before and after. Python scripts 27, cross-channel 15, provider 17 and overnight 10 passed both times. Harness discovery ran 15 passing tests plus one import error both times because tigerbeetle was unavailable. No dependencies changed. The UK suite runs separately. UK01–17 retain their UK scores. UK18 and UK20 require independent links before confirmation. The UK workflow and review form are the only additions outside uk/. Maven generated ordinary ignored target output. Separate integration groups, TigerBeetle runtime, deployment builds, CI and live services were not exercised.
