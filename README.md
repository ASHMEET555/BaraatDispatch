# BaraatDispatch

BaraatDispatch helps coordinators repair wedding pickup schedules when train delays, flight disruptions or vehicle outages affect guests. The local coordinator can replay changes against the synthetic wedding 101 fixture.

## Run the local coordinator

Use Python 3 and Node.js 20.19+ or 22.12+. From the repository root:

```sh
npm ci --prefix web
npm --prefix web run dev
```

Open the local URL Vite prints. The **Coordinator**, **Driver**, and **Guest** views share the wedding 101 demo in tabs of the same browser profile. Select **Apply +45 min fog delay** on the coordinator, then use **Start journey** and **Arrived** in the driver view. The guest sees the updated pickup instruction at Gate 4. **Arrivals** shows the simulated train and flight feeds. **Reset demo** returns the shared fixture to revision 1.

Open **Planner replay** to run the Python allocator separately. Choose **Race: driver starts first** to see Cab 02 lock and the planner retry on Cab 03. Planner replays leave the shared people demo unchanged.

```sh
python -m pip install pytest
python -m pytest -q packages/dispatch
python packages/dispatch/simulator.py driver-first
npm --prefix web run build
```

## How dispatch repair works

The Python planner filters explicit departures by readiness, wait limits, seats, luggage, accessibility and route compatibility. It freezes locked rosters, initially holds unaffected assignments, and expands the search when needed. It ranks plans by unserved priority groups, total unserved groups, changes to existing pickups, priority wait, total wait and staffed runs, in that order.

The React and Vite coordinator shows the resulting timeline diff and escalation details. The local simulator checks the board revision before each write, so a departure and repair based on the same revision cannot both commit. The dispatch suite covers both write orders and checks 50 seeded fixtures against independent exhaustive enumeration.

The simulator is development-only. It uses an in-memory store and a bounded exact search over fixture departures. The AWS planner still uses a fixture proposal stub for commits, and the web app currently uses the local people transport. Live integration status is tracked in the [team handoffs](context/).

See the [submission write-up and evidence review](docs/dispatch/a9-write-up.md) for decisions, credits and release checks.

## Owners and structure

| Owner | Paths and responsibilities |
| --- | --- |
| Ashmeet | Repository coordination, `contracts/v1/`, `packages/dispatch/`, the coordinator dashboard and simulator in `web/`, and `docs/dispatch/`. Owns dispatch, optimization and replanning. |
| Raghav-Khandelwal | Train and flight adapters and normalization in `packages/operations/`, driver, guest and Warm Wait flows in `web/src/people/`, `tests/browser/`, and `docs/product/`. |
| Raghav-Goel | Infrastructure, authentication, deployment, cloud integration and monitoring in `aws/`, `.github/workflows/`, `web/src/cloud/`, and `docs/cloud/`. |

Each owner maintains their own directory under `context/`. See the [execution plan](plan.md) for detailed ownership and task IDs and the [research brief](docs/BaraatDispatch_Full_Research.md) for product context.

## Onboarding

1. Accept the GitHub invitation if applicable and clone the private repository.
2. Read [AGENTS.md](AGENTS.md), the plan and the team status files.
3. Fetch `origin`, then create a task branch from your owner's development branch using the plan's naming convention. Use a separate worktree for each agent.
4. Track progress and handoffs in your context directory and integrate through pull requests.

### Local live arrivals

Set `TRAIN_API_KEY` and `FLIGHT_API_KEY` in the ignored repository-root `.env` to enable a manual provider capture. Run the following only when you want to spend one request per provider.

```sh
python web/server/capture-arrivals.py
```

The capture uses the existing RailRadar and Aviationstack adapters. Open **Arrivals** in the dev server to see the saved results and capture time. Refreshing the page reads the saved snapshot. Wedding 101 simulations are still shown in a separate section and use their own fixture data.

## Custom wedding workspace

Open the site root for the interactive landing page. **Explore Wedding 101** starts the guided rehearsal at /coordinator. **Create your wedding** opens the builder at /workspace. Add a fleet, families and coordinator desks, then generate and save the itinerary. Browser saves are visible across tabs on the same origin. Coordinator, Driver, Guest and Arrivals inside the workspace are planning projections. Guest Warm Wait stays in effect until a driver confirms arrival through an operational workflow.

The itinerary takes scheduled arrivals in IST, adds ten minutes to reach the gate, and respects passenger seats, bag slots, accessible vehicles, departure windows and estimated round-trip travel time. It pools compatible families when capacity allows and lists unresolved families for coordinator review. Arrivals are based on the coordinator's schedule.

For connected workspaces, build the web app with the SAM outputs ApiBaseUrl, CognitoClientId and AwsRegion as VITE_API_BASE_URL, VITE_COGNITO_CLIENT_ID and VITE_AWS_REGION. The SAM stack must include this branch's workspace routes and allow the Amplify origin. A coordinator signs in with an existing Cognito account that has a permanent password. Save to AWS persists the workspace to DynamoDB. To open it on another device, use the saved workspace URL, sign in with the owning account and load the latest cloud revision. A coordinator can generate one-hour, read-only pickup links scoped to an individual driver or family after saving. Send these links only to the intended recipient.

## Arrival intelligence and road map

Open a saved wedding and use **View as → Arrivals** or **Map**. Use destination codes in parentheses, such as Jaipur Junction (JP) or Jaipur Airport (JAI). Supply the operating date when it differs from the destination arrival date, especially for overnight trains. Provider checks run on demand and present a timestamped observation for coordinator review. Applying an observation or saving a manual change updates the workspace revision and recalculates pickup projections, including scoped role links on refresh. Cancelled and diverted journeys wait for coordinator review. Apply an override after confirming the replacement pickup details.

For local provider lookups set TRAIN_API_KEY and FLIGHT_API_KEY in the ignored root .env. AWS uses the existing SSM parameters. Both lookup environments count attempts, cache shared identities, and suppress repeated checks for 15 minutes. The monthly counters apply to this feature and this environment. Keep the legacy poller disabled while sharing limited provider keys.

In Map, enter the coordinates for your station, airport and venue. Choose a hub, pickup and travel direction, then request a road route. The default New Delhi / The Ashok corridors were captured from OSRM and are bundled. Live road lookups and OpenStreetMap tiles require connectivity. Estimated route playback follows road geometry. The opt-in location button displays the current browser's last reading on that device. It does not publish it to other people.

References: https://project-osrm.org/docs/v5.24.0/api/ , https://leafletjs.com/reference.html , https://operations.osmfoundation.org/policies/tiles/

## Presentation entry points

The landing page links directly to Map, Arrivals and the pickup board before setup. Ananya & Aryan is a prefilled Delhi workspace stored in the browser when opened. Existing custom weddings remain in the same browser profile and origin. The local capture is served from the ignored .env.arrivals.json file, and matches journeys by provider mode, service, operating date and destination. A saved capture is timestamped and labeled separately from a new live check.
