# BaraatDispatch | Three-person delivery plan

**Winter Hacks · 18–20 December 2026 · IST · Review draft v1**

**Start here.** Ashmeet initializes the repository and invites the team. All three owners start in parallel against the examples below. Each cell is an independent work package. Rows are integration checkpoints, never a queue of handoffs. No implementation, credentials, deployments or tests are assumed complete.

## 1. Parallel work board

| Shared window | Ashmeet · A · dispatch and coordinator | Raghav · R · arrivals and people | C type · C · all AWS and integration | Evidence to compare |
|---|---|---|---|---|
| Fri 18, 15:30–17:00 | A1 Publish shared skeleton, v1 examples, controllable clock and solver interface. Render timeline fixture. | R1 Inspect both provider contracts privately. Make redacted samples and render driver and guest routes against local data. | C1 Choose region, check account limits and budget, create SAM baseline, identity and storage design. Smoke-test a stub endpoint. | Each owner can load wedding 101 independently. Same IDs, revision and times. |
| Fri 17:00–20:00 | A2 Validate groups, cabs and runs. Build initial allocation, capacity checks and manual import preview. | R2 Implement separate train and flight clients, normalization, readiness events and driver transition rules. | C2 Deploy API Gateway, authorizer, Lambda entry points, DynamoDB and secret injection. Seed isolated demo tenant. | One valid schedule, two normalized records, one authenticated cloud read. |
| Fri 20:00–22:30 | A3 Implement local repair, ranking, constraint explanations and timeline diff. | R3 Connect freshness, manual corrections, Warm Wait and scoped mobile cards to local API doubles. | C3 Implement consistent reads, versioned atomic writes, event receipts and outbox. Package actual solver or contract stub. | Replay +45 min. Compare the proposed repair with the expected manifest. Mark stub runs explicitly. |
| Sat 19, 09:00–12:00 | A4 Add all simulator events, scope expansion, fallback and locked-run tests. | R4 Complete live polling policies, source health UI, English/Hindi copy and offline recovery. | C4 Integrate real Python packages, scheduled ingestion, event routing, planner retries and driver commands. Deploy Amplify preview. | At least one real train and flight lookup attempted independently. Stage a full repair with synthetic data. |
| Sat 12:00–15:00 | A5 Build decision history, escalation, metrics and reproducible race controls. | R5 Complete confirmations, driver issue flow, inbox, role isolation tests and simultaneous browser actions. | C5 Enable Streams consumer, recipient deduplication, retry handling, tracing and test-only race barrier. | Both write orders, zero stale instructions, one recipient-scoped update per change. |
| Sat 15:00–19:00 | A6 Run seeded comparisons, brute-force oracle and difficult capacity cases. Polish change animations. | R6 Run browser journeys, denied access, provider faults and mobile accessibility. Capture user-flow footage. | C6 Run cloud contention, replay and failure tests. Check IAM, throttles, alarms, costs and rollback. Capture AWS footage. | Integrated release candidate. Each owner files findings for the relevant writer. |
| Sat 19:00–21:00 | A7 Fix planner defects, prepare README and technical narrative. | R7 Fix client/provider defects and assemble rough video. | C7 Fix cloud defects, document deployment and exercise reset. | Record first complete rehearsal even if optional work remains. |
| Sun 20, 09:00–13:00 | A8 Verify metrics, solver limits and final dataset. | R8 Verify fresh browser, both languages and both live adapters. | C8 Rehearse clean deployment, recovery and safe demo environment. | Freeze features at 13:00. Record exact build, config and actual passing tests. |
| Sun 13:00–17:00 | A9 Finish writeup, credit authors and tools, review evidence. | R9 Edit final video under three minutes, captions and signed-out playback check. | C9 Verify deployed revision, sanitize logs, review public assets and keep rollback ready. | Public repo, writeup and video agree with the same version. |
| Sun 17:00–21:00 | A10 Captain checks team details and submits once after team approval. | R10 Independent review of links, mobile UX and video playback. | C10 Verify public app health, save release configuration and prepare post-event cleanup. | Target submission by 21:00 IST. Keep receipt. Official close is Sunday midnight IST. |

Times are planning targets. Shift the first window to actual kickoff. Protect the Sunday buffer. If one owner finishes early, pull the next task in that column, add tests or review another lane read-only. Never take over another person's paths silently.

### Five outcomes and their owners

