# Synthetic asynchronous statement reconciliation

15/15 expected snapshots matched.
reconciled=5, timing_difference=2, blocked=2, unavailable=3, discrepancy=3

Settlement, statement postings, closing balances and ledger are distinct inputs.
Timing windows are synthetic policy assumptions; no provider or bank call occurred.

| Case/as-of | Expected | Observed | Reason | Closing diff (minor) | Matched |
| --- | --- | --- | --- | ---: | --- |
| R01_settled_before_posting #1 | timing_difference | timing_difference | posting_window_open | n/a | True |
| R01_settled_before_posting #2 | reconciled | reconciled | statement_and_balance_agree | 0 | True |
| R02_holiday_boundary #1 | timing_difference | timing_difference | posting_window_open | n/a | True |
| R02_holiday_boundary #2 | reconciled | reconciled | statement_and_balance_agree | 0 | True |
| R03_closing_late #1 | unavailable | unavailable | closing_balance_unavailable | n/a | True |
| R03_closing_late #2 | reconciled | reconciled | statement_and_balance_agree | 0 | True |
| R04_missing_post_complete_feed #1 | discrepancy | discrepancy | missing_posting_after_complete_window | n/a | True |
| R05_queued_retry_succeeds #1 | blocked | blocked | replacement_blocked_while_queue_unresolved | n/a | True |
| R05_queued_retry_succeeds #2 | reconciled | reconciled | statement_and_balance_agree | 0 | True |
| R06_queue_expires_authorized_replacement #1 | blocked | blocked | replacement_blocked_while_queue_unresolved | n/a | True |
| R06_queue_expires_authorized_replacement #2 | reconciled | reconciled | statement_and_balance_agree | 0 | True |
| R07_incomplete_post_feed #1 | unavailable | unavailable | statement_feed_incomplete | n/a | True |
| R08_duplicate_offset_credit #1 | discrepancy | discrepancy | duplicate_settlement | 0 | True |
| R09_closing_balance_mismatch #1 | discrepancy | discrepancy | closing_balance_mismatch | -300 | True |
| R10_settlement_feed_unavailable #1 | unavailable | unavailable | settlement_feed_unavailable | 0 | True |
