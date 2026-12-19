# Provider Integration Specifications (R1–R6)

> **Status:** Live adapters implemented and independently probed in `packages/operations/` (`UrllibHttpClient`, `fetch_train`, `fetch_flight`, `PollingPlanner`, `live_probe.py`). Never commit real API keys, tokens, or unredacted payloads.
> - **RailRadar (`12919` → `NDLS`):** Live probe succeeded (`LIVE_SUCCESS`, remaining quota `498/500` monthly, `29/30` per-minute); future-`actualAt`, status-vs-delay promotion, strict URL encoding (`quote(..., safe="")`), and all 6+1 exception mappings regression-tested locally.
> - **Aviationstack (`6E246` → `DEL`):** Live probe succeeded (`LIVE_SUCCESS`, discovery mode `--any-flight --inspect-keys`, `baggageReady: false`, `isMock: false`); earlier `AI801` probe returned clean `NO_RESULT`. Confirmed `+00:00` local-wall-clock quirk fixed on `arrival.*` via `arrival.timezone` while `live.updated` remains true UTC.

---

## 1. Train Arrival Provider — RailRadar

| Checklist Item | Specification |
| --- | --- |
| **1. Base URL & Endpoint** | `https://api.railradar.in` (override via `TRAIN_API_BASE_URL`), `GET /v1/trains/{quote(number, safe="")}/live` |
| **2. Auth Scheme** | `Authorization: Bearer <TRAIN_API_KEY>` header (never pass `apiKey` in URL query string; strictly redacted in logs/errors) |
| **3. Required Identifiers** | Train number (strictly URL-encoded with `safe=""`), origin service date (`date=YYYY-MM-DD`), `haltsOnly=true`, `authoritative=false`, destination station code, optional `stopSequence` (required if station names repeat) |
| **4. Timezone Handling** | RFC 3339 with `+05:30` (`Asia/Kolkata`) on wire; UTC/aware internal comparison; overnight routes resolve against origin service date; missing timestamps stay `None` |
| **5. Status Vocabulary** | `ON_TIME`/`RIGHT_TIME`/`RUNNING`/`ACTIVE` → `ON_TIME`; `DELAYED`/`LATE` → `DELAYED`; `ARRIVED`/`REACHED` → `ARRIVED`; `SCHEDULED`/`NOT_STARTED` → `SCHEDULED`. Exceptions (`exceptions[]`): `cancelled`, `partially_cancelled`, `partial_source`, `partial_destination` → `CANCELLED`; `rescheduled` → `RESCHEDULED`; `diverted` → `DIVERTED`; `skipped_stop` → `SKIPPED_STOP` |
| **6. Timestamp Quality** | Future `actualAt` (`> ref + 2m` or `arrived=false`) is routed to `estimatedAt` (`actualAt=None`); `SCHEDULED`/`ON_TIME` with `>5m` delay promotes `status` to `DELAYED` (raw `providerStatus` preserved in `raw_provenance`); missing timestamps never become `0` or `now`; stale observations never confirm arrival alone |
| **7. Quotas & Headers** | 500 req/month & 30 req/min (`429` still consumes quota); parses `Retry-After` (int/HTTP-date), `X-RateLimit-Limit-Month`, `X-RateLimit-Remaining-Month`, `X-RateLimit-Limit-Min`, `X-RateLimit-Remaining-Min`, `X-Request-Id` |
| **8. Allowed Caching & Polling** | `QueryDeduplicator` shares 15s short-TTL lookup across groups on same train/date/stop; `RAILRADAR_POLICY` scales cadence (`180s` near / `360s` normal / `1200s` far) reserving `10` monthly & `2` per-minute calls; `PollingTracker` stops terminal services; no long-lived raw payload redistribution |
| **9. Test Service** | Wedding 101 Train `12301` (`NDLS`) in `packages/operations/fixtures/wedding_101_g1.json`; live probe default `12919` (`NDLS`) |
| **10a. Redacted Success Sample** | Probe `12919` → `NDLS`: `{"outcome":"LIVE_SUCCESS","serviceDate":"2026-12-18","destination":"NDLS","status":"DELAYED","scheduledAt":"2026-12-19T04:15:00+05:30","estimatedAt":"2026-12-19T04:53:00+05:30","actualAt":null,"observedAt":"2026-12-18T20:38:04+05:30","isMock":false,"rateLimitRemaining":{"month":498,"min":29}}` |
| **10b. Redacted Failure Samples** | `401` → `INVALID_CREDENTIALS`; `403` (`HISTORICAL_NOT_INCLUDED` → `NO_RESULT`, else `FORBIDDEN`); `404` (`TRAIN_NOT_FOUND` → `NO_RESULT`); `422` (`{"success":false,"error":{"code":"TRAIN_NOT_RUNNING","message":"Train not scheduled on date"}}` → `TRAIN_NOT_RUNNING`); `429` (`RATE_LIMIT` + `retryAfterSeconds`); malformed JSON → `SCHEMA_DRIFT` |

---

## 2. Flight Arrival Provider — Aviationstack

