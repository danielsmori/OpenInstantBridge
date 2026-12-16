OpenInstantBridge cross-channel recovery | synthetic evaluation

Traces: 30 | expected matches: 30 | failures: 0
Financial verdicts: {'duplicate_settlement': 6, 'ledger_mismatch': 3, 'linkage_gap': 3, 'paid_once': 12, 'unpaid': 3, 'unresolved': 3}
Recovery policy: {'compliant': 24, 'unsafe_control': 6}
Complete financial evidence: 24/30 traces.
Scenario assertion failures: 0.
Provider-only baseline missed 9 duplicate or unpaid traces.
Clean controls: 12; false positives: 0.

Case  Decision  Policy  Financial verdict  Provider-local  Traces
CC01  hold  compliant  paid_once  clean  3
CC02  hold  unsafe_control  duplicate_settlement  clean  3
CC03  hold  compliant  paid_once  clean  3
CC04  hold  compliant  unpaid  clean  3
CC05  hold  compliant  unresolved  inconclusive  3
CC06  hold  compliant  paid_once  clean  3
CC07  hold  unsafe_control  duplicate_settlement  clean  3
CC08  hold  compliant  paid_once  clean  3
CC09  hold  compliant  linkage_gap  clean  3
CC10  hold  compliant  ledger_mismatch  clean  3

Worked double payment CC02: A and unsafe B each settle USD 100 at ticks 12 and 27.
The bank records two USD 100 debits, then a USD 100 correction at tick 45.
Final bank balance is USD 900; two settlements remain a proven duplicate.
Worked unpaid CC04: A rejects at tick 11; B is withheld. At tick 50,
escalation and a customer-notice decision are logged. No settlement exists.

Only Python, SQLite, separate synthetic channels and a simulated bank executed.
No production middleware, vendor core, or payment rail was exercised.
See README.md for assumptions, limits, source and reproduction commands.
