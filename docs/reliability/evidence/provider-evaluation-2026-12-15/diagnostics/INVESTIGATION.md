# Portable synthetic execution investigation, 2026-12-15

The initial `harness/smoke_profile.py --all` report is preserved as `initial-blocked.json`: S01, S02, S06 and S16 were all `BLOCKED` with `execution_or_observation_unavailable`, and both observation maps were empty. The previous runner caught all non-assertion exceptions into that same reason and deleted its temporary child-process logs. It did not record the exception class, execution stage or rail/target readiness. **The exact underlying exception in that initial run cannot be recovered.** Empty observations show execution stopped before a usable case projection; they do not prove whether a service failed to start, a connection failed or a parser failed.

Current reference-target checks:

| Run | Result | Diagnostic |
|---|---|---|
| Same all-case Python reference smoke command | S01/S02/S06/S16 PASS | `repeat-passed.json`; rail and target health checks both true, runner exit 0 in `repeat-readiness.json`. |
| Twelve additional consecutive all-case Python reference smoke runs | 12/12 runs, 48/48 cases PASS | Local repetition; no BLOCKED or FAIL result. |
| S02 Python comparison, one trial | 2/2 faults detected by ledger/rail comparator and portable evaluator; zero false alarms | Existing `compare_s02.py` runner output; project-run synthetic exercise. |
| Controlled absent local target | S02 BLOCKED | `controlled-transport-block.json` records `environment_transport_unavailable`, safe exception type `URLError` at execution stage. |
| Unexpected execution exception injected in unit test | FAIL | `test_portable_profile.py` verifies `unexpected_execution_error` and that exception text is not emitted. |

The supported Python reference target and rail therefore work in the rerun environment. The original four BLOCKED results are not reproducible and do not establish an implementation defect or a provider failure. The preserved old report cannot distinguish a transient environment failure from an observation or implementation failure. The updated runner now records an allowlisted exception type and stage in blocked/failed case reports; `smoke_profile.py --diagnostics-output` records only child health readiness, exit status and an allowlisted exception type. It does not preserve raw HTTP bodies, ports, account identifiers, credentials or child logs. If the issue recurs, those fields provide a specific next diagnostic without exposing payloads.

TigerBeetle is a separate supported synthetic ledger target for S01/S16. The final cumulative PR's CI job runs it with pinned server and SDK; its result should be read from that CI run rather than inferred from the Python reference target. Neither target verifies cross-channel authorization at an institution.
