# Status

Owner / task / state: Raghav (`IrrelevantGuy69`) / R4 (R1–R3 VERIFIED local/fixture; R4 local/fixture VERIFIED, live provider probe pending keys) / ACTIVE
Updated IST / branch / base SHA / tested SHA / contract version: 2026-12-18 20:24 IST / dev/raghav / 0ca0386 / working tree (uncommitted over 0ca0386) / v1
Completed and observable behavior:
  - Implemented pure-stdlib `UrllibHttpClient`, secret redaction (`redact_secrets`), integer/HTTP-date `Retry-After` parsing, and rate-limit header capture in `packages/operations/src/operations/http_client.py`.
  - Upgraded `providers.py` for RailRadar (`GET /v1/trains/{number}/live`, Bearer auth, `{ success, data, meta }`, exceptions, `401`/`403`/`404`/`422`/`429`) and Aviationstack (`GET /flights`, `access_key` redaction, `free_tier_mode` date filtering, `codeshared` dedup, `landed` -> `baggage_ready=False`, `error.code` mapping), preserving full backwards compatibility with C4 `aws/src/poller/app.py`.
  - Added quota-aware `PollingPlanner` (`RAILRADAR_POLICY`, `AVIATIONSTACK_POLICY`), independent `SourceHealth` (`build_source_health`), and redacted CLI probe (`python -m operations.live_probe`).
  - Added `useOnlineStatus()`, offline action gating + `Retry & Reconcile` instruction-change alert, `offline_then_reconcile` mock scenario, upgraded independent `ArrivalHealth` UI, Wait-metric honesty in `GuestPage` (readiness-to-pickup vs explicit outdoor wait), and 97/97 EN/HI copy parity in `web/src/people/`.
  - Documented RailRadar + Aviationstack specs in `docs/product/providers.md` and filed `context/raghav/requests/v1-people-wire-alignment.md`.
Files changed / commands run / pass-fail counts / evidence path:
  - Changed: `packages/operations/src/operations/{__init__,models,http_client,providers,normalize,polling,live_probe}.py`, `packages/operations/tests/test_polling_and_http.py`, `web/src/people/{types,client,mockApi,i18n,DriverPage,GuestPage,ArrivalHealth}.{ts,tsx}`, `docs/product/providers.md`, `context/raghav/{status.md,handoff.md,requests/v1-people-wire-alignment.md}`
  - `packages\operations\.venv\Scripts\pytest.exe packages\operations -v` -> 25 passed, 0 failed in 0.65s
  - `packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode both --env-file __none__.env` -> `SKIPPED_MISSING_ENV` (both train & flight, zero secrets printed)
  - `node --experimental-strip-types` EN/HI parity -> EN: 97, HI: 97, missing: 0, extra: 0
  - `tsc --noEmit` on `web/src/people/index.ts` (strict) -> 0 errors; `npm --prefix web run build` -> passed (31 modules, 883ms)
Environment: fixture | local
Dependency or decision needed / owner / fallback being used:
  - Live `TRAIN_API_KEY` (RailRadar) & `FLIGHT_API_KEY` (Aviationstack) for live probe verification / `goel-raghav` + Raghav / using `MockHttpClient` & `mockApi.ts`.
  - `/v1/sessions/exchange` & `/v1/me/*` wire alignment (`context/raghav/requests/v1-people-wire-alignment.md`) / Ashmeet & `goel-raghav` / using `mockApi.ts`.
  - `web/src/shell.tsx` (`Slots`) wiring (`DriverPage`, `GuestPage`, `ArrivalHealth`) / Ashmeet / `web/src/people/index.ts` ready.
Next independent task / integration check / known limits: Probe RailRadar and Aviationstack once live keys are provided in `.env`/SSM (`R4` live verification), then start `tests/browser/` Playwright journeys (`R6`/`T09`/`T10`/`T16`). Live provider adapters are unit-tested with local HTTP server & fixture mocks only; not yet probed against live endpoints.
