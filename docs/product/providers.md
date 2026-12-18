# Provider Integration Specifications (R1–R5)

> **Status:** Live adapters implemented and independently probed in `packages/operations/` (`UrllibHttpClient`, `fetch_train`, `fetch_flight`, `PollingPlanner`, `live_probe.py`). Never commit real API keys, tokens, or unredacted payloads.
> - **RailRadar (`12919` → `NDLS`):** Live probe succeeded (`LIVE_SUCCESS`, remaining quota `498/500` monthly, `29/30` per-minute); future-`actualAt` & status-vs-delay parser fixes applied and regression-tested locally.
> - **Aviationstack (`6E246` → `DEL`):** Live probe succeeded (`LIVE_SUCCESS`, discovery mode `--any-flight --inspect-keys`, `baggageReady: false`, `isMock: false`); earlier `AI801` probe returned clean `NO_RESULT`. Confirmed `+00:00` local-wall-clock quirk fixed in R5 via `arrival.timezone` (`zoneinfo.ZoneInfo` + stdlib fallback).

---

## 1. Train Arrival Provider — RailRadar

| Field | Value |
| --- | --- |
| **Provider Name** | RailRadar (`railradar`) |
| **Default Base URL** | `https://api.railradar.in` (override via `TRAIN_API_BASE_URL`) |
| **Endpoint** | `GET /v1/trains/{number}/live` |
| **Authentication Scheme** | `Authorization: Bearer <TRAIN_API_KEY>` header (never pass `apiKey` in URL query string) |
| **Query Parameters** | `date=YYYY-MM-DD` (origin departure date), `haltsOnly=true`, `authoritative=false`, optional `stopSequence` |
| **Required Identifiers** | Train number, origin service date (`YYYY-MM-DD`), destination station code, optional `stop_sequence` for repeated station names |
| **Timezone** | RFC 3339 with `+05:30` (`Asia/Kolkata`) on wire; UTC internal storage; missing timestamps stay `None` |
| **Status Vocabulary** | `ON_TIME`/`RIGHT_TIME`/`RUNNING` → `ON_TIME`; `DELAYED`/`LATE` → `DELAYED`; `ARRIVED` → `ARRIVED`; `CANCELLED`/`PARTIALLY_CANCELLED` → `CANCELLED`; `DIVERTED` → `DIVERTED`; `RESCHEDULED` → `RESCHEDULED`; `SKIPPED`/`SKIPPED_STOP` → `SKIPPED_STOP`; `SCHEDULED` → `SCHEDULED` |
| **Error Mapping** | `401` → `INVALID_CREDENTIALS`; `403` (`HISTORICAL_NOT_INCLUDED` → `NO_RESULT`, else `FORBIDDEN`); `404` (`TRAIN_NOT_FOUND` → `NO_RESULT`); `422` (`TRAIN_NOT_RUNNING` → `TRAIN_NOT_RUNNING`); `429` → `RATE_LIMIT` |
| **Rate-Limit Headers** | `Retry-After` (int seconds or HTTP-date), `X-RateLimit-Limit-Month`, `X-RateLimit-Remaining-Month`, `X-RateLimit-Limit-Min`, `X-RateLimit-Remaining-Min`, `X-Request-Id` |
| **Polling Policy (`RAILRADAR_POLICY`)** | Conservative cadence (`180s` near arrival / `360s` normal / `1200s` far) because `429` responses still count against quota; reserves 10 monthly and 2 per-minute requests; stops completed trains via `PollingTracker` |
| **Test Service & Redacted Sample** | Wedding 101 Train `12301` (`NDLS`) in `packages/operations/fixtures/wedding_101_g1.json`; probe default `12919` |

---

## 2. Flight Arrival Provider — Aviationstack

