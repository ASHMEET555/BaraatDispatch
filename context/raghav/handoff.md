# Handoff — Raghav (`IrrelevantGuy69`)

## 2026-12-18 21:38 IST — Work Package R6 + Pre-Integration Audit (`dev/raghav` over `db9daa6`)

### Ready for Ashmeet (`ASHMEET555` / `web/src/main.tsx`, `web/src/shell.tsx`, `contracts/v1/`)
- **Drop-in `Slots` Integration Ready (`web/src/people/index.ts`):** `DriverPage`, `GuestPage` (accepts optional `coordinatorContact` prop for `401`/`403` fallback alongside normal screen), and `ArrivalHealth` accept optional props only, verified overflow-free down to `360x640`, `>= 44px` touch targets, full keyboard nav, `role="alert"`/`role="status"` live announcements, and `113/113` EN/HI copy parity.
- **React `<StrictMode>` & Production Transport Hygiene Verified:**
  - In-memory `tokenRef` preserves extracted invitation tokens across `<StrictMode>` double-mounts after `window.history.replaceState` strips `?token=`.
  - Lazy `MockPeopleApi.ensureBrowserBridge()` guarantees `window.__baraatMock` and mock `localStorage` listeners **never** attach when mounted with `createHttpPeopleClient(...)`.
  - `HttpPeopleApiClient` enforces `cache: "no-store"`, `credentials: "omit"`, `referrerPolicy: "no-referrer"`, parses `Retry-After` headers on `429`/`503`, preserves last trusted roster/view during transient errors, and renders explicit `LIVE` vs `MOCK / SIMULATED` badges.
- **Note on `origin/main:web/src/main.tsx`:** Still mounts `demoSlots` placeholders; once `web/src/main.tsx` wires `{ DriverPage, GuestPage, ArrivalHealth }`, `tests/browser/tests/t16-three-session-sync.spec.ts` runs against remote `BASE_URL` cleanly with zero mock assumptions.

### Ready for `goel-raghav` (`Raghav-Code-dt` / Amplify Staging + AWS `/v1` Integration)
- **T16 Three-Session Sync Command:**
  ```powershell
  $env:BASE_URL = "https://<staging-amplify-url>"
  # Optional scoped tokens: $env:COORDINATOR_TOKEN, $env:DRIVER_TOKEN, $env:GUEST_TOKEN
  npm --prefix tests/browser test
  ```
- **Backend & Provider Checklist Completed (`docs/product/providers.md`):**
  - Confirmed `live.updated` stays real UTC (`_parse_dt`) while `arrival.*` normalizes to `arrival.timezone`, strict URL encoding (`quote(..., safe="")`), all 6+1 RailRadar exceptions (`partial_source` / `partial_destination` -> `CANCELLED`), and optional `weather_uncertainty_min` window widening in `normalize()`.
  - `pytest` (`packages/operations`): `37 passed, 0 failed`; local Playwright suite (`tests/browser`): `23 passed, 0 failed` on headless `msedge`; deployed staging `T16` remains `PENDING_STAGING_DEPLOY`.
- **Demo Clips Command (`tests/browser/package.json`):** `npm --prefix tests/browser run capture:demo` outputs the 3 `.webm` clips into gitignored `tests/browser/artifacts/demo-clips/`.
