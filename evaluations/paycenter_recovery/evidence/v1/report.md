# Local synthetic payment recovery audit

24/24 expected traces matched.
Verdicts: clean=8, altered=2, inconclusive=12, blocked=2

These invented fixtures and local services do not validate PayCenter or a bank.

| Case/profile | Expected | Observed | Matched |
| --- | --- | --- | --- |
| A_replay--legacy | clean | clean | True |
| A_replay--pipa | clean | clean | True |
| B_conflicting_original--legacy | inconclusive | inconclusive | True |
| B_conflicting_original--pipa | inconclusive | inconclusive | True |
| B_linked_duplicate--legacy | clean | clean | True |
| B_linked_duplicate--pipa | clean | clean | True |
| B_missing_original--legacy | inconclusive | inconclusive | True |
| B_missing_original--pipa | inconclusive | inconclusive | True |
| B_unrelated_original--legacy | inconclusive | inconclusive | True |
| B_unrelated_original--pipa | inconclusive | inconclusive | True |
| C_http504_after_effect | clean | clean | True |
| D_later_linked_resolution | clean | clean | True |
| D_unavailable_inquiry | blocked | blocked | True |
| D_unrelated_inquiry | blocked | blocked | True |
| E_distinct_same_amount--legacy | clean | clean | True |
| E_distinct_same_amount--pipa | clean | clean | True |
| F_two_settlements_balanced--legacy | altered | altered | True |
| F_two_settlements_balanced--pipa | altered | altered | True |
| G_posting_unavailable--legacy | inconclusive | inconclusive | True |
| G_posting_unavailable--pipa | inconclusive | inconclusive | True |
| G_settlement_unavailable--legacy | inconclusive | inconclusive | True |
| G_settlement_unavailable--pipa | inconclusive | inconclusive | True |
| G_submission_unavailable--legacy | inconclusive | inconclusive | True |
| G_submission_unavailable--pipa | inconclusive | inconclusive | True |
