# Per-trace results

Routing checks the expected router decisions and side-effect observations. Balance compares the final bridge and synthetic-core values. Evidence is reported separately for each conclusion. A complete balance mismatch is a valid experimental observation.

| Trace | Terminal observation | Routing | Balance | Routing evidence | Balance evidence | Bridge | Synthetic core | Bridge minus core | Currency |
|---|---|---|---|---|---|---:|---:|---:|---|
| [capped-external_debit_hidden-1](raw/capped-external_debit_hidden-1.json) | first_auto_recovery | expected | agree | complete | complete | $100.00 | $100.00 | +$0.00 | USD |
| [capped-external_debit_hidden-2](raw/capped-external_debit_hidden-2.json) | first_auto_recovery | expected | agree | complete | complete | $100.00 | $100.00 | +$0.00 | USD |
| [capped-external_debit_hidden-3](raw/capped-external_debit_hidden-3.json) | first_auto_recovery | expected | agree | complete | complete | $100.00 | $100.00 | +$0.00 | USD |
| [capped-offline_settled-1](raw/capped-offline_settled-1.json) | first_auto_recovery | expected | agree | complete | complete | $700.00 | $700.00 | +$0.00 | USD |
| [capped-offline_settled-2](raw/capped-offline_settled-2.json) | first_auto_recovery | expected | agree | complete | complete | $700.00 | $700.00 | +$0.00 | USD |
| [capped-offline_settled-3](raw/capped-offline_settled-3.json) | first_auto_recovery | expected | agree | complete | complete | $700.00 | $700.00 | +$0.00 | USD |
| [capped-offline_unknown-1](raw/capped-offline_unknown-1.json) | second_auto_recovery | expected | mismatch | complete | complete | $1,000.00 | $700.00 | +$300.00 | USD |
| [capped-offline_unknown-2](raw/capped-offline_unknown-2.json) | second_auto_recovery | expected | mismatch | complete | complete | $1,000.00 | $700.00 | +$300.00 | USD |
| [capped-offline_unknown-3](raw/capped-offline_unknown-3.json) | second_auto_recovery | expected | mismatch | complete | complete | $1,000.00 | $700.00 | +$300.00 | USD |
| [capped-online_control-1](raw/capped-online_control-1.json) | send_2 | expected | agree | complete | complete | $450.00 | $450.00 | +$0.00 | USD |
| [capped-online_control-2](raw/capped-online_control-2.json) | send_2 | expected | agree | complete | complete | $450.00 | $450.00 | +$0.00 | USD |
| [capped-online_control-3](raw/capped-online_control-3.json) | send_2 | expected | agree | complete | complete | $450.00 | $450.00 | +$0.00 | USD |
| [shipped-external_debit_hidden-1](raw/shipped-external_debit_hidden-1.json) | first_auto_recovery | expected | agree | complete | complete | $150.00 | $150.00 | +$0.00 | USD |
| [shipped-external_debit_hidden-2](raw/shipped-external_debit_hidden-2.json) | first_auto_recovery | expected | agree | complete | complete | $150.00 | $150.00 | +$0.00 | USD |
| [shipped-external_debit_hidden-3](raw/shipped-external_debit_hidden-3.json) | first_auto_recovery | expected | agree | complete | complete | $150.00 | $150.00 | +$0.00 | USD |
| [shipped-offline_settled-1](raw/shipped-offline_settled-1.json) | first_auto_recovery | expected | agree | complete | complete | $750.00 | $750.00 | +$0.00 | USD |
| [shipped-offline_settled-2](raw/shipped-offline_settled-2.json) | first_auto_recovery | expected | agree | complete | complete | $750.00 | $750.00 | +$0.00 | USD |
| [shipped-offline_settled-3](raw/shipped-offline_settled-3.json) | first_auto_recovery | expected | agree | complete | complete | $750.00 | $750.00 | +$0.00 | USD |
| [shipped-offline_unknown-1](raw/shipped-offline_unknown-1.json) | first_auto_recovery | expected | agree | complete | complete | $750.00 | $750.00 | +$0.00 | USD |
| [shipped-offline_unknown-2](raw/shipped-offline_unknown-2.json) | first_auto_recovery | expected | agree | complete | complete | $750.00 | $750.00 | +$0.00 | USD |
| [shipped-offline_unknown-3](raw/shipped-offline_unknown-3.json) | first_auto_recovery | expected | agree | complete | complete | $750.00 | $750.00 | +$0.00 | USD |
| [shipped-online_control-1](raw/shipped-online_control-1.json) | send_2 | expected | agree | complete | complete | $450.00 | $450.00 | +$0.00 | USD |
| [shipped-online_control-2](raw/shipped-online_control-2.json) | send_2 | expected | agree | complete | complete | $450.00 | $450.00 | +$0.00 | USD |
| [shipped-online_control-3](raw/shipped-online_control-3.json) | send_2 | expected | agree | complete | complete | $450.00 | $450.00 | +$0.00 | USD |
| [uncapped-external_debit_hidden-1](raw/uncapped-external_debit_hidden-1.json) | first_auto_recovery | expected | agree | complete | complete | -$400.00 | -$400.00 | +$0.00 | USD |
| [uncapped-external_debit_hidden-2](raw/uncapped-external_debit_hidden-2.json) | first_auto_recovery | expected | agree | complete | complete | -$400.00 | -$400.00 | +$0.00 | USD |
| [uncapped-external_debit_hidden-3](raw/uncapped-external_debit_hidden-3.json) | first_auto_recovery | expected | agree | complete | complete | -$400.00 | -$400.00 | +$0.00 | USD |
| [uncapped-offline_settled-1](raw/uncapped-offline_settled-1.json) | first_auto_recovery | expected | agree | complete | complete | $200.00 | $200.00 | +$0.00 | USD |
| [uncapped-offline_settled-2](raw/uncapped-offline_settled-2.json) | first_auto_recovery | expected | agree | complete | complete | $200.00 | $200.00 | +$0.00 | USD |
| [uncapped-offline_settled-3](raw/uncapped-offline_settled-3.json) | first_auto_recovery | expected | agree | complete | complete | $200.00 | $200.00 | +$0.00 | USD |
| [uncapped-offline_unknown-1](raw/uncapped-offline_unknown-1.json) | second_poll_no_cycle | expected | mismatch | complete | complete | $500.00 | $200.00 | +$300.00 | USD |
| [uncapped-offline_unknown-2](raw/uncapped-offline_unknown-2.json) | second_poll_no_cycle | expected | mismatch | complete | complete | $500.00 | $200.00 | +$300.00 | USD |
| [uncapped-offline_unknown-3](raw/uncapped-offline_unknown-3.json) | second_poll_no_cycle | expected | mismatch | complete | complete | $500.00 | $200.00 | +$300.00 | USD |
| [uncapped-online_control-1](raw/uncapped-online_control-1.json) | send_2 | expected | agree | complete | complete | $450.00 | $450.00 | +$0.00 | USD |
| [uncapped-online_control-2](raw/uncapped-online_control-2.json) | send_2 | expected | agree | complete | complete | $450.00 | $450.00 | +$0.00 | USD |
| [uncapped-online_control-3](raw/uncapped-online_control-3.json) | send_2 | expected | agree | complete | complete | $450.00 | $450.00 | +$0.00 | USD |
