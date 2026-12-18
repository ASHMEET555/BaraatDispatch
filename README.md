# BaraatDispatch

BaraatDispatch is an intelligent wedding logistics and real-time guest transportation orchestration platform for Indian winter weddings. This repository contains the Phase 0 scaffold.

## Planned features

- Repair pickup schedules when train and flight arrivals change.
- Use Warm Wait to keep guests indoors until their driver confirms arrival.
- Minimize changes to confirmed pickups during replanning.
- Protect active journeys from conflicting driver and planner actions.
- Explain assignment changes and infeasible pickups to coordinators.

## Approved stack

- Web — React, TypeScript, Vite, Tailwind CSS, shadcn/ui, Motion and TanStack Query.
- Dispatch and operations — Python, OR-Tools CP-SAT for dispatch, pytest and Playwright for browser tests.
- Cloud — AWS SAM, Amplify, Cognito, API Gateway, Lambda, DynamoDB and Streams, EventBridge, and CloudWatch.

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
