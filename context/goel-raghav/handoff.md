# Handoff — goel-raghav (`Raghav-Code-dt`)

## C5 DynamoDB Streams, Recipient Deduplication, Tracing & Race Barrier (2026-12-18 20:03 IST)

- **Branch / Base SHA:** `dev/goel-raghav` (base `d9b2b84`)
- **Region / Stack:** `ap-southeast-2` / `baraat-dispatch-staging` (`UPDATE_COMPLETE`)
- **New Resources:**
  - `NotificationFunction` (`baraat-dispatch-notifier-staging`) subscribed to `DispatchTable` Streams (`OUTBOX#` INSERT filter, `ReportBatchItemFailures`, 3 retries)
  - `NotificationDlq` (`baraat-dispatch-notifier-dlq-staging`)
- **Verified Live:**
  - `POST /v1/weddings/101/events` (`rev=2`) → DynamoDB Stream → `NotificationFunction` → `GET /v1/me/inbox` (`G2` received 1 `REASSIGNMENT` message for `rev=2`).
  - `POST /v1/weddings/101/simulations`: `pause_planner` (auto-expires ≤30s), `resume_planner`, `reset` (`sessionGeneration` incremented). Non-demo weddings return `403 DEMO_ONLY_FORBIDDEN`.
  - `WED#101` re-seeded cleanly to `revision: 1`.