| Outcome | A produces | R produces | C produces | Acceptance |
|---|---|---|---|---|
| Disruption-aware dispatch | Candidate runs, solver and timeline | Live normalized arrivals and readiness | Trigger, persistent snapshot and execution | Delay changes a feasible assignment end to end |
| Warm Wait | Waiting limits, urgency indicator | Indoor waiting, driver arrival, guest instructions | Private access and durable status | Guest sees meeting point on confirmed arrival |
| Minimal disruption | Repair objective and before/after comparison | Suppression of insignificant feed noise | Revision checks and committed changes | Unaffected confirmed groups stay put in fixture |
| Driver commitment protection | Frozen manifests and replanning | Legal actions and stale-screen recovery | Atomic arbitration and conflict tests | Both race orders preserve one valid roster |
| Explainable decisions | Reason codes, alternatives and coordinator panel | Plain-language recipient messages | Revision history and delivery receipts | Reasons match actual constraints, rejected plans stay private |

## 2. Repository blueprint for Ashmeet's initialization agent

Start from an empty repository. Create only neutral scaffolding, interface examples, owner boundaries and test entry points. The team supplies all implementation in its own directories. This plan authorizes no push or deployment.

| Path | Sole writer | Contents |
|---|---|---|
| /plan.md, /AGENTS.md, /README.md, /.gitignore, /.github/CODEOWNERS | A | Plan, repo-wide rules, overview, ignored secrets and owner mapping after handles are known |
| /contracts/v1/ | A | OpenAPI, JSON schemas, error catalog, canonical samples, frozen clock and expected results |
| /web/ except the two subtrees below | A | React + TypeScript + Vite, Tailwind, shadcn/ui, Motion, TanStack Query, shell, router, shared components, coordinator, simulator, package manifest and lockfile |
| /web/src/people/ | R | Driver, guest, arrival-health widget, copy, locale dictionaries, scoped client behavior |
| /web/src/cloud/ | C | Cognito session adapter, hosted config and authenticated transport |
| /packages/dispatch/ | A | Pure Python planner, validation, local in-memory store, simulator, benchmarks and pytest suite |
| /packages/operations/ | R | Pure Python provider adapters, freshness, readiness, transition rules, recipient projections and pytest suite |
| /tests/browser/ | R | Standalone Playwright package, browser fixtures, screenshots and its own lockfile |
| /aws/, /.github/workflows/ | C | SAM, packaging, handlers, event bindings, CI, cloud test harness, deployment and rollback |
| /docs/dispatch/, /docs/product/, /docs/cloud/ | A, R, C respectively | Each writes only their matching folder. Include evidence, known issues and release notes. |
| /context/ashmeet/, /context/raghav/, /context/c-type/ | Matching owner only | status.md, handoff.md, requests/, decisions/ and evidence/ |

Use separate Python package manifests and local environments. C assembles both packages into the deployment build from pinned versions. A maintains web dependencies. R and C request additions through their own context folder. Put specific CODEOWNERS patterns after broader ones. Code review assignments alone do not enforce edit boundaries. C adds a changed-path CI check. Never commit credentials, private payloads, real ticket images, personal phone numbers or session links.

**Day-zero interfaces.** A supplies typed route slots for DriverPage, GuestPage, ArrivalHealth, a neutral transport interface and demo fixture loader. A keeps placeholder implementations in the shell, outside R and C folders. R and C export matching symbols from their own entry points. A owns registration. Each lane can use a standalone harness until wiring lands. C supplies a single cloud entry point per operation and imports domain packages without editing them.

### Rules to include in the future root AGENTS.md

- Determine your assigned name and task ID before edits. Read this plan, v1 schemas, all three status files, relevant handoffs and current Git status. Treat missing progress as unknown. Do not claim completed work from a plan.
- Use one working tree per agent and branches named a/A3-repair, r/R3-warm-wait or c/C3-commit. When a remote exists, fetch origin and inspect changes since your last recorded base. Preserve local changes. Never force-push, discard another agent's work or include unrelated formatting.
- Write only your lane. No second implementation of a teammate's domain logic. Stubs must be explicitly marked, replaceable and tested against shared examples. Production must reject demo-only controls.
- Update your own status at start, each meaningful checkpoint, blocker and end of session. Sync at least hourly while active and immediately after a breaking discovery. Publish handoffs through the agreed shared branch or team channel once sharing is authorized. Local files alone are invisible to teammates.
- If blocked, record the missing input, tagged owner, sample request, expected result and fallback. Continue against a fixture or another owned task. The recipient acknowledges in their own handoff. Do not edit the requester's log.
- Only A changes shared contracts. R or C proposes a delta in their requests folder. A checks both consumers, publishes additive fields first, preserves old examples and records migration timing. Breaking changes require a new version and explicit acknowledgment by all three.
- Each PR states task ID, base revision, touched contracts, tests, evidence, fallback and rollback. One teammate reviews read-only. Merge compatible slices independently after checks. Only C deploys. Only the team captain submits. No agent sends messages externally, spends money or publishes without authorization.

