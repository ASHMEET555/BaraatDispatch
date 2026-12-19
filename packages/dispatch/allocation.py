import re
from datetime import datetime, timedelta


TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)")


def instant(value):
    """Parse the offset-bearing timestamp used in dispatch fixtures."""
    if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
        raise ValueError("expected an ISO timestamp with a UTC offset")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("timestamp requires a UTC offset")
    return parsed


def indexes(board):
    """Keep row errors actionable before checking cross-row references."""
    specs = {
        "groups": ("groupId", ("people", "bags", "maxWaitMin"), ("readyAt",)),
        "cabs": ("cabId", ("seats", "bags"), ()),
        "runs": ("runId", (), ("departure",)),
    }
    errors, tables = [], {}
    for section, (key, counts, times) in specs.items():
        table = tables[section] = {}
        rows = board.get(section)
        if not isinstance(rows, list):
            errors.append(f"{section}: expected an array")
            continue
        for number, row in enumerate(rows, 1):
            try:
                identifier = row[key]
                if not isinstance(identifier, str) or not identifier.strip() or identifier in table:
                    raise ValueError(f"invalid or duplicate {key}")
                for field in counts:
                    minimum = int(field in ("people", "seats"))
                    if type(row[field]) is not int or row[field] < minimum:
                        raise ValueError(f"{field} must be an integer >= {minimum}")
                for field in times:
                    instant(row[field])
                if section == "groups" and type(row["priority"]) is not bool:
                    raise ValueError("priority must be boolean")
                for flag in {"groups": ("accessible",), "cabs": ("accessible", "available"),
                             "runs": ("locked",)}[section]:
                    if flag in row and type(row[flag]) is not bool:
                        raise ValueError(f"{flag} must be boolean")
                if section == "runs":
                    if not isinstance(row["driverId"], str) or not row["driverId"].strip():
                        raise ValueError("invalid driverId")
                    if not isinstance(row["cabId"], str):
                        raise ValueError("invalid cabId")
                    if not isinstance(row["groupIds"], list) or any(not isinstance(g, str) for g in row["groupIds"]):
                        raise ValueError("groupIds must be a list of IDs")
                table[identifier] = row
            except (KeyError, TypeError, ValueError) as error:
                errors.append(f"{section} row {number}: {error}")
    seen = set()
    for number, run in enumerate(tables["runs"].values(), 1):
        if run.get("cabId") not in tables["cabs"]:
            errors.append(f"runs row {number}: unknown cab")
        for gid in run["groupIds"]:
            if gid in seen or gid not in tables["groups"]:
                errors.append(f"runs row {number}: unknown or duplicate group {gid}")
            seen.add(gid)
    return tables, errors


def validate_board(board):
    """Validate the import envelope before reading its rows."""
    errors = []
    if type(board.get("schemaVersion")) is not int or board["schemaVersion"] != 1:
        errors.append("schemaVersion: expected 1")
    for field in ("weddingId", "timezone", "origin", "destination"):
        if not isinstance(board.get(field), str) or not board[field].strip():
            errors.append(f"{field}: expected a non-empty string")
    revision = board.get("revision")
    if type(revision) is not int or revision < 0:
        errors.append("revision: expected a non-negative integer")
    if "clock" in board:
        try:
            instant(board["clock"])
        except ValueError as error:
            errors.append(f"clock: {error}")
    if errors:
        return {}, errors
    return indexes(board)


