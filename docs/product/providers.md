# Provider Integration Specifications (R1)

> **Status:** Redacted template — live provider names, base URLs, and credentials are not yet injected. Never commit API keys, tokens, or unredacted payloads here.

## 1. Train Arrival Provider

| Field | Value |
| --- | --- |
| **Provider Name** | `[REDACTED_TRAIN_PROVIDER]` |
| **Base URL** | Injected via `TRAIN_API_BASE_URL` (no browser keys) |
| **Authentication Scheme** | Header / Query token via `TRAIN_API_KEY` (injected by C-Type in Lambda) |
| **Required Identifiers** | `trainNumber`, `originServiceDate` (`YYYY-MM-DD`), `destination` station code, optional `stopSequence` |
| **Timezone** | `Asia/Kolkata` (`+05:30`) on wire / UTC internal storage |
| **Status Vocabulary** | `ON_TIME`, `DELAYED`, `ARRIVED`, `CANCELLED`, `RESCHEDULED`, `SKIPPED_STOP`, `UNKNOWN` |
| **Timestamp Quality** | Track `observedAt` separately from `receivedAt`; stale feeds (`>= 30 min`) widen uncertainty and cannot confirm arrival |
| **Quotas & Caching** | Deduplicate shared service queries (`QueryDeduplicator`), bounded retries with `Retry-After` + jitter, independent `CircuitBreaker` |
| **Test Service** | Wedding 101 / G1 Train `12301` (`NDLS`, `2026-12-19T05:00:00+05:30`) via `MOCK_TRAIN_API` |

### Redacted Samples
See `packages/operations/fixtures/wedding_101_g1.json` (`redactedTrainSample`).

---

## 2. Flight Arrival Provider

| Field | Value |
| --- | --- |
| **Provider Name** | `[REDACTED_FLIGHT_PROVIDER]` |
| **Base URL** | Injected via `FLIGHT_API_BASE_URL` (no browser keys) |
| **Authentication Scheme** | Header / Query token via `FLIGHT_API_KEY` (injected by C-Type in Lambda) |
| **Required Identifiers** | `operatingService` (canonicalized from codeshares), `serviceDate` (`YYYY-MM-DD`), `destination` airport code |
| **Timezone** | RFC 3339 with offset on wire; display in `Asia/Kolkata` |
| **Status Vocabulary** | `ON_TIME`, `DELAYED`, `ARRIVED`, `CANCELLED`, `DIVERTED`, `RESCHEDULED`, `UNKNOWN` |
| **Timestamp Quality** | Landing (`ARRIVED`) does **not** establish `baggageClaimReady` or guest readiness; `terminalChanged` and `divertedTo` emit `ARRIVAL_EXCEPTION` |
| **Quotas & Caching** | Independent `CircuitBreaker` and `QueryDeduplicator` from train adapter; stop polling completed services |
| **Test Service** | Wedding 101 Flight `AI-801` (codeshare alias `LH-5102`, `DEL` T3) via `MOCK_FLIGHT_API` |

### Redacted Samples
See `packages/operations/fixtures/wedding_101_g1.json` (`redactedFlightSample`).
