# Ashmeet status

- Owner: Ashmeet
- Tasks: A2 and bounded A3
- Status: REVIEW
- Branch / base / contract: a/A2-allocation / bce369c / v1
- A1: Merged into main.
- A2: Local import preview validates group, cab and run rows. Initial allocation enforces seats, bags, readiness, wait limits, accessibility and compatible routes for explicit departures.
- A3 slice: G1 delay proposal keeps unaffected assignments and locked manifests. The coordinator shows the original and repaired timeline.
- Evidence: 10 dispatch tests passed, CLI reproduced G1, TypeScript and Vite production build passed, and Edge verified original, repair, two changed rows, explanation and reset.
- Dependencies and limits: Local bounded exact search conservatively reserves each cab and driver for one staffed run. Travel matrix, slot generation and CP-SAT remain pending. The UI uses a checked-in synthetic proposal. The local preview exposes no write endpoint, provider credentials or live records. Cloud authorization and versioned commits remain C-Type work.
- Next action: Review this slice, then complete the remaining A2 scheduling inputs and A3 integration.
