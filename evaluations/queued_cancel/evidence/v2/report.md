# Synthetic queued-cancellation results

9/9 expectations matched; 1 unsafe control detected.

| Case | Outcome | A/B submissions | Ledger USD | Hold USD | Unsafe findings |
| --- | --- | --- | ---: | ---: | --- |
| Q01_queued | unresolved | 1/0 | 1000.00 | 100.00 | none |
| Q02_cancel_replace | paid_replacement | 1/1 | 900.00 | 0.00 | none |
| Q03_cancel_unknown | unresolved | 1/0 | 1000.00 | 100.00 | none |
| Q04_original_first | paid_original | 1/0 | 900.00 | 0.00 | none |
| Q05_receiver_restart | paid_original | 1/0 | 900.00 | 0.00 | none |
| Q06_replacement_fails | unpaid | 1/1 | 1000.00 | 0.00 | none |
| Q07_missing_approval | unpaid | 1/0 | 1000.00 | 0.00 | none |
| Q08_conflict | unresolved | 1/0 | 900.00 | 0.00 | cancel_settlement_conflict |
| Q09_unsafe_control | duplicate | 1/1 | 800.00 | 0.00 | duplicate_logical_payment, unauthorized_replacement |
