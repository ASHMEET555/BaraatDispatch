# BaraatDispatch submission write-up

Winter fog and vehicle outages can turn a wedding pickup schedule into a chain of phone calls. BaraatDispatch gives the coordinator a timeline that repairs affected pickups and explains who moves, which journeys stay locked, and which families still need help. Warm Wait gives riders a scoped path from indoor waiting to pickup.

## How it works

Provider observations feed the operations layer. The planner filters candidate departures by route, readiness, maximum wait, accessibility, and seat and luggage capacity. It preserves active-driver commitments, tries a small repair first, then widens the search if needed. Its objective prioritizes service coverage and minimum disruption ahead of waiting time. Where travel data is absent, it reserves each driver and cab for one staffed run.

The decision panel uses constraint-based explanations. It traces each attempt to a fixture event and board revision, then displays the committed choice and concrete limits for alternatives. For Mehta, Cab 01 departs 40 minutes before readiness, Cab 02 has enough seats and bags with a 10-minute wait, and Cab 03 is a 20-minute option. If Cab 02 starts first, its roster locks and the successful retry selects Cab 03. A rejected write retains its receipt without publishing its proposed assignment.

The explanation is derived directly from planner constraints and the published roster. Alternatives hold the other groups fixed, and timeouts carry no claim about the best route. A collapsible details panel offers keyboard access and a short live status announces results. The design uses the explanation accuracy and knowledge limits principles from [NISTIR 8312](https://doi.org/10.6028/NIST.IR.8312) and the [W3C status message technique](https://www.w3.org/WAI/WCAG22/Techniques/aria/ARIA22.html).

## Evidence review

| Review step | Evidence to retain | Owner |
| --- | --- | --- |
| Reproduce the local decision | Git SHA, fixture and event ID, source revision, committed revision, solver status, choices and limits | Ashmeet |
| Check both driver/plan write orders | Revision sequence, locked roster, rejected write receipt and single published assignment | Ashmeet locally, goel-raghav in staging |
| Verify visible instructions | Coordinator, driver and guest agree on one deployed revision. Confirm recipient isolation and duplicate suppression. | Raghav and goel-raghav |
| Review the release materials | Match the deployed SHA, write-up and video. Redact credentials, session links, provider payloads and guest data. | All three before submission |

Run `python packages/dispatch/simulator.py driver-first` from the repository root for the local evidence object. A successful write has a resulting revision. A stale, duplicate, or timed-out attempt records the observed revision and leaves the resulting revision empty. The existing [A8 acceptance matrix](a8-acceptance.md) records coverage, wait and disruption metrics.

This write-up covers the executable fixture. The coordinator currently starts in demo mode and AWS still commits through the proposal stub on the reviewed main branch. The release evidence therefore requires the real cloud proposal and a deployed three-session run. The evidence panel is local development functionality.

## Credits

| Contributor | Work |
| --- | --- |
| Ashmeet Singh Sandhu (@ASHMEET555) | Dispatch, fixtures, coordinator, simulator, acceptance and evidence |
| Raghav Khandelwal (@IrrelevantGuy69) | Train and flight operations, Warm Wait, driver and guest experiences, browser validation |
| Raghav Goel (@Raghav-Code-dt) | AWS infrastructure, authentication, transactions, notifications and staging verification |

Python, pytest, React, TypeScript, Vite, Playwright, GitHub, and AWS SAM support implementation and verification. RailRadar and Aviationstack supply the arrival integrations. OpenAI Codex assisted implementation, tests, and documentation. GitHub Copilot provided PR review feedback. Dispatch explanations come from the constraint checks and fixture data.