def preview(board, *, repair=False, budget=50_000, fixed=None, greedy=False):
    """Compute a proposal from explicit departures without mutating the input."""
    if not isinstance(board, dict):
        return {"status": "INVALID", "errors": ["Expected a JSON object"]}
    tables, errors = validate_board(board)
    if errors:
        return {"status": "INVALID", "errors": errors}
    groups, cabs, runs = (tables[key] for key in ("groups", "cabs", "runs"))
    old = {gid: rid for rid, run in runs.items() for gid in run["groupIds"]}
    fixed = fixed or {}
    if type(budget) is not int or budget < 0:
        return {"status": "INVALID", "errors": ["budget: expected a non-negative integer"]}
    now = instant(board["clock"]) if "clock" in board else None
    departures = {rid: instant(run["departure"]) for rid, run in runs.items()}
    locked = {rid for rid, run in runs.items() if run.get("locked") is True or run.get("state") in {
        "EN_ROUTE", "ARRIVED", "PICKED_UP", "COMPLETED"
    }}
    options, reasons = {}, {}
    for gid, group in groups.items():
        options[gid], reasons[gid] = {}, {}
        ready = instant(group["readyAt"])
        for rid, run in runs.items():
            cab = cabs[run["cabId"]]
            wait = (departures[rid] - ready).total_seconds() / 60
            checks = (
                ("DRIVER_LOCKED", rid in locked),
                ("CAB_UNAVAILABLE", cab.get("available") is False),
                ("DEPARTURE_PASSED", now is not None and departures[rid] < now),
                ("WAIT_LIMIT", not 0 <= wait <= group["maxWaitMin"]),
                ("SEAT_CAPACITY", group["people"] > cab["seats"]),
                ("BAG_CAPACITY", group["bags"] > cab["bags"]),
                ("ACCESSIBILITY", group.get("accessible") is True and cab.get("accessible") is not True),
                ("ROUTE_MISMATCH", any(group.get(k, board.get(k)) != run.get(k, board.get(k))
                                       for k in ("origin", "destination"))),
            )
            rejection = next((code for code, failed in checks if failed), None)
            if rejection:
                reasons[gid][rid] = rejection
            elif gid not in fixed or fixed[gid] == rid:
                options[gid][rid] = wait

    free = sorted(gid for gid in groups if old.get(gid) not in locked)
    if greedy:
        free.sort(key=lambda gid: instant(groups[gid]["readyAt"]))
    manifest = {rid: list(run["groupIds"]) if rid in locked else [] for rid, run in runs.items()}
    locked_cabs, locked_drivers = set(), set()
    for rid in sorted(locked):
        run = runs[rid]
        if run["cabId"] in locked_cabs or run["driverId"] in locked_drivers:
            return {"status": "INVALID", "errors": [f"{rid}: locked runs share a cab or driver"]}
        locked_cabs.add(run["cabId"])
        locked_drivers.add(run["driverId"])
        cab = cabs[runs[rid]["cabId"]]
        if any(sum(groups[g][field] for g in manifest[rid]) > cab[limit]
               for field, limit in (("people", "seats"), ("bags", "bags"))):
            return {"status": "INVALID", "errors": [f"{rid}: locked manifest exceeds capacity"]}
    if len(free) > 100:
        return {"status": "TIMEOUT", "errors": ["Local preview supports up to 100 unlocked groups"]}
    best, result, remaining = None, None, budget
    exhausted = False

    def place(i, score, unserved):
        nonlocal best, result, remaining, exhausted
        # Every remaining score contribution is nonnegative.
        if exhausted or (best is not None and (greedy or score >= best)):
            return
        if remaining <= 0:
            exhausted = True
            return
        remaining -= 1
        if i == len(free):
            best, result = score, ({rid: sorted(ids) for rid, ids in manifest.items()}, list(unserved))
            return
        gid = free[i]
        group = groups[gid]
        priority = group["priority"]
        ordered = sorted(options[gid].items(), key=(lambda item: (item[1], item[0])) if greedy else None)
        for rid, wait in ordered:
            run = runs[rid]
            cab = cabs[run["cabId"]]
            # Without repositioning data, reserve each driver and cab for one staffed run.
            if any(other != rid and (manifest[other] or other in locked) and
                   (run["driverId"] == candidate["driverId"] or run["cabId"] == candidate["cabId"])
                   for other, candidate in runs.items()):
                continue
            if any(sum(groups[g][field] for g in manifest[rid]) + group[field] > cab[limit]
                   for field, limit in (("people", "seats"), ("bags", "bags"))):
                continue
            manifest[rid].append(gid)
            delta = (0, 0, int(repair and old.get(gid, rid) != rid), wait if priority else 0, wait,
                     int(len(manifest[rid]) == 1))
            place(i + 1, tuple(a + b for a, b in zip(score, delta)), unserved)
            manifest[rid].pop()
        if gid not in fixed:
            delta = (int(priority), 1, int(repair and gid in old), 0, 0, 0)
            place(i + 1, tuple(a + b for a, b in zip(score, delta)), [*unserved, gid])

    place(0, (0, 0, 0, 0, 0, 0), [])
    # A partial search may have a feasible incumbent without proving its rank.
    if exhausted:
        return {"status": "TIMEOUT", "errors": ["Local search budget exhausted"]}
    if result is None:
        return {"status": "INFEASIBLE", "errors": ["Frozen assignments cannot be retained"]}
    assignments, unserved = result
    current = {gid: rid for rid, ids in assignments.items() for gid in ids}
    return {
        "status": "READY", "baseRevision": board.get("revision"), "assignments": assignments,
        "unserved": unserved, "diff": [
            {"groupId": gid, "from": old.get(gid), "to": current.get(gid)}
            for gid in sorted(groups) if old.get(gid) != current.get(gid)
        ],
        "rejections": reasons,
    }


def delay_preview(board, event):
    if not isinstance(board, dict):
        return {"status": "INVALID", "errors": ["Expected a JSON object"]}
    tables, errors = validate_board(board)
    if errors:
        return {"status": "INVALID", "errors": errors}
    if not isinstance(event, dict) or event.get("type") != "ARRIVAL_UPDATED":
        return {"status": "INVALID", "errors": ["Expected an ARRIVAL_UPDATED event"]}
    if event.get("weddingId") != board["weddingId"]:
        return {"status": "INVALID", "errors": ["Event weddingId does not match the board"]}
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return {"status": "INVALID", "errors": ["Event payload must be an object"]}
    arrival_id = payload.get("arrivalId")
    if not isinstance(arrival_id, str) or not arrival_id.strip():
        return {"status": "INVALID", "errors": ["Event payload requires an arrivalId"]}
    if not any(group.get("arrivalId") == arrival_id for group in tables["groups"].values()):
        return {"status": "INVALID", "errors": ["Event arrivalId does not belong to the board"]}
    try:
        ready = instant(payload["estimatedAt"]) + timedelta(minutes=10)
    except (KeyError, TypeError, ValueError, OverflowError):
        return {"status": "INVALID", "errors": ["Event payload estimatedAt must be an instant with a UTC offset"]}
    groups = [dict(group, readyAt=ready.isoformat()) if group.get("arrivalId") == arrival_id
              else group for group in board["groups"]]
    return preview(dict(board, groups=groups), repair=True)
