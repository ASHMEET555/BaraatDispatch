# BaraatDispatch

**Disruption-aware pickup planning for weddings**

BaraatDispatch gives coordinators a shared pickup schedule, drivers a vehicle-specific roster, and families a clear place to wait. It combines train and flight observations with capacity-aware planning and real driving routes.

### [Visit the BaraatDispatch website →](https://staging.d3fh0i41stzxlu.amplifyapp.com/)

[Features](#features) · [Quick start](#quick-start) · [Architecture](#aws-architecture) · [Verification](#verification)

![BaraatDispatch website walkthrough](docs/dispatch/BaraatDispatch_Walkthrough.gif)

## Features

| Area | What it does |
| --- | --- |
| **Wedding workspace** | Set up a wedding, pickup hubs, fleet, families, and coordinator desks. Add or edit records, generate an itinerary, and save it in the browser or to AWS when connected. |
| **Coordinator** | Review the cab timeline, pickup gates, venue ETAs, and families who need attention. Record a delay, early arrival, cancellation, diversion, gate change, or manual override. |
| **Driver and Guest** | See vehicle-specific rosters and family-specific pickup details. The original Wedding 101 practice workspace demonstrates boarding, no-shows, issue reporting, and **Warm Wait**, which releases a family to the gate after the driver confirms arrival. |
| **Arrivals** | Group families sharing a train or flight. Check RailRadar or Aviationstack on demand, review the timestamped observation, and apply a change to the schedule when appropriate. |
| **Map** | View Leaflet maps with OpenStreetMap tiles, OSRM road geometry, driving distance, and estimated duration. Pick a hub and travel direction, or preview a cab moving along the road. |
| **Planning Lab** | Compare a selected wedding's schedule before and after a delay or cancellation without saving changes. The original Wedding 101 replay also covers driver and planner write-order races. |

### Try a complete workflow

1. Open **Coordinator** and choose a saved wedding, open an example, or create a wedding.
2. Try **Ishaan & Meera Wedding** for 16 vehicles, 24 guests, four coordinators, and eight arrival groups.
3. Open **Arrivals** to see how families sharing a service are grouped. Use **Planning Lab** to compare a delay before applying a real update.
4. Open **Map** and switch between New Delhi Railway Station, Hazrat Nizamuddin, Anand Vihar Terminal, and Delhi Airport.
5. Open **Coordinator**, **Driver**, or **Guest** without selecting a wedding to try the original interactive Wedding 101 panels below the overview.

## Quick start

Use **Python 3.12+** and **Node.js 20.19+ or 22.12+**. From the repository root:

```sh
npm --prefix web ci
npm --prefix web run dev -- --host 127.0.0.1 --port 5192 --strictPort
```

Open [http://127.0.0.1:5192](http://127.0.0.1:5192). The example workspaces and bundled Delhi road routes require no arrival-provider credentials. OpenStreetMap tiles require internet access. Reuse the same browser profile and local address to keep browser-saved weddings visible.

### Train and flight lookups

For local development, set `TRAIN_API_KEY` and `FLIGHT_API_KEY` in the ignored repository-root `.env`. Keep credentials on the server. In AWS, the API reads them from SSM Parameter Store.

A journey is identified by mode, normalized service number, operating date, and destination code. Enter the operating date explicitly for an overnight journey when it differs from the arrival date. Shared caching and a **15-minute cooldown** suppress repeated checks. The workspace lookup budgets are **500 RailRadar** and **100 Aviationstack** attempts per month per environment. The scheduled poller is configured separately.

The Arrivals view distinguishes saved observations from new checks. An optional local capture writes a redacted snapshot for later display. Running this command spends up to one request per configured provider.

```sh
python web/server/capture-arrivals.py
```

## AWS architecture

![BaraatDispatch AWS architecture showing Amplify, Cognito, API Gateway, Lambda, EventBridge, DynamoDB, notification delivery, and monitoring](docs/dispatch/BaraatDispatch_AWS_Architecture.png)

| Path | How it works |
| --- | --- |
| **App access** | Amplify hosts the React, Vite, and TypeScript app. Cognito authenticates coordinators, and API Gateway routes requests to Lambda. Connected workspace saves use owner-scoped DynamoDB records with revision checks. Expiring pickup links expose limited driver or guest projections. |
| **Arrival ingestion** | The workspace API uses the shared Python provider adapters for manual checks. The separately configured EventBridge poller can publish `ARRIVAL_UPDATED` events to the planner. SSM supplies provider secrets. |
| **Planning and state** | A shared Python layer packages dispatch and operations. DynamoDB stores plan revisions, decisions, idempotency records, and notification outbox items. |
| **Notifications and monitoring** | DynamoDB Streams triggers notification processing for outbox inserts. Failed processing can reach the SQS dead-letter queue. CloudWatch logs and alarms support operations. The SAM stack can configure an AWS Budgets alert. |
| **Routing** | OSRM supplies driving geometry, distance, and duration. Leaflet renders the geometry over OpenStreetMap tiles. Bundled Delhi corridors and cached routes reduce repeated lookups. |

For a connected deployment, use the SAM outputs to set `VITE_API_BASE_URL`, `VITE_COGNITO_CLIENT_ID`, and `VITE_AWS_REGION` before building the web app. Configure the API's allowed origin for the Amplify site. See the [SAM template](aws/template.yaml) and [deployment runbook](docs/cloud/deployment-runbook.md).

### AWS service flow

```mermaid
flowchart TD
    WEB["Amplify Hosting (React + Vite + TS)"] -->|Cognito JWT / Scoped Bearer| APIGW["API Gateway HTTP API v2 (/v1/*)"]
    APIGW --> HEALTH["HealthFunction (GET /v1/health)"]
    APIGW --> API["ApiFunction (Coordinator, Workspaces & People Routes)"]
    API --> DDB["DynamoDB Single Table (WED#101, INVITE#, WORKSPACE#)"]

    SCHED["EventBridge Schedule (PollerScheduleState: DISABLED/ENABLED)"] --> POLLER["PollerFunction (packages/operations)"]
    POLLER -->|SSM Keys| EXT["RailRadar & Aviationstack / MockHttpClient"]
    POLLER -->|ARRIVAL_UPDATED| BUS["Amazon EventBridge (default bus)"]
    BUS --> PLANNER["PlannerFunction (packages/dispatch)"]
    PLANNER -->|TransactWriteItems + 3x Jitter Retry| DDB

    DDB -->|Streams Filter: INSERT OUTBOX#| NOTIFIER["NotificationFunction (ReportBatchItemFailures)"]
    NOTIFIER -->|Dedup PutItem| DDB
    NOTIFIER -->|Failed after 3 retries| DLQ["SQS NotificationDlq"]

    CW["CloudWatch (7d Logs, 3 Alarms, $10/mo Budget)"] --> API
    CW --> PLANNER
    CW --> DLQ
```

### Dispatch and workspace flow

```mermaid
flowchart TD
    FIX["v1 board, arrival event and expected result"] --> EXACT["Python dispatch allocator"]
    EXACT --> REPLAY["Deterministic replay and acceptance benchmark"]
    REPLAY --> EVIDENCE["Coordinator decision evidence"]
    WEB["Landing and wedding picker"] --> W["Selected wedding workspace"]
    W --> PLAN["Custom itinerary planner"]
    PLAN --> VIEWS["Coordinator, Driver, Guest, Arrivals and Map"]
    W --> LAB["Planning Lab compares a copied schedule"]
    W --> LOCAL["Browser storage and local development services"]
    W --> API["Authenticated AWS workspace API"]
    API --> DB["DynamoDB workspace versions and scoped role links"]
    DB --> PROJ["Python itinerary and authorized pickup projections"]
    API --> INTEGRATION["Shared provider cache and road routes"]
    INTEGRATION --> FEEDS["Raghav's RailRadar and Aviationstack adapters"]
    INTEGRATION --> ROUTE["OSRM road geometry and durations"]
    FEEDS --> REVIEW["Coordinator reviews and applies an observation"]
    REVIEW --> W
    ROUTE --> VIEWS
```

<details>
<summary>Provider ingestion and role views</summary>

```mermaid
flowchart TD
  RR["RailRadar API (Train)"] --> HTTP["UrllibHttpClient (Stdlib, Redact Secrets, Retry-After)"]
  AS["Aviationstack API (Flight)"] --> HTTP
  HTTP --> AD["providers.py (fetch_train / fetch_flight, TZ & Future-ATA Guards)"]
  AD --> POL["polling.py (PollingPlanner & Independent SourceHealth)"]
  AD --> NORM["normalize.py (ETA-U..ETA+U Window, Slack & Hysteresis)"]
  NORM --> LAYER["AWS SharedPackagesLayer (PollerFunction & PlannerFunction)"]
  TR["transitions.py & projections.py (Optimistic Concurrency, Issue Handoff, Scoped Inbox)"] --> LAYER
  LAYER --> APIGW["API Gateway /v1 Routes & DynamoDB"]
  APIGW <-->|"/v1 no-store, no-referrer, 429 cooldown"| CLIENT["HttpPeopleApiClient (web/src/people/client.ts)"]
  CLIENT --> UI["DriverPage, GuestPage Warm Wait, ArrivalHealth (EN/HI 113/113)"]
  MOCK["MockPeopleApi (Lazy Local G1 Double, Harness Only)"] -.->|"when BASE_URL unset"| UI
  PW["tests/browser Playwright (T06-T10, T16, capture:demo)"] --> UI
  PW -->|"BASE_URL staging"| APIGW
```

</details>

## How planning works

There are two planning paths. The **custom itinerary planner** pools compatible families at the same hub and gate, checks seats, luggage and accessibility, and reserves enough time for a vehicle to return before its next pickup. It flags unassigned families for review. A coordinator can compare the effect of a disruption in Planning Lab before editing the saved plan.

The **Python dispatch repair engine** searches candidate departures under a node budget. It protects locked rosters and ranks feasible schedules by priority-family coverage, overall coverage, changes to existing assignments, wait, and staffed runs. Replay records explain why an assignment changed or why a pickup needs review. Revision checks protect against a driver departure and a planner update committing from the same snapshot.

> **Deployment boundaries:** The scheduled AWS planner still uses a fixture proposal for commits after invoking the dispatch preview. Custom driver and guest pickup links are read-only itinerary projections. Map positions are schedule estimates. Device location is opt-in and remains on the requesting device.

## Verification

Run from the repository root after installing the dependencies. Keep the Vite server running on port 5192 for the workspace smoke test.

```sh
python -m pip install pytest boto3
npm --prefix tests/browser ci
python -m pytest -q packages/dispatch packages/operations web/server
python -m unittest discover -s aws/tests -q
npm --prefix web run build
npm --prefix tests/browser test
node web/tests/workspace-smoke.mjs
```

To inspect planner metrics or reproduce a race:

```sh
python packages/dispatch/acceptance.py --budget 50000
python packages/dispatch/simulator.py driver-first
```

The feature integration recorded **144 Python tests**, **21 AWS unit tests**, and mobile workspace smoke checks at **360×640**, **390×844**, and **1280×800**. The standalone people suite recorded **23 passing browser tests**. Automated provider tests use doubles and spend no live quota. Local results cover the tested build. Cloud validation follows the deployed revision.

[Dispatch acceptance matrix](docs/dispatch/a8-acceptance.md) · [Raw benchmark evidence](context/ashmeet/evidence/a8-dispatch.json) · [People browser evidence](docs/product/r6-browser-evidence.md)

## Repository guide

| Path | Contents |
| --- | --- |
| [`web/`](web/) | Landing page, wedding setup, role views, arrival groups, maps, and Planning Lab |
| [`packages/dispatch/`](packages/dispatch/) | Dispatch allocator, repair, replay, acceptance benchmark, and decision evidence |
| [`packages/operations/`](packages/operations/) | Provider adapters, normalization, polling, and role projections |
| [`contracts/v1/`](contracts/v1/) | Workspace API contract, board fixtures, and arrival event examples |
| [`aws/`](aws/) | SAM infrastructure, API and worker Lambdas, deployment scripts, and tests |
| [`tests/browser/`](tests/browser/) | Playwright harness and role workflow tests |
| [`docs/`](docs/) and [`context/`](context/) | Research, verification evidence, ownership, and handoffs |

## Team

| Contributor | Responsibilities |
| --- | --- |
| [Ashmeet](https://github.com/ASHMEET555) | Dispatch contracts, allocation and repair, coordinator and workspace UI, decision evidence, arrival and map integration |
| [Raghav Khandelwal](https://github.com/IrrelevantGuy69) | Train and flight adapters, normalization, driver and guest workflows, Warm Wait, and browser QA |
| [Raghav Goel](https://github.com/Raghav-Code-dt) | AWS infrastructure, authentication, persistence, event routing, hosting, deployment, and monitoring |

[Project research](docs/BaraatDispatch_Full_Research.md) · [Technical write-up and credits](docs/dispatch/a9-write-up.md) · [Execution plan](plan.md) · [Contributor instructions](AGENTS.md)
