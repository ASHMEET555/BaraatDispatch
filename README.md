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
