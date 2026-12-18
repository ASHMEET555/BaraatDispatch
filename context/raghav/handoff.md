# Handoff — Raghav (`IrrelevantGuy69`)

## 2026-12-18 20:24 IST — Work Package R4 (`dev/raghav` over `0ca0386`)

### Ready for `goel-raghav` (`Raghav-Code-dt` / AWS C4–C5)
- **Zero-dependency Python (`packages/operations/`):** `baraat-operations` remains 100% Python stdlib (`urllib.request`, `urllib.parse`, `email.utils`, etc.) with zero AWS SDK or third-party runtime dependencies.
- **Backwards-compatible with C4 `aws/src/poller/app.py`:** `fetch_train(query, client, ...)` and `fetch_flight(query, client, ...)` keep all existing positional/keyword parameters intact, while adding optional `api_key=...` (RailRadar `Authorization: Bearer <key>`, Aviationstack `access_key=<key>` with `free_tier_mode=True`).
- **Quota & Health helpers (`operations.polling`):** `PollingPlanner`, `RAILRADAR_POLICY`, `AVIATIONSTACK_POLICY`, `build_source_health`, and `parse_quota_remaining` support quota-aware polling and independent `SourceHealth` tracking.
- **Redacted live probe CLI:** `python -m operations.live_probe --mode both` (with optional `--inspect-keys` for redacted JSON key-type inspection) probes RailRadar (`LIVE_SUCCESS` observed on `12919`, `499/500` monthly quota) and Aviationstack (pending rotated live probe) independently from env vars and redacts all secrets (`[REDACTED]`).
- **Wire Alignment Proposal:** See `context/raghav/requests/v1-people-wire-alignment.md` for `/v1/sessions/exchange` and `/v1/me/*` reconciliation with `aws/src/api/app.py`.

### Ready for Ashmeet (`ASHMEET555` / `contracts/v1/` & `web/src/shell.tsx`)
- **`contracts/v1/` cross-check:** `normalize()` on `contracts/v1/arrival-updated.json` with `FreshnessPolicy(exit_buffer_min=10)` produces `predicted_readiness = 2026-12-19T05:55:00+05:30`, matching `contracts/v1/expected-delay.json` (`readyAt`).
- **`web/src/people/` build-verified:** Strictly type-checks (`tsc --noEmit --strict`) and builds cleanly with `web/package.json` (`DriverPage`, `GuestPage`, `ArrivalHealth` accept optional props only, matching `Slots` in `web/src/shell.tsx`).
- **Offline & Wait-Metric UI:** Added `useOnlineStatus()`, `Retry & Reconcile` instruction-change alert, `offline_then_reconcile` mock scenario, independent RailRadar/Aviationstack `ArrivalHealth` cards, explicit readiness-to-pickup vs outdoor wait labels, and 97/97 EN/HI copy parity.
