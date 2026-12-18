# Handoff — Raghav (`IrrelevantGuy69`)

## 2026-12-18 21:04 IST — Work Package R4 + R5 (`dev/raghav` over `db9daa6`)

### Ready for `goel-raghav` (`Raghav-Code-dt` / AWS C4–C5)
- **Zero-dependency Python (`packages/operations/`):** `baraat-operations` remains 100% Python stdlib (`urllib.request`, `urllib.parse`, `email.utils`, `zoneinfo` + stdlib fallback table) with zero AWS SDK or third-party runtime dependencies.
- **Confirmed Aviationstack `+00:00` local-wall-clock fix:** `providers.py` (`_normalize_aviationstack_dt`) strips Aviationstack's placeholder `+00:00` suffix and resolves the offset from `arrival.timezone` (`raw_provenance["timezoneNormalizedFrom"] = "arrival.timezone"`), preserving explicit non-UTC offsets in `isMock: true` fixtures.
- **Redacted live probes (`LIVE_SUCCESS`):**
  - **RailRadar (`12919` → `NDLS`):** `LIVE_SUCCESS` (`498/500` monthly, `29/30` per-minute); future-`actualAt` routed to `estimatedAt`, `SCHEDULED`/`ON_TIME` + `>5m` delay promoted to `DELAYED`.
  - **Aviationstack (`6E246` → `DEL` discovery):** `LIVE_SUCCESS` (`baggageReady: false` even with `data[].arrival.baggage` `str`, `arrival.delay: null`, `data[].live: null`; earlier `AI801` confirmed `NO_RESULT`; sends no quota headers).
- **R5 Transitions & Projections (`IssueKind`, Handoffs & Inbox):**
  - `TransitionEngine` enforces `IssueKind`, blocks `COMPLETE` on active `PENDING_COORDINATOR_ACK`, requires coordinator role for `ACKNOWLEDGE_ISSUE` & `RECORD_HANDOFF`, protects `EN_ROUTE`+ / onboard passengers (`ONBOARD_PASSENGERS_PROTECTED`), and lists `unresolved_group_ids` on `UNRESOLVED_GROUPS`.
  - `projections.py` exports `merge_inbox_entries(existing, incoming, cursor, limit)` for logical-key dedup, monotonic revision suppression, reassignment suppression, rejected-plan `None` output, and cursor pagination.
- **Wire Alignment Proposal:** See `context/raghav/requests/v1-people-wire-alignment.md` for `/v1/sessions/exchange` and `/v1/me/*` reconciliation with `aws/src/api/app.py`.

### Ready for Ashmeet (`ASHMEET555` / `contracts/v1/` & `web/src/shell.tsx`)
- **Drop-in `Slots` exports (`web/src/people/index.ts`):** `DriverPage`, `GuestPage`, and `ArrivalHealth` accept optional props only and are ready for `web/src/main.tsx` wiring (`origin/main:web/src/main.tsx` currently uses `demoSlots`).
- **R5 People Flows & Copy:** Added structured `Report Issue` (`IssueKind`), coordinator ack/handoff banners, `409` manifest diff + explicit review gate, Private Inbox cursor pagination (`Load earlier updates`) + suppressed-message counter, `401`/`403` recovery screens, offline reconnect reconciliation, and 112/112 EN/HI key parity.
- **Standalone Browser E2E Suite (`tests/browser/`):** Has its own `package.json`, `package-lock.json`, and `playwright.config.ts`. Uses `tests/browser/harness/` when `BASE_URL` is unset and runs against live/integrated URLs via `BASE_URL=... npm --prefix tests/browser test`. All 12 Playwright tests (`T06 UI`, `T09`, `T10`, multi-tab write-order races, mobile `390x844` + keyboard/touch a11y) passed on headless `msedge`.