**Copy this progress format into each owner's status file during initialization.** A may seed the empty templates before ownership begins. All tasks start TODO.

~~~text
Owner / task / state: TODO | ACTIVE | BLOCKED | REVIEW | VERIFIED
Updated IST / branch / base SHA / tested SHA / contract version:
Completed and observable behavior:
Files changed / commands run / pass-fail counts / evidence path:
Environment: fixture | local | AWS staging | live provider
Dependency or decision needed / owner / fallback being used:
Next independent task / integration check / known limits:
~~~

VERIFIED requires reproducible evidence at the promised boundary. A local unit test cannot close an AWS integration task. Record failing tests as failures. Never put API keys in the progress files.

## 3. Architecture and execution boundaries

~~~mermaid
flowchart TD
    UI["Coordinator, driver and guest web app"] --> API["API Gateway and scoped auth"]
    API --> CMD["Command and query Lambdas"]
    CLOCK["EventBridge Scheduler"] --> POLL["Provider Lambda"]
    POLL --> FEED["Train and flight adapters"]
    FEED --> INGEST["Normalize and validate"]
    CMD --> INGEST
    INGEST --> DB["DynamoDB revision and events"]
    DB --> STREAM["DynamoDB Streams"]
    STREAM --> BUS["EventBridge repair events"]
    BUS --> PLAN["Planner Lambda with CP-SAT"]
    PLAN --> TX["Conditional transaction"]
    CMD --> TX
    TX --> DB
    STREAM --> MSG["Notification Lambda"]
    MSG --> INBOX["Private inbox"]
    API --> INBOX
~~~

**Read path.** Amplify serves the app. Coordinator uses Cognito. Driver and guest invitations exchange short-lived, revocable, high-entropy tokens for role-scoped access. C validates tenant, entity, role and expiry on every request. R supplies allowlisted response fields. Use no-store private responses. Strip invitation tokens from browser history, logs and referrers. Poll active screens every 2–5 seconds with revision checks and backoff when hidden. This does not control paid provider polling.

**Write path.** C authenticates and derives actor identity, loads a consistent snapshot and invokes the relevant pure package. R validates real-world transitions. A validates schedule feasibility. C commits state changes and increments the wedding revision atomically. A provider observation that changes planning inputs persists with a repair request. Show pending repair until settled. Track source freshness separately from the last successful plan.

**Event path.** Filter stream records by type. Only new repair requests start planning. Only new outbox records start delivery. Plan commits, inbox writes and receipts must never recursively trigger planning. Coalesce superseded revisions. Assign each input a stable event ID and each repair its own operation ID. Persist delivery attempts and reconcile stranded pending requests. Support a Step Functions wrapper for load, solve, validate, commit and bounded reload if time permits. Keep one authoritative commit path.

**Cloud ownership.** C owns all AWS SDK calls, IAM, infrastructure, region selection, secrets, Lambda layers or container images, release pipelines, API authorizers, Streams, EventBridge, optional SNS, Amplify, CloudWatch and cost controls. R writes provider HTTP clients with injected credentials and A writes a solver without cloud dependencies. Neither requires an AWS account.

## 4. Shared contract v1

Use opaque string IDs, integer passenger and bag counts, integer minutes for solver arithmetic, RFC 3339 instants with offsets on the wire, UTC storage and Asia/Kolkata display. Keep scheduled, estimated, actual, observed and received times distinct. A missing value is unknown. Never substitute zero delay or current time for missing source data.

