# A8 dispatch acceptance

The overnight dataset models 15 synthetic families and eight cabs across NDLS and DEL. It spans midnight in IST, uses a UTC observation in the delay case, and includes wheelchair requirements and locked runs. Wedding 101 remains the shared integration fixture.

## Release checks

| Plan check | Approval condition | Local result |
| --- | --- | --- |
| T01 | G1 has two feasible complete assignments out of 81. Locking Cab 02 selects Cab 03. | Passed for the bounded Python search. |
| T02 | Pickup wait is nonnegative, the wait cap is inclusive, and dates and offsets are respected. | Passed across midnight and an equivalent UTC instant. An unlocked past departure is excluded when the fixture clock is supplied. |
| T03 | Seat and bag sums fit the cab. Accessible groups use suitable cabs. Malformed imports produce row errors. | Passed. The accessible-cab outage leaves G10 and G11 unserved with no invalid pickup. |
| T04 | No staffed runs share a driver or cab in the absence of travel data. Locked rosters stay intact. | Passed under the current one-run reservation rule. Timed reuse awaits a travel matrix. |
| T05 | Unserved groups are explicit. A timeout publishes no planner proposal. | Passed, including zero budget, the 100-unlocked-group limit, and the existing timeout regression cases. |
| T17 | Compare identical inputs with both methods and report coverage, disruption, wait and latency. | Five named comparisons passed with zero capacity violations, double bookings, locked roster changes, or invalid pickups. Both methods were also checked on 50 seeded inputs against the oracle. |

## How metrics are calculated

- Wait in minutes is the elapsed time from readiness to departure. Mean guest wait is the sum of wait × passengers divided by the assigned passenger count on unlocked runs. Priority wait uses only priority passengers in that denominator. Locked and unserved groups are excluded from wait averages.
- Coverage counts assigned and unserved groups. Assignment changes count groups whose run ID changes, including a move to or from unassigned. Changed rosters count runs whose group set changes.
- Greedy processes groups in readiness order with stable ID ties, taking the earliest remaining feasible departure. The repair planner ranks by priority coverage, overall coverage, existing assignments, wait and staffed runs.
- Warm timings measure the solver in one Python process. Cold timings include starting a new Python process and loading the fixture. The p95 is the nearest-rank sample, with five cold and ten warm observations per case and method.

In the midnight-delay case, greedy changed two assignments and repair changed one. Both left one group unserved. Assigned guest wait averaged 13.21 versus 12.64 minutes. In the past-departure case, repair also saved one change with the same coverage. Across the five cases, repair warm p95 was at most 2.553 ms, and cold process p95 was at most 169.14 ms on this machine. These are fixture timings.

The [raw run](../../context/ashmeet/evidence/a8-dispatch.json) used Python 3.13, the default 50,000-node budget, and the allocator, runner, and dataset blobs recorded below.

- Allocator `5939654e6b7e402668d10c64e7d9f8db967c8ba3`
- Runner `3de465f5cd9e3aead993a45e2fb2d9a006256386`
- Dataset `e48a77cc4dc79d34955316b0cd0b8804f472ac61`

## Reproduce

```sh
python -m pytest -q packages/dispatch
python packages/dispatch/preview.py contracts/v1/wedding-overnight.json
python packages/dispatch/acceptance.py --case midnight-delay
python packages/dispatch/acceptance.py --case accessible-cab-outage
python packages/dispatch/acceptance.py --case locked-capacity
python packages/dispatch/acceptance.py --case past-departure
python packages/dispatch/acceptance.py
```

The release rule treats an exhausted search as a timeout even if it visited a feasible assignment. This preserves the distinction between feasibility and proven optimality described in the [OR-Tools solver status reference](https://developers.google.com/optimization/cp/cp_solver). A future CP-SAT adapter can set a time limit and report its solver status separately. [OR-Tools solver limits](https://developers.google.com/optimization/cp/cp_tasks)
