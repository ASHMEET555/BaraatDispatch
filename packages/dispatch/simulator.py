import json
import sys
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from threading import Lock
from time import perf_counter

from allocation import instant, preview
from evidence import explain_choices

FIXTURE = Path(__file__).resolve().parents[2] / "contracts/v1/wedding-101.json"
SCENARIOS = {
    "delay": "45-minute delay",
    "fog": "Dense fog (+160 min)",
    "minor": "Minor delay (+8 min)",
    "breakdown": "Cab 01 breakdown",
    "extra-family": "Unexpected family",
    "stale": "Stale telemetry",
    "luggage": "Extra luggage",
    "driver-first": "Race: driver starts first",
    "planner-first": "Race: planner commits first",
    "duplicate": "Duplicate delay event",
}


class FixtureStore:
    """Single-process compare-and-swap for the isolated fixture replay."""

    def __init__(self, board):
        self._board = deepcopy(board)
        self._lock = Lock()
        self._receipts = set()

    def read(self):
        with self._lock:
            return deepcopy(self._board)

    def commit(self, candidate, *, event_id=None):
        with self._lock:
            if event_id is not None and event_id in self._receipts:
                return "DUPLICATE_IGNORED"
            if candidate["revision"] != self._board["revision"]:
                return "CONFLICT"
            # A winning write publishes the complete next snapshot.
            self._board = dict(deepcopy(candidate), revision=candidate["revision"] + 1)
            if event_id is not None:
                self._receipts.add(event_id)
            return "COMMITTED"


def perturb(board, scenario):
    affected = set()
    if scenario in {"delay", "duplicate", "driver-first", "planner-first", "fog", "minor"}:
        arrival, minutes = {"fog": ("T1", 160), "minor": ("T2", 8)}.get(scenario, ("T1", 45))
        for group in board["groups"]:
            if group["arrivalId"] == arrival:
                group["readyAt"] = (instant(group["readyAt"]) + timedelta(minutes=minutes)).isoformat()
                affected.add(group["groupId"])
    elif scenario == "breakdown":
        board["cabs"][0]["available"] = False
        affected.update(gid for run in board["runs"] if run["cabId"] == "Cab 01" for gid in run["groupIds"])
    elif scenario == "extra-family":
        board["groups"].append(dict(board["groups"][2], groupId="G5", name="Unexpected family", bags=2))
        affected.add("G5")
    elif scenario == "luggage":
        board["groups"][1]["bags"] += 3
        affected.add("G2")
    return affected


def repair(board, affected, budget):
    fixed = {gid: run["runId"] for run in board["runs"] for gid in run["groupIds"] if gid not in affected}
    result = preview(board, repair=True, budget=budget, fixed=fixed)
    # Expand only when the frozen assignments prevent complete coverage.
    if fixed and (result["status"] == "INFEASIBLE" or (result["status"] == "READY" and result["unserved"])):
        expanded = preview(board, repair=True, budget=budget)
        if expanded["status"] == "READY":
            return expanded, "expanded"
        return (result, "local-fallback") if result["status"] == "READY" else (expanded, "expanded")
    return result, "local"


def replay(scenario, *, budget=50_000):
    """Run one isolated fixture and retain evidence for every attempted write."""
    if scenario not in SCENARIOS:
        raise ValueError("Unknown simulator scenario")
    started = perf_counter()
    original = json.loads(FIXTURE.read_text(encoding="utf-8"))
    store = FixtureStore(original)
    history, escalations, rejections = [], [], {}
    scope, decisions = "unchanged", {}
    event_id = f"fixture-{scenario}"

    def record(actor, outcome, base, solver_status=None):
        # Only a successful write produces a resulting revision.
        history.append(dict(actor=actor, outcome=outcome, baseRevision=base,
                            resultingRevision=base + 1 if outcome == "COMMITTED" else None,
                            observedRevision=store.read()["revision"], solverStatus=solver_status))

    def planner():
        candidate = store.read()
        affected = perturb(candidate, scenario)
        result, scope = repair(candidate, affected, budget)
        if result["status"] == "READY":
            for run in candidate["runs"]:
                run["groupIds"] = result["assignments"][run["runId"]]
        return candidate, result, scope

    def publish(candidate, result):
        base = candidate["revision"]
        if result["status"] != "READY":
            record("Planner", result["status"], base, result["status"])
            return
        outcome = store.commit(candidate, event_id=event_id)
        record("Planner", outcome, base, result["status"])
        if outcome == "COMMITTED":
            decisions.update(explain_choices(candidate, result))
            rejections.update(result["rejections"])
            for group in candidate["groups"]:
                gid = group["groupId"]
                if gid in result["unserved"]:
                    deadline = instant(group["readyAt"]) + timedelta(minutes=group["maxWaitMin"])
                    escalations.append(dict(
                        groupId=gid, name=group["name"], seats=group["people"], bags=group["bags"],
                        deadline=deadline.isoformat(), rejections=result["rejections"][gid],
                    ))

    if scenario == "stale":
        fixture_clock = instant(original["clock"])
        last_observed = fixture_clock - timedelta(minutes=20)
        # Model silence after the fixture feed's five-minute freshness window.
        if fixture_clock - last_observed > timedelta(minutes=5):
            record("Feed", "STALE_IGNORED", original["revision"])
    else:
        candidate, result, scope = planner()
        if scenario in {"driver-first", "planner-first"}:
            driver = store.read()
            driver["runs"][1]["state"] = "EN_ROUTE"
            if scenario == "driver-first":
                record("Driver", store.commit(driver), driver["revision"])
                publish(candidate, result)
                if history[-1]["outcome"] == "CONFLICT":
                    candidate, result, scope = planner()
                    publish(candidate, result)
            else:
                publish(candidate, result)
                record("Driver", store.commit(driver), driver["revision"])
        else:
            publish(candidate, result)
            if scenario == "duplicate" and history[-1]["outcome"] == "COMMITTED":
                outcome = store.commit(candidate, event_id=event_id)
                record("Feed", outcome, candidate["revision"])

    board = store.read()
    before = {gid: run["runId"] for run in original["runs"] for gid in run["groupIds"]}
    after = {gid: run["runId"] for run in board["runs"] for gid in run["groupIds"]}
    changes = [dict(groupId=gid, previous=before.get(gid), current=after.get(gid),
                    reason=rejections.get(gid, {}).get(before.get(gid)))
               for gid in sorted(before.keys() | after.keys()) if before.get(gid) != after.get(gid)]
    return dict(board=board, history=history, escalations=escalations, changes=changes, scope=scope,
                eventId=event_id, decisions=decisions,
                durationMs=round((perf_counter() - started) * 1000, 2))


if __name__ == "__main__":
    print(json.dumps(replay(sys.argv[1])))
