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
