# Status

Owner / task / state: Raghav (`IrrelevantGuy69`) / R4 (R1–R3 VERIFIED local/fixture; R4 both live adapters independently probed `LIVE_SUCCESS`, Aviationstack `+00:00` timezone offset check open for R5/C4) / ACTIVE -> REVIEW
Updated IST / branch / base SHA / tested SHA / contract version: 2026-12-18 20:44 IST / dev/raghav / 0ca0386 / working tree (uncommitted) / v1
Completed and observable behavior:
  - Implemented pure-stdlib `UrllibHttpClient`, secret redaction (`redact_secrets`), integer/HTTP-date `Retry-After` parsing, and rate-limit header capture in `packages/operations/src/operations/http_client.py`.
  - Upgraded `providers.py` for RailRadar (`GET /v1/trains/{number}/live`, Bearer auth, `{ success, data, meta }`, exceptions, `currentLocation`, `401`/`403`/`404`/`422`/`429`, future-`actualAt` routed to `estimatedAt`, `SCHEDULED`/`ON_TIME` + `>5m` delay promoted to `DELAYED` while preserving `raw_provenance["providerStatus"]`) and Aviationstack (`GET /flights`, `access_key` redaction, `free_tier_mode` + discovery `limit=1`/`match_first`, ranked row match, null/partial `codeshared` safety, `landed` -> `baggage_ready=False`, `validation_error` + `error.code` mapping), preserving C4 `aws/src/poller/app.py` compatibility.
  - Added quota-aware `PollingPlanner` (`RAILRADAR_POLICY`, `AVIATIONSTACK_POLICY`), independent `SourceHealth` (`build_source_health`), and redacted CLI probe (`python -m operations.live_probe --any-flight --limit 1 --inspect-keys`).
  - Independently probed both live adapters (`LIVE_SUCCESS`): RailRadar `12919` (`498/500` monthly, `29/30` per-minute remaining) and Aviationstack `6E246` -> `DEL` discovery (`isMock: false`, `baggageReady: false` even with `data[].arrival.baggage` `str`, `arrival.delay: null`, `data[].live: null`, no rate-limit headers; earlier `AI801` confirmed clean `NO_RESULT`).
  - Added `useOnlineStatus()`, reconnect `AbortController` + `reconcileInFlightRef` guards, removed `locale` from `bootstrap` deps, offline action gating + `Retry & Reconcile` alert, `offline_then_reconcile` mock scenario, independent `ArrivalHealth` UI, Wait-metric honesty in `GuestPage`, and 97/97 EN/HI copy parity in `web/src/people/`.
  - Documented RailRadar + Aviationstack live findings in `docs/product/providers.md` and filed `context/raghav/requests/v1-people-wire-alignment.md`.
Files changed / commands run / pass-fail counts / evidence path:
  - `packages\operations\.venv\Scripts\pytest.exe packages\operations -v` -> 29 passed, 0 failed in 1.11s
  - `packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode both --env-file __none__.env --inspect-keys` -> `SKIPPED_MISSING_ENV` (zero secrets printed)
  - `node --experimental-strip-types` EN/HI parity -> EN: 97, HI: 97, missing: 0, extra: 0
  - `.\web\node_modules\.bin\tsc.cmd -p web\tsconfig.json --noEmit` & strict `tsc` on `web/src/people/index.ts` -> 0 errors; `npm --prefix web run build` -> passed (31 modules)
Environment: fixture | local | live provider (RailRadar `12919` `LIVE_SUCCESS`, `498/500` monthly / `29/30` min; Aviationstack `6E246` -> `DEL` `LIVE_SUCCESS`, no quota headers)
Dependency or decision needed / owner / fallback being used:
  - Verify Aviationstack `+00:00` timestamp offset vs `arrival.timezone` against actual IST arrival time before treating as UTC in R5/C4 / `goel-raghav` + Raghav / `free_tier_mode` local filtering & `MockHttpClient`.
  - `/v1/sessions/exchange` & `/v1/me/*` wire alignment (`context/raghav/requests/v1-people-wire-alignment.md`) / Ashmeet & `goel-raghav` / `mockApi.ts`.
  - `web/src/shell.tsx` (`Slots`) wiring (`DriverPage`, `GuestPage`, `ArrivalHealth`) / Ashmeet / `web/src/people/index.ts` ready.
Next independent task / integration check / known limits: Verify Aviationstack `+00:00` vs `arrival.timezone` handling for R5/C4, then implement `tests/browser/` Playwright journeys (`R6`/`T09`/`T10`/`T16`). Aviationstack does not emit rate-limit quota headers; `PollingPlanner` relies on local request budgeting (`100/month`).
