"""Evidence for published fixture proposals, scoped to the coordinator."""

from allocation import instant


def explain_choices(board, proposal):
    """Compare each affected group against the published roster, holding others fixed."""
    groups = {g["groupId"]: g for g in board["groups"]}
    cabs = {c["cabId"]: c for c in board["cabs"]}
    affected = {change["groupId"] for change in proposal["diff"]} | set(proposal["unserved"])
    choices = {}
    for gid in sorted(affected):
        group = groups[gid]
        choices[gid] = []
        for run in board["runs"]:
            rid = run["runId"]
            cab = cabs[run["cabId"]]
            roster = [groups[other] for other in run["groupIds"] if other != gid]
            wait = (instant(run["departure"]) - instant(group["readyAt"])).total_seconds() / 60
            seats = cab["seats"] - sum(other["people"] for other in roster)
            bags = cab["bags"] - sum(other["bags"] for other in roster)
            reason = proposal["rejections"][gid].get(rid)
            selected = gid in run["groupIds"]
            if not selected and reason is None:
                if group["people"] > seats:
                    reason = "SEAT_CAPACITY"
                elif group["bags"] > bags:
                    reason = "BAG_CAPACITY"
                elif resource_conflict(board["runs"], run, gid):
                    reason = "OVERLAP"
            choices[gid].append(dict(
                runId=rid, outcome="SELECTED" if selected else "BLOCKED" if reason else "NOT_SELECTED",
                reason=reason, waitMin=wait, maxWaitMin=group["maxWaitMin"],
                seatsNeeded=group["people"], seatsAvailable=seats,
                bagsNeeded=group["bags"], bagsAvailable=bags,
            ))
    return choices


def resource_conflict(runs, candidate, group_id):
    """Detect a cab or driver reserved by another remaining or locked roster."""
    for run in runs:
        if run["runId"] == candidate["runId"]:
            continue
        has_commitment = (any(other != group_id for other in run["groupIds"])
                          or run.get("locked") is True
                          or run.get("state") in {"EN_ROUTE", "ARRIVED", "PICKED_UP", "COMPLETED"})
        if has_commitment and (run["cabId"] == candidate["cabId"] or run["driverId"] == candidate["driverId"]):
            return True
    return False
