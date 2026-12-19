"""Reproducible dispatch acceptance cases and local T17 metrics."""

import argparse
import json
import math
import platform
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

from allocation import instant, preview

FIXTURES = Path(__file__).resolve().parents[2] / "contracts/v1"
CASES = ("overnight", "midnight-delay", "accessible-cab-outage", "locked-capacity", "past-departure")


def load_case(name):
    """Apply a named disruption to a fresh copy of the overnight board."""
    board = json.loads((FIXTURES / "wedding-overnight.json").read_text(encoding="utf-8"))
    if name == "midnight-delay":
        board["groups"][1]["readyAt"] = "2026-12-19T18:32:00Z"  # 00:02 IST next day
    elif name == "accessible-cab-outage":
        board["cabs"][5]["available"] = False
    elif name == "locked-capacity":
        board["runs"][5]["state"] = "EN_ROUTE"
        board["groups"][8]["readyAt"] = "2026-12-20T00:02:00+05:30"
    elif name == "past-departure":
        board["clock"] = "2026-12-20T00:00:00+05:30"
        board["runs"][0]["state"] = "EN_ROUTE"
    elif name != "overnight":
        raise ValueError(f"Unknown acceptance case {name}")
    return board


def measure(board, proposal):
    """Audit the manifest and calculate wait over assigned, unlocked groups."""
    if proposal["status"] != "READY":
        return {"status": proposal["status"]}
    groups = {g["groupId"]: g for g in board["groups"]}
    cabs = {c["cabId"]: c for c in board["cabs"]}
    assigned, drivers, vehicles = set(), set(), set()
    wait_total = priority_wait = rider_count = priority_count = 0
    capacity = overlaps = locked_changes = invalid_pickups = changed_runs = 0
    for run in board["runs"]:
        ids = proposal["assignments"][run["runId"]]
        locked = run.get("locked") or run.get("state") in {"EN_ROUTE", "ARRIVED", "PICKED_UP", "COMPLETED"}
        changed_runs += set(ids) != set(run["groupIds"])
        locked_changes += bool(locked and set(ids) != set(run["groupIds"]))
        if not ids and not locked:
            continue
        cab = cabs[run["cabId"]]
        overlaps += run["driverId"] in drivers or run["cabId"] in vehicles
        drivers.add(run["driverId"])
        vehicles.add(run["cabId"])
        capacity += (sum(groups[gid]["people"] for gid in ids) > cab["seats"]
                     or sum(groups[gid]["bags"] for gid in ids) > cab["bags"])
        for gid in ids:
            overlaps += gid in assigned
            assigned.add(gid)
            if locked:
                continue
            group = groups[gid]
            departure = instant(run["departure"])
            wait = (departure - instant(group["readyAt"])).total_seconds() / 60
            invalid_pickups += (
                not 0 <= wait <= group["maxWaitMin"] or cab.get("available") is False
                or (group.get("accessible") is True and cab.get("accessible") is not True)
                or ("clock" in board and departure < instant(board["clock"]))
                or any(group.get(k, board[k]) != run.get(k, board[k]) for k in ("origin", "destination"))
            )
            wait_total += wait * group["people"]
            rider_count += group["people"]
            if group["priority"]:
                priority_wait += wait * group["people"]
                priority_count += group["people"]
    unserved = set(groups) - assigned
    return {
        "status": "READY",
        "servedGroups": len(assigned),
        "unservedGroups": len(unserved),
        "unservedPriority": sum(groups[gid]["priority"] for gid in unserved),
        "meanGuestWaitMin": round(wait_total / rider_count, 2) if rider_count else None,
        "meanPriorityGuestWaitMin": round(priority_wait / priority_count, 2) if priority_count else None,
        "assignmentChanges": len(proposal["diff"]),
        "changedRuns": changed_runs,
        "capacityViolations": capacity,
        "doubleBookings": overlaps,
        "lockedRosterChanges": locked_changes,
        "invalidPickups": invalid_pickups,
        "unservedMismatch": sorted(unserved) != sorted(proposal["unserved"]),
    }


def samples_ms(values):
    """Use the nearest-rank p95 so small samples have an explicit convention."""
    values = sorted(values)
    return {"n": len(values), "p50": round(median(values), 3),
            "p95": round(values[math.ceil(0.95 * len(values)) - 1], 3)}


def run_case(case, mode, budget):
    board = load_case(case)
    proposal = preview(board, repair=True, budget=budget, greedy=mode == "greedy")
    return {"case": case, "mode": mode, "metrics": measure(board, proposal), "proposal": proposal}


def benchmark(budget):
    """Measure the same five inputs with the same budget for both planners."""
    rows = []
    for case in CASES:
        board = load_case(case)
        for mode in ("greedy", "repair"):
            warm, cold = [], []
            for _ in range(10):
                start = perf_counter()
                proposal = preview(board, repair=True, budget=budget, greedy=mode == "greedy")
                warm.append((perf_counter() - start) * 1000)
            for _ in range(5):
                start = perf_counter()
                subprocess.run([sys.executable, __file__, "--case", case, "--mode", mode,
                                "--budget", str(budget)],
                               stdout=subprocess.DEVNULL, check=True)
                cold.append((perf_counter() - start) * 1000)
            rows.append({"case": case, "mode": mode, "metrics": measure(board, proposal),
                         "warmSolveMs": samples_ms(warm), "coldProcessMs": samples_ms(cold)})
    return {"python": platform.python_version(), "platform": platform.platform(),
            "nodeBudget": budget, "results": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, help="Print one customized simulation")
    parser.add_argument("--mode", choices=("repair", "greedy"), default="repair")
    parser.add_argument("--budget", type=int, default=50_000)
    args = parser.parse_args()
    result = run_case(args.case, args.mode, args.budget) if args.case else benchmark(args.budget)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
