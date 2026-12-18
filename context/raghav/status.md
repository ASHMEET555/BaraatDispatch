# Status

- Owner: Raghav
- Current task ID: R1, R2, R3
- Status: VERIFIED (R1/R2 pytest) | ACTIVE -> REVIEW (R3 local fixture UI)
- Updated IST / branch / base SHA / tested SHA / contract version: 2026-12-18 19:12 IST / dev/raghav / 39eabc0 / working tree (uncommitted) / v1 (aligned with origin/dev/ashmeet A1)
- Completed work and observable behavior:
  - R1 + R2: Pure-Python `packages/operations/` (`baraat-operations`) with train/flight adapters, normalization/freshness/hysteresis, driver transitions, scoped projections, redacted G1 fixtures, and `docs/product/providers.md`.
  - R3: Implemented `web/src/people/` scoped `/v1` transport (`client.ts` with token URL stripping and visibility-aware polling), Golden Fixture G1 local API doubles (`mockApi.ts` with `normal`, `driver_arrived`, `offline`, `stale_409`, `expired_401`, `forbidden_403`, `manual_override` simulation switches), `DriverPage.tsx`, `GuestPage.tsx` (6-step Warm Wait + EN/HI + isolated family scope), `ArrivalHealth.tsx` (independent train/flight health cards), and barrel `index.ts`.
  - Aligned `web/src/people/` slot components (`DriverPage`, `GuestPage`, `ArrivalHealth` with zero required props) and G1 IDs (`R1`–`R3`, `Cab 01`–`Cab 03`, `D1`–`D3`, `G1`–`G4`, `T1`, `T2`, `F1`, `F2`) with Ashmeet's A1 `origin/dev/ashmeet` (`9f17cf0`).
- Files changed / commands run / pass-fail counts / evidence path:
  - `packages/operations/`: `packages\operations\.venv\Scripts\pytest.exe packages\operations -v` -> 20 passed, 0 failed in 0.08s
  - `web/src/people/`: `node --experimental-strip-types` syntax & i18n parity check on `types.ts` & `i18n.ts` -> passed (69 EN keys, 69 HI keys). Note: `tsc --noEmit && vite build` not run here because `web/package.json` and `web/node_modules` are on `origin/dev/ashmeet` and not installed on `dev/raghav`.
- Environment (fixture, local, AWS staging or live provider): fixture / local
- Dependencies or decisions / owner / fallback:
  - Ashmeet (`A1`): `origin/dev/ashmeet` published `contracts/v1/wedding-101.json` and `web/src/shell.tsx` (`Slots`). Ready for Ashmeet to wire `import { DriverPage, GuestPage, ArrivalHealth } from './people'` once merged.
  - C-Type (`C1`/`C2`): `origin/dev/c-type` has no new commits yet; `createHttpPeopleClient` targets `/v1/sessions/exchange`, `/v1/me/pickup`, `/v1/me/runs/{id}/actions`, `/v1/me/readiness`, and `/v1/me/inbox`. Fallback: `defaultMockPeopleClient` (`MockPeopleApi`).
- Blockers: `web/node_modules` not installed on `dev/raghav`; C-Type endpoints and live provider credentials pending.
- Next action / integration check / known limits: Commit and PR `dev/raghav` when authorized; run `tsc --noEmit && vite build` once merged with Ashmeet's `web/` shell and `npm ci`; start R4/T16 browser tests (`tests/browser/`).
