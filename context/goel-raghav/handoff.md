# Handoff — goel-raghav (`Raghav-Code-dt`)

## C3 Atomic Writes, Receipts, Outbox & Solver Stub (2026-12-18 19:27 IST)

- **Branch / Base SHA:** `dev/goel-raghav` (base `b744e8d`)
- **Region / Stack:** `ap-southeast-2` / `baraat-dispatch-staging` (`UPDATE_COMPLETE`)
- **Implemented & Verified:**
  - Consistent snapshot reads with pagination revision-stability recheck.
  - `TransactWriteItems` wrapper enforcing `<=100` actions, `<3.5 MB` payload, and no duplicate `(PK, SK)` targets.
  - Idempotency (`IDEMPOTENCY#<key>`, `409` on payload mismatch) and transactional `OUTBOX#<rev>#<recipient>#<kind>`.
  - `POST /v1/weddings/101/events` replaying `contracts/v1/arrival-updated.json` (+45 min on `T1`/`Mehta`) moves `G2` to `R2`/`Cab 02` (`stub: true`, `OPTIMAL_STUB`, `rev=2`).
  - `POST /v1/me/runs/R1/actions` enforces `expectedRevision`, `runVersion`, `driverId`, and state transitions (`409` on stale write, `200` on valid `CONFIRMED`).
  - Staging table `baraat-dispatch-staging` re-seeded to clean `WED#101` (`revision: 1`) after tests.
