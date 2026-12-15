# Bank or provider evaluation questionnaire

Use synthetic accounts and redacted exports. A response is a supplied statement, not an observed PASS. Record the person or team supplying each file separately from the person or team responsible for correction.

| Capability | One concrete record request | Supplier / compare / escalation / correction / closure / access |
|---|---|---|
| S01 normal send | One operation ID with terminal rail response, ledger posting and final core available balance. | __________ |
| S02 lost confirmation | Same operation key across original send, retry and status lookup, plus separate rail submission count. | __________ |
| S06 concurrent retry | One trace showing two concurrent identical requests and final posting count. | __________ |
| S16 funds contention | Two distinct requests with simultaneous reservation decisions and final core balance. | __________ |
| Overnight recovery | Time-ordered final outcome, eligible posting set and bridge/core terminal balances. | __________ |
| Alerts | Complete alert feed for the same case IDs, including an explicit empty feed if there were no alerts. | __________ |
| Cross-channel funds control | A separate channel’s authorization attempt during a hold, with independently observed balance/decision. | __________ |

For each row ask: Who supplies the records? Which fields can be compared? How is an incident escalated? Who owns correction? What record proves closure? Which fields remain unavailable under current permissions?

## Fictional completed example

**Synthetic Test Bank A, S02:** A bank test engineer supplies redacted operation/status records; a processor test engineer supplies a separate rail attempt count. Operation keys and attempt counts can be compared. The bank test engineer opens a synthetic incident ticket on mismatch; the integration owner investigates; a rerun plus reconciled terminal balance is the closure record. The evaluator has no access to the institution’s cross-channel authorization log, so that capability remains unverified. These are fictional responsibilities for a test exercise and do not claim any bank supplied records to this project.
