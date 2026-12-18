# Handoff — Raghav (`IrrelevantGuy69`)

## 2026-12-18 21:16 IST — Work Package R6 (`dev/raghav` over `db9daa6`)

### Ready for Ashmeet (`ASHMEET555` / `web/src/main.tsx`, `web/src/shell.tsx`, `contracts/v1/`)
- **Drop-in `Slots` Integration Ready (`web/src/people/index.ts`):** `DriverPage`, `GuestPage`, and `ArrivalHealth` accept optional props only, verified overflow-free down to `360x640`, `>= 44px` touch targets, full keyboard nav, `role="alert"`/`role="status"` live announcements, and `112/112` EN/HI copy parity.
- **Note on `origin/main:web/src/main.tsx`:** Still mounts `demoSlots` placeholders; once `web/src/main.tsx` wires `{ DriverPage, GuestPage, ArrivalHealth }`, `tests/browser/tests/t16-three-session-sync.spec.ts` can point directly at `BASE_URL` without changing test code.
- **Resilience Improvements (`web/src/people/`):** Added synchronous `actionInFlightRef` rapid double-tap locks in `DriverPage.tsx` and `GuestPage.tsx`, `WRONG_GATE` revocation of misleading guest approach banners in `mockApi.ts`, explicit `item.status` display in `ArrivalHealth.tsx`, and four `T06`/`T08` provider fault scenarios (`fault_auth_401`, `fault_rate_limit_429`, `fault_5xx_circuit_open`, `fault_diversion_and_terminal_change`).

### Ready for `goel-raghav` (`Raghav-Code-dt` / Amplify Staging + AWS `/v1` Integration)
- **T16 Three-Session Sync Command:** Once Amplify preview + `web/src/main.tsx` wiring are live, verify remote staging with:
  ```powershell
  $env:BASE_URL = "https://<staging-amplify-url>"
  # Optional scoped tokens: $env:COORDINATOR_TOKEN, $env:DRIVER_TOKEN, $env:GUEST_TOKEN
  npm --prefix tests/browser test
  ```
- **Local Evidence & Demo Capture Script (`docs/product/r6-browser-evidence.md`):**
  - Local Playwright suite: `22 passed, 0 failed` on headless `msedge` (`T06`–`T10` & local `T16`). Deployed staging `T16` remains explicitly marked `PENDING_STAGING_DEPLOY` until `BASE_URL` is available.
  - Demo clips script: `npm --prefix tests/browser run capture:demo` writes the 3 `.webm` demo clips (`01-guest-ready-and-fog-delay.webm`, `02-warm-wait-before-after-arrival.webm`, `03-final-pickup-completed.webm`) into gitignored `tests/browser/artifacts/demo-clips/`.
  - Wire alignment reference: `context/raghav/requests/v1-people-wire-alignment.md`.
