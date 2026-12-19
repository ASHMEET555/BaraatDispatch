# Status

Owner / task / state: Raghav (`IrrelevantGuy69`) / R6 + Pre-Integration Audit (Local Harness VERIFIED; R4 live probes `LIVE_SUCCESS`; deployed staging T16 PENDING_STAGING_DEPLOY) / ACTIVE -> REVIEW
Updated IST / branch / base SHA / tested SHA / contract version: 2026-12-18 21:38 IST / dev/raghav / db9daa6 / working tree (uncommitted) / v1
Completed and observable behavior:
  - Fixed Aviationstack `live.updated` timezone handling in `providers.py` (`live.updated` remains true UTC via `_parse_dt` while `arrival.*` normalizes to `arrival.timezone`), strict URL encoding (`urllib.parse.quote(..., safe="")`), and all 6+1 RailRadar exception values (`cancelled`, `rescheduled`, `diverted`, `partially_cancelled`, `partial_source`, `partial_destination`, `skipped_stop`).
  - Added optional `weather_uncertainty_min` parameter to `compute_uncertainty_window()` and `normalize()` in `normalize.py` to widen heuristic `[earliest, latest]` intervals alongside data age.
  - Hardened `web/src/people/` (`client.ts`, `types.ts`, `mockApi.ts`, `DriverPage.tsx`, `GuestPage.tsx`, `i18n.ts`): StrictMode-safe in-memory `tokenRef` (preventing double-mount token loss after `replaceState` scrub), lazy `ensureBrowserBridge()` gating so `window.__baraatMock` never attaches when using `createHttpPeopleClient`, `Retry-After` HTTP header parsing + polling backoff on `429`/`503`, accessible coordinator contact fallback (`Call coordinator` + `guest.contactHelp`) on `401`/`403` screens, and explicit `LIVE` vs `MOCK / SIMULATED` provenance badges.
  - Completed 10-point provider specification checklist in `docs/product/providers.md` (RailRadar + Aviationstack success & failure samples, caching, quotas, `live.updated` UTC vs `arrival.*` local quirk) alongside `docs/product/r6-browser-evidence.md`.
Files changed / commands run / pass-fail counts / evidence path:
  - `packages\operations\.venv\Scripts\pytest.exe packages\operations -v` -> 37 passed, 0 failed
  - `packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode both --env-file __none__.env --inspect-keys` -> `SKIPPED_MISSING_ENV` (0 secrets)
  - `node --experimental-strip-types` EN/HI parity -> EN: 113, HI: 113, missing: 0
  - `.\web\node_modules\.bin\tsc.cmd -p web\tsconfig.json --noEmit`, strict `tsc` on `web\src\people\index.ts`, `npm --prefix tests/browser run typecheck`, `npm --prefix web run build` -> 0 errors (31 modules)
  - `npm --prefix tests/browser test` (headless `msedge`, local harness + live-client `429` route test) -> 23 passed, 0 failed
Environment: local | fixture | browser harness (`127.0.0.1:4173`, headless `msedge`); deployed staging T16 run PENDING_STAGING_DEPLOY
Dependency or decision needed / owner / fallback being used:
  - Wire `{ DriverPage, GuestPage, ArrivalHealth }` from `web/src/people/index.ts` into `web/src/main.tsx` (`origin/main` still uses `demoSlots`) / Ashmeet / standalone `tests/browser/harness/` when `BASE_URL` unset.
  - Deploy integrated Amplify preview + AWS `/v1` staging routes for remote `BASE_URL=... npm --prefix tests/browser test` (`T16`) / `goel-raghav` + Ashmeet / `MockPeopleApi` local double.
Next independent task / integration check / known limits: Commit and open PR (`dev/raghav` -> `main`) after user approval, then execute `BASE_URL=https://<staging-url> npm --prefix tests/browser test` once `shell.tsx` wiring and Amplify preview are live.
