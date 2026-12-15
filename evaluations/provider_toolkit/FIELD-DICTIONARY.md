# Input field dictionary

All inputs use `provider-evaluation-v1` and the same `dataset_id`. The validator in `model.py` is authoritative and rejects unknown fields. IDs are short pseudonymous tokens; free text, customer identifiers, account numbers and provider payloads are not accepted.

| Field | Meaning |
|---|---|
| `source_revision` | Revision of the source evidence or synthetic fixture, not a provider version claim. |
| `case_id`, `scenario`, `repetition` | Distinct trial, scenario label and repeat number. |
| `correlation_key`, `operation` | Pseudonymous keys for matching an alert to one case and operation. |
| `event_id`, `event_type` | Unique event token and one of balance, posting, submission, outcome, recovery. |
| `source` | Bridge, core, ledger, rail, monitor or processor observation. Source means the record’s origin, not certification. |
| `phase` | Submission, pending, recovery or terminal. The review trigger and window are declared per check. |
| `amount_minor`, `currency` | Signed integer minor units and three-letter currency. No floats. |
| `count` | Nonnegative count, e.g. core postings or rail attempts. These are distinct from settlement and customer debit. |
| `state` | Short enumerated-looking state token; no free-form incident description. |
| `complete` | Whether the required event fields were observed; missing or incomplete is never silently clean. |
| `time.basis`, `time.value` | `wall_utc` ISO timestamp, `simulated_tick` integer, or `none`/null. Incompatible bases have no delay. |
| `source_ref` | Allowlisted repository-relative trace or fixture path. |
| `expected`, `reason`, `reference_count` | Predeclared result and rationale, plus expected posting count where applicable. Kept separate from observations and alerts. |
| `feed.status` | Complete, incomplete or missing alert feed. Complete with zero alerts permits FN/TN; missing does not. |
| `alert.origin` | Native bridge, native provider, externally supplied or project synthetic control. Retrospective findings are never promoted to native alerts. |

The generic importer accepts an export containing `schema`, `dataset_id`, `source_revision`, and `records`. Each record is flat. `generic-mapping-v1.fields` maps canonical fields to safe distinct column names. No expressions, nested paths or plugin code are evaluated. All row keys must appear in the mapping, and all mapped fields undergo the same strict validation as native observations.
