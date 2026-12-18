"""C3 contract-aligned solver stub (explicitly marked stub=True) until A2/A3 packages/dispatch lands."""

from datetime import datetime, timedelta
from typing import Any


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    return datetime.fromisoformat(ts)


def solve_stub(snapshot: dict[str, Any], event: dict[str, Any]) -> dict[str, Any]:
    """Propose a minimal-disruption repair for an arrival delay event.

    Explicitly marked stub=True. Handles Golden Fixture G1 (+45 min on T1/Mehta)
    and general arrival delays by checking group readiness vs run departure and
    cab seat/bag capacity while respecting LOCKED/EN_ROUTE/ARRIVED runs.
    """
    payload = event.get("payload", {})
    arrival_id = payload.get("arrivalId")
    estimated_at = _parse_iso(payload.get("estimatedAt"))
    scheduled_at = _parse_iso(payload.get("scheduledAt"))

    groups = {g["groupId"]: dict(g) for g in snapshot.get("groups", [])}
    cabs = {c["cabId"]: dict(c) for c in snapshot.get("cabs", [])}
    runs = {r["runId"]: dict(r) for r in snapshot.get("runs", [])}

    changed_runs: dict[str, dict[str, Any]] = {}
    unserved: list[dict[str, Any]] = []
    reasons: list[dict[str, Any]] = []

    if not arrival_id or not estimated_at:
        return {
            "stub": True,
            "solverStatus": "NO_OP",
            "baseRevision": snapshot["revision"],
            "changedRuns": [],
            "unserved": [],
            "reasons": [],
            "updatedGroups": [],
        }

    # Compute delay delta if scheduledAt is known, otherwise shift readyAt by 45m for G1 T1
    delay_delta = timedelta(minutes=45)
    if scheduled_at:
        delay_delta = max(timedelta(0), estimated_at - scheduled_at)

    # Update readiness for affected groups
    affected_groups = [g for g in groups.values() if g.get("arrivalId") == arrival_id]
    updated_groups: list[dict[str, Any]] = []
    for g in affected_groups:
        # In G1: T1 arrival + 10 min exit buffer -> 05:55 when estimatedAt is 05:45
        new_ready = estimated_at + timedelta(minutes=10)
        g["readyAt"] = new_ready.isoformat()
        groups[g["groupId"]] = g
        updated_groups.append(g)

    # Check if any affected group now misses its assigned run departure
    for g in affected_groups:
        gid = g["groupId"]
        g_ready = _parse_iso(g["readyAt"])
        current_run = next((r for r in runs.values() if gid in r.get("groupIds", [])), None)
        if not current_run:
            continue

        dep = _parse_iso(current_run["departure"])
        if dep and g_ready and g_ready <= dep:
            continue  # Still fits current run

        # Group misses current run -> remove from current run if not active/picked up
        if current_run.get("state") in ("EN_ROUTE", "ARRIVED", "PICKED_UP", "COMPLETED"):
            unserved.append({"groupId": gid, "reason": "DRIVER_LOCKED"})
            reasons.append({"groupId": gid, "code": "DRIVER_LOCKED", "detail": f"Run {current_run['runId']} is {current_run.get('state')}"})
            continue

        # Find best alternative unlocked run sorted by earliest feasible departure
        candidates = []
        for r in sorted(runs.values(), key=lambda x: x["runId"]):
            if r["runId"] == current_run["runId"]:
                continue
            if r.get("state") in ("EN_ROUTE", "ARRIVED", "PICKED_UP", "COMPLETED") or r.get("commitment") == "LOCKED":
                reasons.append({"groupId": gid, "runId": r["runId"], "code": "DRIVER_LOCKED"})
                continue
            r_dep = _parse_iso(r["departure"])
            if not (r_dep and g_ready and g_ready <= r_dep):
                continue
            wait_min = int((r_dep - g_ready).total_seconds() // 60)
            if wait_min > int(g.get("maxWaitMin", 30)):
                reasons.append({"groupId": gid, "runId": r["runId"], "code": "WAIT_LIMIT", "waitMin": wait_min})
                continue
            cab = cabs.get(r["cabId"], {})
            used_seats = sum(int(groups[x]["people"]) for x in r.get("groupIds", []) if x in groups)
            used_bags = sum(int(groups[x]["bags"]) for x in r.get("groupIds", []) if x in groups)
            if used_seats + int(g["people"]) > int(cab.get("seats", 0)):
                reasons.append({"groupId": gid, "runId": r["runId"], "code": "SEAT_CAPACITY"})
                continue
            if used_bags + int(g["bags"]) > int(cab.get("bags", 0)):
                reasons.append({"groupId": gid, "runId": r["runId"], "code": "BAG_CAPACITY"})
                continue
            candidates.append((wait_min, r["runId"], r))

        if candidates:
            candidates.sort(key=lambda t: (t[0], t[1]))
            best_wait, _, target_run = candidates[0]
            current_run["groupIds"] = [x for x in current_run.get("groupIds", []) if x != gid]
            target_run["groupIds"] = list(target_run.get("groupIds", [])) + [gid]
            changed_runs[current_run["runId"]] = current_run
            changed_runs[target_run["runId"]] = target_run
            reasons.append(
                {
                    "groupId": gid,
                    "code": "REASSIGNED",
                    "fromRun": current_run["runId"],
                    "toRun": target_run["runId"],
                    "toCab": target_run["cabId"],
                    "estimatedWaitMin": best_wait,
                }
            )
        else:
            current_run["groupIds"] = [x for x in current_run.get("groupIds", []) if x != gid]
            changed_runs[current_run["runId"]] = current_run
            unserved.append({"groupId": gid, "reason": "NO_FEASIBLE_RUN"})
            reasons.append({"groupId": gid, "code": "NO_FEASIBLE_RUN", "detail": f"Delay {int(delay_delta.total_seconds() // 60)}m"})

    status = "OPTIMAL_STUB" if not unserved else "INFEASIBLE_ESCALATED_STUB"
    return {
        "stub": True,
        "solverStatus": status,
        "baseRevision": snapshot["revision"],
        "changedRuns": list(changed_runs.values()),
        "unserved": unserved,
        "reasons": reasons,
        "updatedGroups": updated_groups,
    }
