# Status

Owner / task / state: Raghav (`IrrelevantGuy69`) / R4 (R1–R3 VERIFIED local/fixture; R4 local/fixture VERIFIED, RailRadar live probe `LIVE_SUCCESS` w/ parser fix, Aviationstack pending rotated live probe) / ACTIVE
Updated IST / branch / base SHA / tested SHA / contract version: 2026-12-18 20:36 IST / dev/raghav / 0ca0386 / working tree (uncommitted over 0ca0386) / v1
Completed and observable behavior:
  - Implemented pure-stdlib `UrllibHttpClient`, secret redaction (`redact_secrets`), integer/HTTP-date `Retry-After` parsing, and rate-limit header capture in `packages/operations/src/operations/http_client.py`.
  - Upgraded `providers.py` for RailRadar (`GET /v1/trains/{number}/live`, Bearer auth, `{ success, data, meta }`, exceptions, `currentLocation`, `401`/`403`/`404`/`422`/`429`, future-`actualAt` routed to `estimatedAt`, status derived from `delay`/`currentLocation`/reached flags) and Aviationstack (`GET /flights`, `access_key` redaction, `free_tier_mode` date filtering, ranked row match, null/partial `codeshared` safety, `landed` -> `baggage_ready=False`, `validation_error` + `error.code` mapping), preserving C4 `aws/src/poller/app.py` compatibility.
  - Added quota-aware `PollingPlanner` (`RAILRADAR_POLICY`, `AVIATIONSTACK_POLICY`), independent `SourceHealth` (`build_source_health`), and redacted CLI probe (`python -m operations.live_probe --inspect-keys`).
  - Added `useOnlineStatus()`, reconnect `AbortController` + `reconcileInFlightRef` guards, removed `locale` from `bootstrap` deps (preventing re-exchange on EN/HI toggle), offline action gating + `Retry & Reconcile` instruction-change alert, `offline_then_reconcile` mock scenario, independent `ArrivalHealth` UI, Wait-metric honesty in `GuestPage`, and 97/97 EN/HI copy parity in `web/src/people/`.
  - Documented RailRadar + Aviationstack (HTTPS on all plans) in `docs/product/providers.md` and filed `context/raghav/requests/v1-people-wire-alignment.md`.
Files changed / commands run / pass-fail counts / evidence path:
  - Changed: `packages/operations/src/operations/{__init__,models,http_client,providers,normalize,polling,live_probe}.py`, `packages/operations/tests/test_polling_and_http.py`, `web/src/people/{types,client,mockApi,i18n,DriverPage,GuestPage,ArrivalHealth}.{ts,tsx}`, `docs/product/providers.md`, `context/raghav/{status.md,handoff.md,requests/v1-people-wire-alignment.md}`
  - `packages\operations\.venv\Scripts\pytest.exe packages\operations -v` -> 27 passed, 0 failed in <1s
  - `packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode both --env-file __none__.env` -> `SKIPPED_MISSING_ENV` (both train & flight, zero secrets printed)
  - `node --experimental-strip-types` EN/HI parity -> EN: 97, HI: 97, missing: 0, extra: 0
  - `.\web\node_modules\.bin\tsc.cmd -p web\tsconfig.json --noEmit` & strict `tsc` on `web/src/people/index.ts` -> 0 errors; `npm --prefix web run build` -> passed (31 modules)
Environment: fixture | local (RailRadar live probe observed 2026-12-18 20:26 IST: `LIVE_SUCCESS`, 499/500 monthly quota; Aviationstack pending rotated live probe)
Dependency or decision needed / owner / fallback being used:
  - Live `TRAIN_API_KEY` (RailRadar) & `FLIGHT_API_KEY` (Aviationstack) for live probe verification / `goel-raghav` + Raghav / using `MockHttpClient` & `mockApi.ts`.
  - `/v1/sessions/exchange` & `/v1/me/*` wire alignment (`context/raghav/requests/v1-people-wire-alignment.md`) / Ashmeet & `goel-raghav` / using `mockApi.ts`.
  - `web/src/shell.tsx` (`Slots`) wiring (`DriverPage`, `GuestPage`, `ArrivalHealth`) / Ashmeet / `web/src/people/index.ts` ready.
Next independent task / integration check / known limits: Probe RailRadar and Aviationstack once live keys are provided in `.env`/SSM (`R4` live verification), then start `tests/browser/` Playwright journeys (`R6`/`T09`/`T10`/`T16`). Live provider adapters are unit-tested with local HTTP server & fixture mocks only; not yet probed against live endpoints.