| Record | Required meaning |
|---|---|
| Wedding | weddingId, timezone, revision, active plan ID, simulation namespace, policy version |
| Arrival | arrivalId, mode, provider, service number, service date, destination code, scheduled time, estimate or unknown, status, observation time, provenance |
| Group | groupId, arrivalId, origin meeting point, destination, people, bags, assistance needs, priority, maxWaitMin, predicted readiness, confirmed readiness if known |
| Cab | cabId, driverId, usable seats excluding driver, bag capacity, accessibility, location, availability window, status, version |
| Run | runId, cabId, driverId, origin, destination, departure, expected finish, turnaround, group IDs, commitment, state and version |
| Decision | decisionId, source revision, resulting revision, triggering event, affected IDs, previous and new assignment, reason codes, alternatives, estimated waits, solver status |
| Outbox | logical message ID, recipient scope, revision, change kind, attempt count, delivery state and timestamp |

### Canonical input for every agent

~~~json
{
  "schemaVersion": 1,
  "eventId": "demo-101-delay-17",
  "weddingId": "101",
  "type": "ARRIVAL_UPDATED",
  "source": "SIMULATOR",
  "observedAt": "2026-12-19T04:45:00+05:30",
  "receivedAt": "2026-12-19T04:45:02+05:30",
  "payload": {
    "arrivalId": "T1",
    "mode": "TRAIN",
    "serviceDate": "2026-12-19",
    "destination": "NDLS",
    "scheduledAt": "2026-12-19T05:00:00+05:30",
    "estimatedAt": "2026-12-19T05:45:00+05:30",
    "status": "DELAYED",
    "sequence": 17
  }
}
~~~

T1 belongs to the Mehtas. With ten minutes to reach the meeting point, expected readiness moves from 05:10 to 05:55. The sequence is optional for providers that do not publish one.

### Public operations

All paths below are relative to /v1. C implements routing and access. A owns schema definitions and coordinator calls. R owns people-facing calls. Every mutation carries an idempotency key. User changes include expectedRevision and runVersion where relevant. Derive wedding and person scope from authorization and reject mismatches.

| Method and path | Input and output | Authorized caller |
|---|---|---|
| GET /weddings/{id}/board | revision, groups, cabs, runs, feed health, exceptions, pending repair | Coordinator |
| POST /weddings/{id}/imports | groups, runs, vehicles and dryRun flag. Return row errors or committed revision | Coordinator |
| POST /weddings/{id}/events | manual change, override expiry, reason and revision. Return eventId and processing state | Coordinator |
| GET /weddings/{id}/decisions | paginated reason history with before and after | Coordinator |
| POST /weddings/{id}/simulations | scenario, seed, reset or barrier action. Return isolated session ID | Authorized demo coordinator only |
| POST /sessions/exchange | invitation token to scoped session | Invited guest or driver |
| GET /me/pickup | role-specific current assignment, last sync and next legal action | Driver or guest |
| POST /me/runs/{id}/actions | action, runVersion and expectedRevision. Return authoritative state | Assigned driver |
| POST /me/readiness | ready or needs assistance and expectedRevision | Own guest group |
| GET /me/inbox | cursor and recipient-only committed updates | Authenticated recipient |

Use 200 for completed actions, 202 for pending work, 400 for malformed data, 401 for expired session, 403 for forbidden actions, 404 for inaccessible resources where existence is private, 409 for stale version or reused key with different payload, 422 for invalid business input, 429 for throttling and 503 for temporary outage. Return code, safe message, traceId, retryable and currentRevision where authorized. A valid but unserved family belongs in the plan's exception list.

### Package interfaces

| Owner | Stable callable shape | Consumer |
|---|---|---|
| A | solve(snapshot, event, policy, clock) returns proposal containing baseRevision, changedRuns, unserved, reasons and solverStatus | C planner and A local harness |
| A | validate(snapshot, proposal) returns violations with entity IDs | C before commit |
| R | fetch_train(query, client) and fetch_flight(query, client) return observations or typed faults | C poller |
| R | normalize(observation, previous, policy, clock) returns accepted event or ignored reason | C ingress |
| R | transition(snapshot, actor, command) returns state patch or typed rejection | C command handler |
| R | project(snapshot, actor) and message(committedDiff, recipient) return scoped fields | C query and notification handlers |

Never transmit raw provider credentials or unredacted payloads to the planner. Generate TypeScript and Python checks from the same schema or validate against the same fixtures. A owns canonical expected data. R and C keep negative tests in their own directories.

## 5. Ashmeet's engineering scope

