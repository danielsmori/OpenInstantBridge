# Local synthetic payment recovery audit v2

24/24 expected traces matched.
Verdicts: clean=8, altered=2, inconclusive=12, blocked=2

These invented fixtures and local services do not validate PayCenter or a bank.
Local posting and ledger debit are two views of one POST effect,
not separate bank-statement corroboration.

| Case/profile | Expected | Observed | Reason | Matched |
| --- | --- | --- | --- | --- |
| A_replay--legacy | clean | clean | none | True |
| A_replay--pipa | clean | clean | none | True |
| B_conflicting_original--legacy | inconclusive | inconclusive | duplicate_original_conflict, duplicate_original_unrelated | True |
| B_conflicting_original--pipa | inconclusive | inconclusive | duplicate_original_conflict, duplicate_original_unrelated | True |
| B_linked_duplicate--legacy | clean | clean | none | True |
| B_linked_duplicate--pipa | clean | clean | none | True |
| B_missing_original--legacy | inconclusive | inconclusive | duplicate_original_missing | True |
| B_missing_original--pipa | inconclusive | inconclusive | duplicate_original_missing | True |
| B_unrelated_original--legacy | inconclusive | inconclusive | duplicate_original_unrelated | True |
| B_unrelated_original--pipa | inconclusive | inconclusive | duplicate_original_unrelated | True |
| C_http504_after_effect | clean | clean | none | True |
| D_later_linked_resolution | clean | clean | none | True |
| D_unavailable_inquiry | blocked | blocked | none | True |
| D_unrelated_inquiry | blocked | blocked | none | True |
| E_distinct_same_amount--legacy | clean | clean | none | True |
| E_distinct_same_amount--pipa | clean | clean | none | True |
| F_two_settlements_balanced--legacy | altered | altered | duplicate_settlement:I-1 | True |
| F_two_settlements_balanced--pipa | altered | altered | duplicate_settlement:I-1 | True |
| G_posting_unavailable--legacy | inconclusive | inconclusive | posting_unavailable | True |
| G_posting_unavailable--pipa | inconclusive | inconclusive | posting_unavailable | True |
| G_settlement_unavailable--legacy | inconclusive | inconclusive | settlement_unavailable | True |
| G_settlement_unavailable--pipa | inconclusive | inconclusive | settlement_unavailable | True |
| G_submission_unavailable--legacy | inconclusive | inconclusive | submission_unavailable | True |
| G_submission_unavailable--pipa | inconclusive | inconclusive | submission_unavailable | True |
