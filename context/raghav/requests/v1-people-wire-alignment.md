# Contract Delta Proposal: `/v1` People & Session Wire Alignment

- **Proposer:** Raghav (`IrrelevantGuy69`)
- **Date (IST):** 2026-12-18 20:20 IST
- **Owners Tagged:** Ashmeet (`ASHMEET555` — `contracts/v1/`), `goel-raghav` (`Raghav-Code-dt` — `aws/src/api/app.py`)
- **Status:** Proposal only (no shared contract files edited by Raghav)

## Observed Wire Differences (`aws/src/api/app.py` vs `packages/operations/` + `web/src/people/`)

| Endpoint | Current C2/C3 `aws/src/api/app.py` | Current `packages/operations/` + `web/src/people/client.ts` | Proposed `contracts/v1/` Alignment |
| --- | --- | --- | --- |
| `POST /v1/sessions/exchange` | Request `{ "token": "..." }` → Response `{ sessionToken, role: "driver" \| "guest", actorId, weddingId, expiresAt (epoch int) }` | Request `{ "invitationToken": "..." }` → Response `{ token, role: "DRIVER" \| "GUEST", actorId, weddingId, groupId?, expiresAt (ISO string) }` | Standardize request key (`token` or accept both `token` / `invitationToken`) and response `ScopedSession` (`sessionToken`, uppercase `role`, `groupId`, ISO `expiresAt`), and document in `contracts/v1/`. |
| `GET /v1/me/pickup` | Raw DynamoDB items (`{ role, actorId, weddingId, revision, runs }` / `{ role, ..., group, run }`) | Allowlisted `DriverView` / `GuestView` from `operations.project()` | Have C4 API Lambda call `operations.project(snapshot, actor)` and return `DriverView` / `GuestView` so zero raw DB fields leak to guests. |
| `POST /v1/me/runs/{id}/actions` | Expects target state (`CONFIRMED`, `EN_ROUTE`, ...) and returns compact ack `{ weddingId, runId, state, commitment, runVersion, revision }` | Expects action verb (`CONFIRM`, `START_JOURNEY`, `ARRIVE`, `BOARD_GROUP`, `MARK_NO_SHOW`, `PICK_UP`, `COMPLETE`, `REPORT_ISSUE`) via `operations.transition()` and returns updated `DriverView` | Have C4 API Lambda validate via `operations.transition()` and return updated `DriverView` (preserving `409` stale revision/version and `422` pooled-boarding / `COORDINATOR_ACK_REQUIRED` gates). |
| `POST /v1/me/readiness` | `202 ACCEPTED_STUB` | Expects `{ status: "READY" \| "NEEDS_ASSISTANCE", expectedRevision, idempotencyKey }` → returns updated `GuestView` | Wire in C4/C5 with conditional DynamoDB update + `operations.project()`. |
| `GET /v1/me/inbox` | `{ actorId, messages: [...] }` | `{ items: InboxEntry[], nextCursor: string \| null, isMock: boolean }` from `operations.message()` | Standardize envelope on `{ items, nextCursor }` with `suppressed` flag for reassigned guests. |

## Fallback
While reconciliation lands in `contracts/v1/` and C4/C5, `web/src/people/mockApi.ts` (`defaultMockPeopleClient`) provides a self-contained G1 double matching `contracts/v1/wedding-101.json`.
