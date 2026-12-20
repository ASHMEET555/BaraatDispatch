"""Owner-scoped custom workspace snapshots and expiring role links."""

import hashlib
import json
import re
import secrets
import time
from datetime import datetime

from botocore.exceptions import ClientError

from workspace_intelligence import identity

WORKSPACE_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def _text(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 100


def _integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def _time(value):
    if not isinstance(value, str) or not re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d", value):
        return False
    try:
        datetime.fromisoformat(value)
        return True
    except ValueError:
        return False


def validate(wedding, wedding_id):
    if not isinstance(wedding, dict) or wedding.get("id") != wedding_id:
        return False
    if set(wedding) - {"points", "disruptions", "hubs"} != {"id", "name", "city", "hotel", "station", "airport", "trainMinutes", "flightMinutes", "cabs", "families", "desks"}:
        return False
    if not all(_text(wedding[key]) for key in ("name", "city", "hotel", "station", "airport")):
        return False
    if not all(_integer(wedding[key], 1, 360) for key in ("trainMinutes", "flightMinutes")):
        return False

    sections = {
        "cabs": {
            "name": _text, "driver": _text, "seats": lambda v: _integer(v, 1, 60),
            "bags": lambda v: _integer(v, 0, 120), "accessible": lambda v: type(v) is bool, "available": _time,
        },
        "families": {
            "name": _text, "people": lambda v: _integer(v, 1, 60), "bags": lambda v: _integer(v, 0, 120),
            "priority": lambda v: type(v) is bool, "accessible": lambda v: type(v) is bool,
            "wait": lambda v: _integer(v, 0, 180), "mode": lambda v: v in ("Train", "Flight"),
            "service": _text, "arrival": _time, "gate": _text,
        },
        "desks": {"name": _text, "post": lambda v: v in ("Station Desk", "Airport Desk", "Hotel", "Roaming"), "phone": _text},
    }
    for section, rules in sections.items():
        rows = wedding[section]
        if not isinstance(rows, list) or len(rows) > 100 or (not rows and section != "desks"):
            return False
        ids = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) - ({"serviceDate", "hub"} if section == "families" else set()) != {"id", *rules}:
                return False
            if "serviceDate" in row and (not isinstance(row["serviceDate"], str) or not _time(row["serviceDate"] + "T00:00")):
                return False
            row_id = row["id"]
            if not isinstance(row_id, str) or not WORKSPACE_ID.fullmatch(row_id) or row_id in ids:
                return False
            ids.add(row_id)
            if not all(check(row[field]) for field, check in rules.items()):
                return False
    hubs = wedding.get("hubs", {})
    if not isinstance(hubs, dict) or len(hubs) > 16:
        return False
    for code, hub in hubs.items():
        if not re.fullmatch(r"[A-Z]{2,5}", code) or not isinstance(hub, dict) or set(hub) != {"name", "minutes"}:
            return False
        if not _text(hub["name"]) or not _integer(hub["minutes"], 1, 360):
            return False
    for family in wedding["families"]:
        if "hub" in family and (not isinstance(family["hub"], str) or family["hub"] not in {*hubs, family["mode"]}):
            return False
    points = wedding.get("points", {})
    if not isinstance(points, dict) or set(points) - {"Train", "Flight", "Hotel", *hubs}:
        return False
    if any(not isinstance(point, list) or len(point) != 2 or
           not _integer(point[0], -90_000_000, 90_000_000) or
           not _integer(point[1], -180_000_000, 180_000_000) for point in points.values()):
        return False
    disruptions = wedding.get("disruptions", {})
    keys = {"|".join(identity(wedding, family)) for family in wedding["families"]}
    if not isinstance(disruptions, dict) or len(disruptions) > 100:
        return False
    for key, entry in disruptions.items():
        if key not in keys or not isinstance(entry, dict) or set(entry) != {"kind", "eta", "gate", "reason", "at"}:
            return False
        if entry["kind"] not in ("Delay", "Early arrival", "Cancellation", "Diversion", "Gate change", "Override"):
            return False
        if not _text(entry["reason"]) or not _text(entry["gate"] or "-") or not _integer(entry["at"], 0, 5_000_000_000_000):
            return False
        if entry["eta"] is not None and not _integer(entry["eta"], 946684800000, 4102444800000):
            return False

    for field in ("name", "driver"):
        if len({cab[field].strip().casefold() for cab in wedding["cabs"]}) != len(wedding["cabs"]):
            return False
    return True


def _key(wedding_id):
    return {"PK": f"WORKSPACE#{wedding_id}", "SK": "BOARD"}


def read(table, wedding_id, owner):
    item = table.get_item(Key=_key(wedding_id), ConsistentRead=True).get("Item")
    if not item or item["owner"] != owner:
        return None
    return {"wedding": item["wedding"], "revision": item["revision"]}


def save(table, wedding_id, owner, body):
    wedding, revision = body.get("wedding"), body.get("revision")
    if not _integer(revision, 0, 1_000_000_000) or len(json.dumps(body)) > 220_000 or not validate(wedding, wedding_id):
        return 422, {"code": "INVALID_WORKSPACE", "message": "Check the wedding, fleet and family fields"}
    # One conditional snapshot commits all edits and prevents stale writes across devices.
    options = {"ConditionExpression": "attribute_not_exists(PK)"}
    if revision:
        options = {
            "ConditionExpression": "#owner = :owner AND revision = :revision",
            "ExpressionAttributeNames": {"#owner": "owner"},
            "ExpressionAttributeValues": {":owner": owner, ":revision": revision},
        }
    try:
        table.put_item(Item={
            **_key(wedding_id), "owner": owner, "wedding": wedding, "revision": revision + 1, "lastEditedBy": owner, "editedAt": int(time.time()),
        }, **options)
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return 409, {"code": "WORKSPACE_CONFLICT", "message": "Reload the latest authorized revision"}
        raise
    return 200, {"wedding": wedding, "revision": revision + 1}


