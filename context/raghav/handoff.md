# Handoff

## 2026-12-18 18:30 IST — Raghav (R1 + R2 Foundation on `dev/raghav`)

### What is ready
- Pure-Python package `packages/operations/` (`baraat-operations`) with no AWS SDK dependencies:
  - `fetch_train(query, client, ...)` and `fetch_flight(query, client, ...)`
  - `normalize(observation, previous, policy, clock, ...)`
  - `transition(snapshot, actor, command, ...)`
  - `project(snapshot, actor, ...)` and `message(committed_diff, recipient)`
- Redacted Wedding 101 / G1 fixture in `packages/operations/fixtures/wedding_101_g1.json` (all mock outputs tagged `is_mock=True` / `isMock: true`).
- Provider integration template in `docs/product/providers.md`.
- Provisional frontend types (`web/src/people/types.ts`) and EN/HI copy (`web/src/people/i18n.ts`).

### Open questions / requests for Ashmeet (`A`)
1. **`contracts/v1/` schemas & canonical fixtures (`A1`):** When `contracts/v1/` is published, please confirm exact field names for `DriverView`, `GuestView`, `ArrivalHealthItem`, and `NormalizedEvent` so `web/src/people/types.ts` and `operations.models` can be aligned.
2. **`web/` shell & route slots (`A1`):** Please confirm the exact exported component signatures/props expected for `DriverPage`, `GuestPage`, and `ArrivalHealth` in `web/src/people/`.

### Open questions / requests for C-Type (`C`)
1. **Python packaging (`C4`):** `packages/operations/` is a standard `pyproject.toml` package (`baraat-operations`, zero third-party runtime dependencies). Please confirm if Lambda handlers will import it directly via layer/wheel.
2. **Provider secrets & polling (`C2`/`C4`):** Please share when `TRAIN_API_BASE_URL`, `TRAIN_API_KEY`, `FLIGHT_API_BASE_URL`, and `FLIGHT_API_KEY` (and actual provider formats) are ready for `R4` live adapter wiring.
3. **API endpoints (`C2`):** Confirm base URL and auth header/cookie conventions for `/sessions/exchange`, `/me/pickup`, `/me/runs/{id}/actions`, `/me/readiness`, and `/me/inbox`.