**Allocation.** Build a finite list of departures from existing runs and available vehicle slots. Use a versioned travel-time matrix with pickup, drop-off, repositioning and turnaround. Unknown travel time blocks that candidate. Check both driver and vehicle overlaps. For the first release, pool only compatible pickup points and destinations. Preview invalid imports with row numbers and retain the previous plan on failure.

**CP-SAT.** Use a binary variable per group and feasible run. Each group has exactly one assignment or an explicit unserved flag. Enforce seat, bag, accessibility, family integrity, time windows and locked manifests. Never schedule before readiness. Measure projected wait from expected readiness and actual wait from confirmed readiness. If already overdue, show the breach and request intervention instead of resetting the timer.

**Repair.** Begin with affected groups and competing runs. Freeze unrelated confirmed assignments initially, then expand the search if a local solution leaves a group unserved. Keep active journeys immutable. Optimize in order for unserved priority groups, total unserved groups, confirmed changes, priority wait, total wait and vehicle cost. Use stable IDs for final ties. Fix an objective as optimal only when proven. Set a solve budget and record timeouts separately from infeasibility. Validate feasible incumbents. If no valid result is available, retain valid commitments and escalate unresolved groups.

**Explanations.** Emit WAIT_LIMIT, BAG_CAPACITY, SEAT_CAPACITY, ACCESSIBILITY, DRIVER_LOCKED, OVERLAP, STALE_SOURCE or NO_FEASIBLE_RUN with actual limits and calculated values. Distinguish a feasible alternative ranked lower from an impossible one. Do not invent an explanation when the solver times out.

**Coordinator UX.** Show arrivals and data age on the left, time-scaled vehicle rows in the center, exceptions and alternative decisions on the right, audit history below. Display pending and committed states separately. Animate changed blocks only. Use ivory #F8F6F1, navy #14283F and saffron #D89532 with text labels and keyboard navigation. Include add/edit group, cab outage, assistance request, manual correction, contact action and escalation resolution.

## 6. Raghav's engineering scope

**Two independent live integrations.** For each provider document the base URL, authentication scheme, required identifiers, timezone, status vocabulary, timestamp quality, quotas, allowed caching, test service and redacted success/failure sample. The team has keys. Provider names and response formats are unconfirmed. Share secrets privately with C for injection. No browser API keys. Never use a successful train call as evidence for flight integration.

- Match trains by number, origin service date and destination stop. Handle overnight travel, repeated station names, rescheduling, skipped stops and cancellation.
- Match flights by operating service, service date and destination airport. Deduplicate codeshares. Treat diversion, terminal changes and cancellation as explicit exceptions. Landing does not establish baggage collection or readiness.
- Deduplicate shared service queries. Use bounded timeouts, capped backoff with jitter, Retry-After where provided and independent circuit breakers. C configures invocation frequency to each provider's actual allowance. Stop polling completed services. Distinguish invalid credentials, no result, rate limit, network failure and schema drift.
- Reject stale or duplicate observations by source and service. Do not compare sequence numbers across providers. Keep manual overrides authoritative until cleared or expired. Never overwrite confirmed readiness with an estimate. If feeds disagree, surface the conflict and preserve the last trusted information.
- Estimate readiness from arrival plus configurable exit buffer. Widen an explicitly heuristic range with age and optional weather input. Show source and last update. Within slack update the estimate only. For marginal uncertain crossings require two consecutive observations. Immediately raise confirmed violations, cancellations, early readiness or vehicle failure. A stale feed alone cannot confirm arrival.

**Driver flow.** ASSIGNED → CONFIRMED → EN_ROUTE → ARRIVED → PICKED_UP → COMPLETED. Protect the roster at EN_ROUTE. Record per-group boarding for pooled trips. Close only after every group is boarded or explicitly resolved. Driver issues on active journeys require coordinator acknowledgment and a documented handoff. Never silently move onboard passengers. Disable repeat taps and reconcile with server state after reconnect. A 409 requires refresh and a fresh user decision for changed instructions.

**Guest flow.** Show expected arrival, waiting indoors, readiness confirmation, vehicle at meeting point and pickup completion. Show an instruction to approach only when the current driver has confirmed the correct meeting point for that group. Suppress outdated messages after reassignment. Provide Hindi and English, large controls, contact fallback, visible stale state and no other family's details. Record actual outdoor waiting only if there is an explicit timestamp. Otherwise report readiness-to-pickup wait.