| Checklist Item | Specification |
| --- | --- |
| **1. Base URL & Endpoint** | `https://api.aviationstack.com/v1` (HTTPS supported on all plans including free; override via `FLIGHT_API_BASE_URL`), `GET /flights` |
| **2. Auth Scheme** | Query param `access_key=<FLIGHT_API_KEY>` (strictly scrubbed via `redact_secrets()` across URLs, HTTP errors, provenance, and exceptions) |
| **3. Required Identifiers** | Operating `flight_iata` (or numeric `flight_number`), `arr_iata`, optional `flight_date` (omitted locally when `free_tier_mode=True` and matched locally against `flight_date` + `arrival.iata`); `flight.codeshared` deduplicated to operating flight; optional discovery mode (`--any-flight --limit 1`) |
| **4. Timezone Handling (`live.updated` vs `arrival.*`)** | Airport `arrival.*` & `departure.*` strings are emitted as airport local wall-clock time suffixed `+00:00` alongside `arrival.timezone` (`Asia/Kolkata`) — `_normalize_aviationstack_dt()` strips placeholder `+00:00` and applies `arrival.timezone` (`zoneinfo.ZoneInfo` + stdlib fallback, `raw_provenance["timezoneNormalizedFrom"] = "arrival.timezone"`). **`live.updated` is true UTC** (`_parse_dt`) and is never re-tagged to `arrival.timezone`. Explicitly non-UTC `isMock: true` fixtures stay unchanged |
| **5. Status Vocabulary** | `scheduled` → `SCHEDULED`; `active`/`en-route` → `IN_FLIGHT`; `delayed` → `DELAYED`; `landed` → `ARRIVED` (`landedOnly=True`, `baggage_ready=False`); `cancelled` → `CANCELLED`; `diverted` → `DIVERTED`; `incident` → `INCIDENT` |
| **6. Timestamp Quality** | `arrival.delay: null` stays `None` (never `0`); landing (`flight_status: "landed"` or populated `arrival.baggage`) never sets `baggage_ready=True`; `baggage_ready` remains `False` unless confirmed externally; stale or timestamp-less feeds never confirm arrival |
| **7. Quotas & Headers** | 100 req/month free tier; Aviationstack emits **no** rate-limit quota headers (`rateLimitHeaders: {}`), so `PollingPlanner` enforces local quota tracking (`AVIATIONSTACK_POLICY`, `quota_reserve=5`) |
| **8. Allowed Caching & Polling** | `QueryDeduplicator` shares 15s TTL across codeshare aliases (`AI-801` / `LH-5102`); `AVIATIONSTACK_POLICY` polls `300s` near / `900s` normal / `1800s` far with independent flight `CircuitBreaker`; no persistent redistribution of commercial responses |
| **9. Test Service** | Wedding 101 Flight `AI-801` (`LH-5102` codeshare → `DEL` T3) in `packages/operations/fixtures/wedding_101_g1.json`; discovery live probe on `6E246` → `DEL` |
| **10a. Redacted Success Sample** | Discovery live probe (`--any-flight --inspect-keys`, `6E246` → `DEL`): `{"outcome":"LIVE_SUCCESS","serviceDate":"2026-12-19","destination":"DEL","status":"SCHEDULED","scheduledAt":"2026-12-19T05:30:00+05:30","estimatedAt":null,"actualAt":null,"baggageReady":false,"codeshareAliases":[],"isMock":false,"provenance":{"timezoneNormalizedFrom":"arrival.timezone","landedOnly":false}}` |
| **10b. Redacted Failure Samples** | Empty `data: []` (verified live on `AI801` `2026-12-18`) → `NO_RESULT`; `{"error":{"code":"invalid_access_key","message":"..."}}` → `INVALID_CREDENTIALS`; `rate_limit_reached`/`usage_limit_reached`/`daily_usage_limit_reached` → `RATE_LIMIT`; `https_access_restricted`/`function_access_restricted` → `CONFIG_OR_PLAN_RESTRICTED`; `validation_error` (preserving field keys only) → `SCHEMA_DRIFT` |

---

## 3. Independent Redacted Live Probe CLI

Run from repository root (`packages/operations/.venv` active or explicit Python path):

```powershell
# Dry-run without keys (prints SKIPPED_MISSING_ENV cleanly):
packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode both --env-file __none__.env --inspect-keys

# Probe train or flight independently with environment variables set:
packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode train --inspect-keys
packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode flight --any-flight --inspect-keys
```

Environment variables read (never printed or committed):
- Train: `TRAIN_API_KEY`, optional `TRAIN_API_BASE_URL`, `TRAIN_PROBE_NUMBER` (default `12919`), `TRAIN_PROBE_DATE`, `TRAIN_PROBE_DEST`
- Flight: `FLIGHT_API_KEY`, optional `FLIGHT_API_BASE_URL`, `FLIGHT_PROBE_IATA` (unset or `--any-flight` uses discovery `limit=1`), `FLIGHT_PROBE_DEST` (default `DEL`)
