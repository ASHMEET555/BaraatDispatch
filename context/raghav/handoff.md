# Handoff

## 2026-12-18 19:12 IST — Raghav (R1, R2, R3 on `dev/raghav`)

### Ready to wire for Ashmeet (`A`)
- Inspected `origin/dev/ashmeet` (`9f17cf0`, A1) read-only:
  - `web/src/people/index.ts` exports `DriverPage`, `GuestPage`, and `ArrivalHealth` with **zero required props** (`ComponentType<{}>`), matching `Slots` in `web/src/shell.tsx`:
    ```ts
    import { DriverPage, GuestPage, ArrivalHealth } from "./people";
    ```
  - `web/src/people/mockApi.ts` uses the exact synthetic IDs from `contracts/v1/wedding-101.json` (`101`, `Sharma` `G1`, `Mehta` `G2`, `Kapoor` `G3`, `Gill` `G4`, `Cab 01`–`Cab 03`, `R1`–`R3`, `D1`–`D3`, `T1`, `T2`, `F1`, `F2`).
  - Both `DriverPage` and `GuestPage` support EN/HI toggle, Warm Wait progression, per-group pooled boarding, `Roster Locked` state, `409` conflict recovery, and `MOCK / SIMULATED` badges.
  - Note: Once merged with `web/package.json`, please run `npm ci && npm run build` in `web/` to verify strict `tsc --noEmit` across `src/people/`.

### Ready to wire for C-Type (`C`)
- **Python (`packages/operations/`):** Pure Python (`baraat-operations`, zero AWS SDK dependencies) exporting `fetch_train`, `fetch_flight`, `normalize`, `transition`, `project`, `message`, `PollingTracker`, `CircuitBreaker`, `QueryDeduplicator`, and `RetryPolicy`.
- **People HTTP Client (`web/src/people/client.ts`):** `createHttpPeopleClient(baseUrl)` implements `PeopleTransport` against:
  - `POST /v1/sessions/exchange` (`{ invitationToken }` → `ScopedSession`)
  - `GET /v1/me/pickup` → `DriverView | GuestView`
  - `POST /v1/me/runs/{id}/actions` (`Idempotency-Key` header + `runVersion`, `expectedRevision`)
  - `POST /v1/me/readiness` (`Idempotency-Key` header + `status: "READY" | "NEEDS_ASSISTANCE"`, `expectedRevision`)
  - `GET /v1/me/inbox?cursor=...` → `InboxResponse`
- Invitation tokens are extracted from `?token=` / `#token=` and stripped immediately via `window.history.replaceState` (`cache: "no-store"`, `referrerPolicy: "no-referrer"`).
- **Contract delta noted from `origin/main` (`b744e8d`, C2 `aws/src/api/app.py`):**
  - `POST /v1/sessions/exchange`: C2 reads `{ "token": "..." }` and returns `{ sessionToken, role: "driver" | "guest", actorId, weddingId, expiresAt }`, whereas `web/src/people/client.ts` currently sends `{ "invitationToken": "..." }` and expects `{ token, role: "DRIVER" | "GUEST", ... }`.
  - `GET /v1/me/pickup` & `GET /v1/me/inbox`: C2 currently returns raw DynamoDB items (`{ role, actorId, weddingId, revision, runs }` / `{ actorId, messages }`); will align when C4 wraps `operations.project()` / `operations.message()` and `contracts/v1/` OpenAPI is published.