## 7. C type's AWS engineering scope

- Keep one staging environment and isolated synthetic demo sessions. Restrict IAM per function and store provider secrets in a managed secret store. Restrict CORS, rate-limit public routes, redact logs, set retention and configure budgets. Publish only nonsecret endpoint, region, config version, build SHA and health status in the cloud handoff.
- Use wedding partition WED#101 with META, PLAN, GROUP#, CAB#, RUN#, ARRIVAL#, EVENT#, REPAIR#, DECISION# and OUTBOX# records. Use revision-checked consistent reads, including protection against changes during pagination. Exclude unrelated telemetry from schedule revision churn.
- All scheduling writers check and advance one revision, including driver actions. Also guard run version, actor and allowed state. Put conditions on the same update as the change. Never target the same item twice in one transaction. Atomically persist changes, decision, receipt and outbox. Bound transactions to 100 actions and 4 MB. Exceeding limits must fail safely before publishing a partial plan.
- For a stale planner read, reload and solve again up to three attempts with jitter, then flag pending intervention. For stale driver commands return 409. Inspect transaction cancellation reasons. Do not retry invalid payloads or permission failures blindly. A duplicate operation returns the recorded result.
- Streams can redeliver records. Use a stable message key per wedding, revision, recipient and change type. Conditionally create inbox entries. Ignore obsolete revisions. Use partial batch failure reporting, bounded retries, failed-event storage and replay. External delivery can duplicate unless the provider supports idempotency. Treat the private inbox as authoritative.
- Package OR-Tools in a matching Lambda runtime and architecture. Smoke-test native imports and cold starts. Track solve duration, end-to-end latency, conflict count, pending repair age, provider failures and outbox lag with trace IDs. Revert to the previous compatible build if the smoke test fails. Never restore a stale snapshot over live driver actions.
- Demo race barrier is server-side, isolated, short-lived and disabled outside synthetic sessions. An abandoned pause expires safely. Reset creates a new session generation so late events cannot change a fresh run.

## 8. Integration tests and acceptance evidence

### Golden fixture G1

19 December, NDLS to one hotel, all seats exclude drivers. Simulated clock starts at 04:45 IST. Cab 01 departs the station at 05:15 with four seats and four bag slots. Cab 02 departs at 06:05 with seven seats and five slots. Cab 03 departs at 06:15 with four seats and four slots. Starting a journey means driving toward the pickup point.

| Group | People / bags | Ready | Wait cap | Initial cab |
|---|---|---|---|---|
| Sharma, priority | 2 / 1 | 05:05 | 20 min | 01 |
| Mehta | 2 / 2 | 05:10 then 05:55 | 30 min | 01 |
| Kapoor | 4 / 3 | 06:00 | 30 min | 02 |
| Gill | 2 / 2 | 06:10 | 30 min | 03 |

**Expected results.** Holding Cab 01 until 05:55 gives Sharma a 50-minute wait. Cab 02 gives Mehta a ten-minute wait and uses six seats and all five bag slots. Cab 03 gives a 20-minute wait. Of 81 complete group assignments, two work after the delay. Only Cab 03 remains for Mehta if Cab 02 locks its original roster. If both alternatives lock, escalate a two-seat, two-bag pickup by 06:25. No new run is available in this fixture.

### Test matrix

