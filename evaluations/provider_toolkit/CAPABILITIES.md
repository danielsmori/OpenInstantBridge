# Capability evidence inventory (2026-12-15)

This table describes the evidence available in this repository and the offline kit. PASS, FAIL and BLOCKED retain their meanings from the existing portable profile. A questionnaire answer cannot upgrade a measured result. The historical overnight verifier has its own routing, balance and evidence verdicts.

| Capability | Existing record and what it supports | Current evaluation boundary | Additional record to request |
|---|---|---|---|
| S01 normal send | `harness/profiles/send-reliability-v1.json` defines the local synthetic rail/ledger checks; a fresh full smoke run here was BLOCKED. | No new provider success claim. | Terminal core balance and separate rail/ledger records for one test operation. |
| S02 lost confirmation | Existing S02 comparison evidence and profile tests verify the synthetic fixture and decision rules; a fresh full smoke run here was BLOCKED. | A pending hold is not a terminal balance error. | Original send/retry/status operation ID plus independent submission and final posting count. |
| S06 concurrent retry | Profile defines one operation and one rail attempt; fresh full smoke was BLOCKED. | Concurrency at a named provider is unverified. | Two concurrent request records, one final operation, separate posting and rail counts. |
| S16 funds contention | Profile and TigerBeetle experiment provide project-run synthetic evidence; fresh full smoke was BLOCKED. | Cross-channel funds authorization remains out of scope. | Simultaneous distinct requests plus core and other-channel authorization results. |
| Overnight recovery | Preserved project-run raw traces and fixtures: 36/36 expected routing in both sets; balance 30/36 original and 36/36 corrected. | Synthetic core and rail; no live institution claim. | Named core’s final outcome and available-balance observation after recovery. |
| Alert quality | Synthetic control verifies scorer TP/FN/FP/TN. | Historical native feeds are missing, so historical alert quality is undetermined. | Complete independently supplied alert feed for the same case IDs, including explicit zero-alert periods. |

The raw trace sets and fixtures are under `evaluations/overnight-core-recovery/`; the source S02 comparison is under `docs/reliability/evidence/s02-comparison-2026-11-10/`. A fresh local portable smoke run produced BLOCKED for S01/S02/S06/S16 with `execution_or_observation_unavailable`; this is an environment execution limit, not a measured FAIL. The dedicated portable profile and S02 comparison unit tests passed. No profile result in this kit claims a named provider integration.
