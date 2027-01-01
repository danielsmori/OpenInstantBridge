# Asynchronous settlement and bank-statement reconciliation — frozen v1

These are invented local fixtures. The public Newline reconciliation guide
distinguishes transaction settlement, statement postings and account-level
closing balances. Its queueing guide describes RTP-only automatic retry during
a configured queue interval, possible failure on expiry and no automatic rail
switch. Neither guide defines the policies or dates in this experiment.
The specific BVNK incident page cited for design context was inaccessible;
no incident detail is used as evidence or a fixture contract.

The [case matrix and config](protocol-v1.json) were frozen before measurement.
All timestamps have explicit offsets in America/New_York. The reporting cutoff
is 16:00 local time. December 25, 2026 is a configured synthetic bank holiday.
The next business day skips weekends and the configured holiday. A settlement
has a one-business-day posting window, closing balance has a separate
one-business-day observation window, and each case has explicit as-of times.
These durations are test policy assumptions, not provider service levels.

Inputs remain separate: settlement records, independently authored statement
posting rows, account-level closing records, ledger effects and queue/approval
events. A statement row is never synthesized from a ledger debit. The scorer
filters each by observed_at at the snapshot; later evidence cannot change an
earlier as-of verdict. A complete, header-only statement feed is meaningful;
an unavailable or incomplete feed cannot prove a missing posting.

Expected verdicts and exact reasons are listed for every snapshot in the
matrix. Timing differences before the posting deadline are not false alarms.
Missing posting after a complete feed crosses the expected window is a
discrepancy. Closing balance is compared for the same account and reporting
date against opening balance plus statement postings, separately from ledger
checks. An offsetting credit can make the closing balance look right while
two distinct settlement records still show a duplicate.

While an RTP payment is queued or processing, replacement is blocked. A
separately authorized replacement can proceed only after observed definitive
failure or expiry, and it stays on RTP in these fixtures. Automatic retry
success and expiry/failure are distinct cases. No silent rail switching,
auto-approval or production instruction is modeled.

The runner must match every frozen verdict and reason, reject altered
negative controls, reproduce artifacts offline, and report any unavailable
evidence honestly. This evaluation establishes no Newline, BVNK, bank or
live-network behavior.