| ID and owner | Exercise | Required result |
|---|---|---|
| T01 A | Enumerate G1 and compare CP-SAT after delay and locks | Exact feasible counts and preferred assignments above |
| T02 A | Early readiness, exact wait boundary, one minute late, midnight rollover | Inclusive limits, correct service day, no negative waits |
| T03 A | Too many bags, wheelchair mismatch, large family, zero seats, malformed import | Reject impossible candidates and explain missing resource |
| T04 A | Same driver across cabs, back-to-back journeys, missing reposition time | No impossible overlaps or assumed zero-duration travel |
| T05 A | +160 minutes, surprise group, pre-departure breakdown, solver timeout | Repair or honest unresolved status without dropping a group |
| T06 R | Train and flight success, malformed payload, 401, 429, 5xx, timeout | Independent health, bounded traffic and manual recovery |
| T07 R | +8 minutes within slack on a separate fixture, jitter, stale feed, duplicate and older updates | No assignment churn or stale overwrite |
| T08 R | Diversion, cancellation, terminal change, duplicate codeshare and manual override expiry | Correct exception and provenance, no phantom arrival |
| T09 R | Driver offline, double tap, delayed reconnect, wrong gate, partial boarding and no-show | No false success, stale instruction or premature completion |
| T10 R | Guest opens another link scope, expired session, small screen, Hindi, keyboard-only | No cross-family fields, clear recovery, usable controls |
| T11 C | Pause planner, commit driver start, resume planner | Stale transaction rejected, Cab 03 selected, no rejected-plan outbox |
| T12 C | Commit planner first, then send old driver action | 409 and refreshed manifest. No departure on stale roster |
| T13 C | Two coordinators, duplicate event, interrupted worker, duplicate stream, delayed older inbox entry | Single logical mutation, durable recovery, newest message remains current |
| T14 C | Cross-tenant API, expired token, demo command in production, oversized transaction | Denied or safely rejected, no partial write or leaked data |
| T15 C | Deploy, cold start, retry exhaustion, rollback, reset with late events | Observable failure, intact commitments, isolated demo generation |
| T16 R | Three browser sessions against the same deployed build | Coordinator, driver and guest agree on latest committed pickup |
| T17 A | Replay identical scenarios against greedy and repair planners | Report coverage, wait and disruption together with solver status |

Run negative tests only on authorized isolated fixtures. A owns 50–100 seeded comparisons and small-instance enumeration. R owns browser recordings and redacted live-provider evidence. C owns 100+ contention trials covering both orderings, atomic reads and persistent results. Each retains tested SHA, seed, environment, timings, pass count and failures. Separate cold and warm p50/p95. Target typical repair under two seconds. Report actual values. Zero double bookings, capacity breaches, active reassignment, private-data exposure and duplicate visible replay messages are release criteria.

## 9. Optional capacity and fallback decisions

All five defining features, AWS integration, simulator and both provider adapters remain in scope. Preserve working independent flows when one external service fails. Clearly label replay, manual and live modes. A simulator pass is not a live integration pass.

| Extension | A | R | C |
|---|---|---|---|
| Weather uncertainty | Consume bounded uncertainty in previews | Weather adapter and source age | Scheduling, secret and caching |
| Workflow visualization | Expose solver phase timings | Show pending state | Step Functions and execution evidence |
| Ticket ingestion | Import validation | Review extracted fields and require confirmation | Private S3, Textract, optional Bedrock extraction and deletion |
| Navigation and communication | Travel matrix adapter | Consent, opt-out and UI | Approved GPS, SMS or WhatsApp integration and delivery monitoring |

Only pull extensions after the core rehearsal passes. If behind, cut optional integrations, ornamental animation and extra charting first. Keep deterministic decisions authoritative. Weather, OCR and uncertain feeds can propose inputs. They cannot authorize driver transitions, override confirmed readiness or bypass constraints.

## 10. Demo and release handoff

| Video time | Evidence | Owner |
|---|---|---|
| 0:00–0:20 | Grandparents ready, shared pickup, fog delay | R |
| 0:20–0:45 | Original timeline and waiting limit | A |
| 0:45–1:20 | Inject +45 minutes, show alternatives and one changed family | A |
| 1:20–1:50 | Driver wins the race, rejected stale write and revised Cab 03 assignment | C |
| 1:50–2:10 | Private Warm Wait page before and after confirmed arrival | R |
| 2:10–2:35 | Real AWS trace, transaction revision and measured test results | C with A's recorded metrics |
| 2:35–2:50 | Return to both families and show final pickup status | R |

R assembles one recording. A verifies the story matches the tested revision. C checks footage for credentials and personal data. Include a live provider health example if verified. Keep injected delays visibly marked as simulated.

**Captain's checklist.** Verify all three registrations and student verification status, repository history within the event, public README, reproducible setup, synthetic fixtures, credits and licenses, AI tool disclosure, short writeup and a public or unlisted YouTube link under three minutes. Check all links signed out. Submit once and record the receipt. Keep the demo available through judging subject to budget and remove unused resources afterward.

**Definition of done.** Every mandatory task has evidence or a disclosed gap. The deployed app can replay G1 from a clean session, recover from a conflict, handle an impossible pickup and explain its decision to someone outside the team. No unmeasured performance claims, hidden stubs or fabricated delivery confirmations.
