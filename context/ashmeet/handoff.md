# Ashmeet handoff — A2 and A3 slice

Run from the repository root.

```text
python -m pytest -q packages/dispatch
python packages/dispatch/preview.py
python packages/dispatch/preview.py path/to/board.json
python packages/dispatch/preview.py --fixture-delay
npm --prefix web run build
npm --prefix web run dev
```

Open the coordinator and select **Preview 45-minute delay**. Mehta moves from Cab 01 to Cab 02 and is ready at 05:55. The other groups keep their assignments. Select **Show original schedule** to reset.

The import preview accepts the wedding 101 board JSON shape. An invalid import prints row errors and exits nonzero. A valid import returns a proposed manifest and explicitly lists unserved groups. It leaves the input file untouched. The CLI caps reads at 1 MiB, and the allocator returns TIMEOUT when it exhausts its search budget.

The fixture replay test checks that the browser's checked-in proposal matches the Python result. It also covers Cab 03 fallback and escalation when both alternatives are locked. See status.md for remaining A2 and A3 work.

## A4–A6 local simulator batch

From the repository root:

```text
python -m pytest -q packages/dispatch
python packages/dispatch/simulator.py driver-first
python packages/dispatch/simulator.py planner-first
npm --prefix web run build
npm --prefix web run dev
```

Open the coordinator in the local Vite server, choose a simulation and select **Run simulation**. Each replay starts from wedding 101 revision 1. Reset restores the original UI. The dev-only endpoint runs a named Python fixture without a shell, checks loopback and request origin, and caps execution time and output.

- Driver first: Cab 02 locks with Kapoor on revision 2. The stale proposal is rejected, then Mehta moves to Cab 03 on revision 3.
- Planner first: Mehta moves to Cab 02 on revision 2. The stale departure is rejected.
- Duplicate: one revision increment. Stale telemetry: zero increments.
- Dense fog, breakdown and excess luggage can produce pickup escalations with seat, bag and deadline details. A search timeout publishes no planner revision.
- Oracle: seed values 0–49 vary seats required, bags and wait limits. The tests independently enumerate candidate assignments, then compare the lexicographic objective. G1 independently checks 81 complete combinations.

The race store is in-memory and per replay. C-Type owns the DynamoDB write path, scopes, receipts and outbox. Raghav's latest people work remains separate. The local replay does not exercise AWS or verify cloud authorization.

## A7 planner repair

The merged allocator failed to import because the budget guard was outside the function. The fix distinguishes a search that finishes on its final budget unit from one with an unexplored branch. An unproven incumbent returns TIMEOUT and publishes no planner revision.

All 75 existing dispatch tests passed. The two new budget-edge tests brought the total to 77. The production build passed. Headless Edge verified the delay, both race orders, reset and reduced motion. With the reduced-motion rule removed in the test page, only the two changed rows animated.

The README documents the local rehearsal and planner objective. goel-raghav owns replacing the AWS proposal stub and verifying both race orders in staging. Ashmeet owns shell registration after v1 wire alignment.

## A8 dataset and evidence

The shared G1 fixture is preserved. The second fixture, contracts/v1/wedding-overnight.json, covers 15 families across eight departures. Run python packages/dispatch/acceptance.py --help for the five cases, or run it without arguments for the measured greedy comparison. The T01–T05 and T17 checks are in docs/dispatch/a8-acceptance.md. The raw run is in evidence/a8-dispatch.json.

The allocator now rejects malformed timestamp and boolean fields. With a board clock it also excludes past unlocked departures and preserves locked manifests. The local simulator passed driver-first and duplicate replay checks. No AWS or people modules were edited.

## A9 decision evidence and submission review

Open docs/dispatch/a9-write-up.md for the write-up, credits, and evidence review matrix. In the local coordinator, run the driver-first fixture and expand Review decision evidence. Verify that the stale planner attempt has no resulting revision and Cab 03 appears only on the committed retry. Use the duplicate and timeout cases to verify non-write evidence.

Raghav has merged the R6 audit (PR #16). His harness passes local T16; staging T16 remains a shared check. goel-raghav has C1–C5 merged, with C6/C7 work visible in PR #11. The deployed evidence depends on goel-raghav connecting the real proposal and on agreeing the v1 browser wiring with Raghav. This batch changes only the fixture evidence, coordinator display, and Ashmeet-owned documentation.

## Integration checkpoint

A9 merged to main at 4a4621a. dev/ashmeet was fast-forwarded to the same revision. Future Ashmeet task PRs should target dev/ashmeet for review and be promoted to main separately.

See [A9 verification](evidence/a9-verification.md), [decision evidence scope](decisions/a9-evidence-scope.md), and the [staging rehearsal request](requests/staging-rehearsal.md).

## People shell integration

- Scope: Ashmeet owns app registration, coordinator controls, local preview and shell theme. Raghav's latest pushed work at 08033c8 was already in dev/ashmeet. No branch merge or changes under web/src/people, AWS, cloud or operations were required.
- The coordinator, DriverPage, GuestPage and ArrivalHealth share Raghav's local people transport. The browser profile shares demo revisions across tabs. Coordinator actions use the existing fixture delay and feed scenarios. Driver issues surface as pending review. The app preserves the roster and guest assignment until a real transfer is supported. Real Python solver replays and decision evidence are available at /simulator and leave shared demo state unchanged.
- Verification: Production build, 106 dispatch tests, 37 operations tests, 23 people browser tests and the integrated shell smoke passed. The shell smoke checks all routes at 390 px, token scrubbing, guest scope, delay and arrival convergence, exactly one guest pickup instruction, pending issue without roster transfer, flight rate limit, planner isolation, and blocking a delay after the roster locks.
- Staging remains the next shared checkpoint. Agree on the v1 wire and attach the real cloud adapters separately.

Reproduce the app and browser smoke from the repository root.

```sh
npm ci --prefix web
npm ci --prefix tests/browser
npm --prefix web run dev -- --host 127.0.0.1 --port 5186 --strictPort
# In a second terminal
node web/tests/shell-smoke.mjs
```

## Local provider feed integration

The Arrivals dashboard displays sanitized RailRadar and Aviationstack snapshots read from an ignored local cache. The one-shot Python capture uses the existing operations probes, with one attempt per provider and one Aviationstack discovery result. The dev endpoint never calls providers. A fresh capture is an explicit CLI action.

Verified one live response per provider: RailRadar 12919 DELAYED, Aviationstack IX2226 SCHEDULED. Reloading Arrivals repainted both cards without browser requests leaving loopback. The dev server denied direct .env access, cross-origin snapshot reads, and writes to the snapshot endpoint. The wedding 101 views still use their original fixtures.
