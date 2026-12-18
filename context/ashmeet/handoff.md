# Ashmeet handoff — A1

- Load contracts/v1/wedding-101.json for the initial board, arrival-updated.json for the canonical delay and expected-delay.json for its reference outcome. IDs and times are synthetic.
- Raghav can implement the Slots exports in web/src/shell.tsx from the people subtree. C-Type can implement Transport.loadBoard from the cloud subtree. Ashmeet owns registration.
- packages/dispatch/interfaces.py defines the planner protocol and controllable fixture clock. The board renders the initial manifest. Allocation and event processing are future tasks.
- Reproduce from the repository root with python -m pytest -q packages/dispatch. In web, run npm ci, npm run build and npm run dev. Open /, /driver and /guest.
