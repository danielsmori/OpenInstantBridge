# What can a recovery record establish?

A request, a movement of money and a posting to a customer account answer different questions. Consider a customer debited £100 with two inbound credits of £40 and £60. Their balance recovers even if the ledger applies £30 and £70. UK16 detects the error because the postings identify their cash legs. Removing those identifiers changes which claims are defensible.

## Public evidence and its limits

These are observations about named public documents, not current implementation instructions or operating deadlines.

| Source | Observable distinction | Consequence for a reviewer |
|---|---|---|
| [Federal Reserve Financial Services, FedNow procedures v3.5, §15.2, pp. 89–93](https://www.frbservices.org/binaries/content/assets/crsocms/resources/rules-regulations/021326-fednow-service-operating-procedures.pdf#page=89) | A return request (camt.056) and movement of funds (pacs.004) have separate roles. | Check for an actual return before treating the request as money. |
| [The Clearing House, RTP rules, June 2025, Requests for Return of Funds, p. 59](https://www.theclearinghouse.org/-/media/New/TCH/Documents/Payment-Systems/RTP_Operating_Rules_June-16-2025.pdf#page=59) | A request to return funds does not cancel the payment. | Preserve the original posting and look for distinct evidence of a recovery. |
| [Pay.UK FPS Principles v11, p. 18](https://www.wearepay.uk/wp-content/uploads/2026/02/Pay.UK-Faster-Payments-System-Principles-v-11-Jan-2026.pdf#page=18) | Qualified acceptance can precede availability. | UK08, UK09 and UK23 separately test missing, full and partial receiver proof. |
| [Griffin FPS reconciliation](https://docs.griffin.com/docs/guides/send-an-fps-payment/) and [Starling account feed](https://developer.starlingbank.com/docs/aisp) | Griffin describes out-of-order return evidence. Starling distinguishes cleared account movements from pending items. | Keep sponsor cash separate from the customer's ledger. A cleared feed alone cannot identify an original instruction. |

US network message roles and UK provider extracts describe different layers. The comparison below varies the accounting evidence available to handlers. No US rail is being scored against a UK rail.

## Synthetic experiment

From uk/ run `python3 -B trials.py --seed 186 --rounds 40 | diff -u trials.json -`. The [counts](trials.json) cover 12 deliberately balanced fault families with 40 generated scenarios each. The author chooses authorised principal, expected discrepancies, linkage uncertainty and fault label separately from reconciliation. The generator reuses the public fixtures for event structure. It varies pence, return size, delivery delay and input order. A second order of the same observations checks invariance and adds no independent case. [Tests](test_trials.py) also exercise another seed.

| Handler | Exact case labels | Misses | Scope |
|---|---:|---:|---|
| Resource handler | 40 | 440 | Status lookup, cash and replay handling without the customer ledger |
| Existing cross-channel evaluator | 120 | 360 | Outbound financial projection described in [README](README.md) |
| Totals only | 360 | 120 | Deduplicated ledger versus linked cash by instruction without leg allocation |
| UK | 440 | 40 | Independent posting totals, leg references and constrained fallback |

Each case requires the correct primary label for every instruction. A label miss can mean a missing capability. The UK aggregate debit and credit errors and unmatched pence matched all 480 authored expectations. Reversing input order changed none of the checked UK verdicts, findings, availability or signed errors. These checks do not compare wall time or the order of evidence lists. UK22 separately checks simultaneous faults and account-level counting.

**Failure worth reproducing.** In hidden_swap, the author assigns each posting to the opposite leg and withholds those links. The observed amounts admit one exact fit. The UK fallback selects that fit and misses all 40 hidden misallocations. Aggregate monetary checks still pass. Treat inferred entries as an accounting hypothesis and obtain independent posting references before asserting historical attribution. The explicit misallocated family exposes links and the UK model detects all 40. Ambiguous splits stay unresolved.

The sample is designed to stress these checks. Frequencies say nothing about incident prevalence, savings, regulatory compliance or provider performance. The oracle and scenarios are authored in this repository. Independent review is still needed.
