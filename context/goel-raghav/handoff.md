# Handoff — goel-raghav (`Raghav-Code-dt`)

## C6 Cloud Contention, T11–T15, Alarms & Audit (2026-12-18 20:30 IST)

- **Branch / Base SHA:** `dev/goel-raghav` (base `d2564b0`)
- **Region / Stack:** `ap-southeast-2` / `baraat-dispatch-staging` (`UPDATE_COMPLETE`)
- **Alarms & DLQ Audit:**
  - `baraat-dispatch-api-errors-staging`: `OK`
  - `baraat-dispatch-planner-errors-staging`: `OK`
  - `baraat-dispatch-notifier-dlq-staging`: `OK` (`ApproximateNumberOfMessages: 0`)
- **Measured Cloud Results (`aws/scripts/run_c6_suite.py`):**
  - `T11`–`T15`: `5/5` passed (`T11`, `T12`, `T13`, `T14`, `T15` all `true`)
  - Contention (`100` trials, seed `20261219`): `100/100` passed (`driver_200=96`, `event_200=100`, `driver_409=4`, zero 5xx)
  - Latencies: `cold_p50=689.14 ms`, `cold_p95=1585.49 ms`, `warm_p50=709.44 ms`, `warm_p95=1168.41 ms`, `mean=787.81 ms`
  - Evidence saved in `context/goel-raghav/evidence/c6-results.json`