def issue(table, wedding_id, owner, body):
    board = read(table, wedding_id, owner)
    if not board:
        return 404, {"code": "WORKSPACE_NOT_FOUND"}
    role, actor = body.get("role"), body.get("actor")
    section = {"Driver": "cabs", "Guest": "families"}.get(role) if isinstance(role, str) else None
    if not section or not any(row["id"] == actor for row in board["wedding"][section]):
        return 422, {"code": "INVALID_ROLE"}
    token = secrets.token_urlsafe(32)
    table.put_item(Item={
        "PK": "WORKSPACE_LINK#" + hashlib.sha256(token.encode()).hexdigest(), "SK": "LINK",
        "weddingId": wedding_id, "owner": owner, "role": role, "actor": actor, "ttl": int(time.time()) + 3600,
    })
    return 201, {"token": token}


def resolve(table, token):
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        return None
    item = table.get_item(Key={
        "PK": "WORKSPACE_LINK#" + hashlib.sha256(token.encode()).hexdigest(), "SK": "LINK",
    }, ConsistentRead=True).get("Item")
    if not item or item["ttl"] <= int(time.time()):
        return None
    board = read(table, item["weddingId"], item["owner"])
    if not board:
        return None
    # Return only allowlisted itinerary fields. The client never receives the full board.
    wedding = board["wedding"]
    return wedding, item["role"], item["actor"], board["revision"]

def itinerary(wedding):
    """Compute the same initial schedule as the standalone browser planner."""
    from datetime import timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))

    def millis(value):
        return int(datetime.fromisoformat(value).replace(tzinfo=ist).timestamp() * 1000)

    minute = 60_000
    families = {}
    for row in wedding["families"]:
        update = wedding.get("disruptions", {}).get("|".join(identity(wedding, row)), {})
        if update.get("kind") in ("Cancellation", "Diversion"):
            continue
        families[row["id"]] = {**row, "gate": update.get("gate") or row["gate"], "eta": update.get("eta")}
    def ready(family):
        return (family.get("eta") or millis(family["arrival"])) + 10 * minute

    pickups = []
    for family in sorted(families.values(), key=lambda f: (ready(f) + f["wait"] * minute, not f["priority"], f["id"])):
        earliest = ready(family)
        latest = earliest + family["wait"] * minute
        hub = family.get("hub", family["mode"])
        duration = wedding.get("hubs", {}).get(hub, {}).get("minutes", wedding["trainMinutes" if family["mode"] == "Train" else "flightMinutes"]) * minute
        candidates = []
        for cab in wedding["cabs"]:
            if cab["seats"] < family["people"] or cab["bags"] < family["bags"] or (family["accessible"] and not cab["accessible"]):
                continue
            runs = [run for run in pickups if run["cab"] == cab["id"]]
            last = runs[-1] if runs else None
            available = last["drop"] + duration if last else millis(cab["available"])
            pool = next((run for run in runs
                         if run["hub"] == hub and run["mode"] == family["mode"] and run["gate"] == family["gate"]
                         and earliest <= run["at"] <= latest
                         and family["people"] + sum(families[key]["people"] for key in run["families"]) <= cab["seats"]
                         and family["bags"] + sum(families[key]["bags"] for key in run["families"]) <= cab["bags"]), None)
            departure = pool["at"] if pool else max(earliest, available)
            if departure <= latest:
                candidates.append((departure, pool is None, cab["accessible"], cab["id"], pool))
        if not candidates:
            continue
        departure, _, _, cab_id, pool = min(candidates, key=lambda choice: choice[:4])
        if pool:
            pool["families"].append(family["id"])
        else:
            pickups.append({"cab": cab_id, "families": [family["id"]], "mode": family["mode"], "hub": hub,
                            "gate": family["gate"], "at": departure, "drop": departure + duration})
    return sorted(pickups, key=lambda run: run["at"])


def role_view(table, token):
    scoped = resolve(table, token)
    if not scoped:
        return None
    wedding, role, actor, revision = scoped
    cabs = {cab["id"]: cab for cab in wedding["cabs"]}
    families = {family["id"]: family for family in wedding["families"]}
    if actor not in (cabs if role == "Driver" else families):
        return None
    rows = []
    for run in itinerary(wedding):
        if (role == "Driver" and run["cab"] != actor) or (role == "Guest" and actor not in run["families"]):
            continue
        rows.append({
            "cab": cabs[run["cab"]]["name"], "pickup": run["at"], "drop": run["drop"],
            "hub": wedding.get("hubs", {}).get(run["hub"], {}).get("name", wedding["station" if run["mode"] == "Train" else "airport"]), "gate": run["gate"],
            "families": [families[key]["name"] for key in run["families"]] if role == "Driver" else [families[actor]["name"]],
        })
    return {"name": wedding["name"], "hotel": wedding["hotel"], "revision": revision, "role": role, "pickups": rows}