| Field | Value |
| --- | --- |
| **Provider Name** | Aviationstack (`aviationstack`) |
| **Default Base URL** | `https://api.aviationstack.com/v1` (HTTPS is now supported on all Aviationstack plans, including free; overridable via `FLIGHT_API_BASE_URL`) |
| **Endpoint** | `GET /flights` |
| **Authentication Scheme** | Query param `access_key=<FLIGHT_API_KEY>` (strictly redacted from all errors, logs, URLs, and provenance) |
| **Query Parameters** | `flight_iata` (or `flight_number`), `arr_iata`, optional `flight_date` (omitted when `free_tier_mode=True` to avoid plan restrictions; filtered locally by `flight_date` + `arrival.iata`) |
| **Required Identifiers** | Operating service IATA (`AI801`), service date (`YYYY-MM-DD`), destination airport IATA (`DEL`); `flight.codeshared` deduplicated to operating flight |
| **Timezone** | ISO-8601 timestamps from `arrival.scheduled`, `arrival.estimated`, `arrival.actual`; missing values stay `None` (never substitute `0` delay or current time). **R5 confirmed fix:** Aviationstack live responses emit local airport wall-clock time suffixed with `+00:00` alongside `arrival.timezone` (e.g. `Asia/Kolkata`); `_normalize_aviationstack_dt()` in `providers.py` strips placeholder `+00:00` and applies `arrival.timezone` (`zoneinfo.ZoneInfo` + stdlib fallback table, recording `raw_provenance["timezoneNormalizedFrom"] = "arrival.timezone"`), keeping `isMock: true` explicit non-UTC fixtures untouched |
| **Status Vocabulary** | `scheduled` → `SCHEDULED`; `active` → `IN_FLIGHT`; `landed` → `ARRIVED` (`landedOnly=True`, `baggage_ready=False`); `cancelled` → `CANCELLED`; `diverted` → `DIVERTED`; `incident` → `INCIDENT` (immediate `ARRIVAL_EXCEPTION`) |
| **Error Mapping** | `invalid_access_key` → `INVALID_CREDENTIALS`; `rate_limit_reached`/`usage_limit_reached`/`daily_usage_limit_reached` → `RATE_LIMIT`; `https_access_restricted`/`function_access_restricted` → `CONFIG_OR_PLAN_RESTRICTED`; empty `data: []` → `NO_RESULT` (verified on `AI801` `2026-12-18`) |
| **Free-Tier Caveats & Polling (`AVIATIONSTACK_POLICY`)** | 100 req/month free-tier budget (`quota_reserve=5`); Aviationstack does **not** emit rate-limit quota headers (`rateLimitHeaders: {}`); `300s` near arrival / `900s` normal / `1800s` far; independent `CircuitBreaker` & `QueryDeduplicator` (including codeshare aliases) |
| **Test Service & Redacted Live Sample** | Wedding 101 Flight `AI-801` (codeshare `LH-5102`, `DEL` T3) in `packages/operations/fixtures/wedding_101_g1.json`. Redacted discovery live probe (`--any-flight --inspect-keys`, `6E246` → `DEL`): `serviceDate: 2026-12-19`, `status: SCHEDULED`, raw `scheduledAt: 2026-12-19T05:30:00+00:00` (`arrival.timezone` normalized to `+05:30` in R5), `estimatedAt: null`, `actualAt: null`, `baggageReady: false` (even with `data[].arrival.baggage` populated as `str`), `codeshareAliases: []`, `isMock: false`, `arrival.delay: null`, `departure.delay: int`, `data[].live: null`. |

---

## 3. Independent Redacted Live Probe CLI

Run from the repository root (`packages/operations/.venv` active or explicit Python path):

```powershell
# Dry-run without keys (prints SKIPPED_MISSING_ENV cleanly):
packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode both

# Probe train or flight independently with environment variables set (add --inspect-keys for redacted key paths/types only):
packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode train --inspect-keys
packages\operations\.venv\Scripts\python.exe -m operations.live_probe --mode flight --any-flight --inspect-keys
```

Environment variables read (never printed or committed):
- Train: `TRAIN_API_KEY`, optional `TRAIN_API_BASE_URL`, `TRAIN_PROBE_NUMBER` (default `12919`), `TRAIN_PROBE_DATE`, `TRAIN_PROBE_DEST`
- Flight: `FLIGHT_API_KEY`, optional `FLIGHT_API_BASE_URL`, `FLIGHT_PROBE_IATA` (unset or `--any-flight` uses discovery `limit=1`), `FLIGHT_PROBE_DEST` (default `DEL`)
