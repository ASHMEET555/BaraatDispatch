"""Workspace provider lookups and shared road geometry."""
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen



def reserve(table, key, expiry, now, initial=None, field="ttl"):
    from botocore.exceptions import ClientError
    try:
        table.put_item(Item={**key, field: expiry, **(initial or {})},
                       ConditionExpression="attribute_not_exists(PK) OR #ttl < :now",
                       ExpressionAttributeNames={"#ttl": field}, ExpressionAttributeValues={":now": now})
        return True
    except ClientError as error:
        if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return False


def identity(wedding, family):
    train = family["mode"] == "Train"
    default = wedding["station" if train else "airport"]
    hub = wedding.get("hubs", {}).get(family.get("hub"), {}).get("name", default).strip().upper()
    match = re.search(r"\(([A-Z]{2,5})\)", hub)
    hub = match[1] if match else hub if re.fullmatch(r"[A-Z]{2,5}", hub) else ""
    number = re.sub(r"[\s-]+", "", family["service"]).upper()
    return family["mode"], number, family.get("serviceDate", family["arrival"][:10]), hub


def observation(identity_key, secret):
    from operations import ArrivalQuery, Mode, RetryPolicy, UrllibHttpClient, fetch_flight, fetch_train

    mode, number, date, hub = identity_key
    train = mode == "Train"
    query = ArrivalQuery(wedding_id="workspace", arrival_id="service", mode=Mode.TRAIN if train else Mode.FLIGHT,
                         service_number=number, service_date=date, destination=hub)
    options = {} if train else {"free_tier_mode": True, "limit": 1}
    result = (fetch_train if train else fetch_flight)(query, client=UrllibHttpClient(), api_key=secret,
                                                       retry_policy=RetryPolicy(max_attempts=1, timeout_s=8), **options)
    row = result.observation
    if not row or row.is_mock or (row.service_number.upper(), row.service_date, row.destination.upper()) != (number, date, hub):
        return None
    return {"status": row.status.value, "checked": row.received_at.isoformat(),
            "eta": (row.actual_at or row.estimated_at).isoformat() if (row.actual_at or row.estimated_at) else None}


def check(table, wedding, actor, get_secret):
    from botocore.exceptions import ClientError
    family = next((row for row in wedding["families"] if row["id"] == actor), None)
    if not family:
        return 404, {"message": "Service unavailable."}
    ident = identity(wedding, family)
    mode, number, date, hub = ident
    if not hub or not re.fullmatch(r"[A-Z0-9]{2,10}", number):
        return 422, {"message": "Use a service number and add the destination code to the hub, e.g. Jaipur Junction (JP)."}
    key = {"PK": "WORKSPACE_FEED", "SK": "|".join(ident)}
    now = int(time.time())
    old = table.get_item(Key=key, ConsistentRead=True).get("Item", {})
    if not reserve(table, key, now + 900, now, {"ttl": now + 31 * 86400, **({"result": old["result"]} if "result" in old else {})}, field="nextCheck"):
        cached = table.get_item(Key=key, ConsistentRead=True).get("Item", {})
        return 200, {"observation": cached.get("result"), "source": "Saved observation", "message": "Refresh cooldown is active."}
    secret = get_secret(mode)
    message = "Provider unavailable. Scheduled time retained."
    result = None
    if secret and not secret.startswith("MOCK_"):
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        try:
            table.update_item(Key={"PK": "WORKSPACE_PROVIDER_BUDGET", "SK": mode + "#" + month},
                              UpdateExpression="ADD attempts :one",
                              ConditionExpression="attribute_not_exists(attempts) OR attempts < :limit",
                              ExpressionAttributeValues={":one": 1, ":limit": 500 if mode == "Train" else 100})
            result = observation(ident, secret)
            message = "" if result else "No matching provider observation. Check the service date and destination."
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            message = "Monthly workspace lookup allowance reached."
    if result:
        table.put_item(Item={**key, "ttl": now + 31 * 86400, "result": result, "nextCheck": now + 900})
    return 200, {"observation": result or old.get("result"), "source": "Live observation" if result else "Saved observation", "message": message}


def road(table, points):
    # OSRM uses longitude first. The API exposes integer microdegrees to DynamoDB.
    corridor = ";".join(f"{lon / 1e6:.6f},{lat / 1e6:.6f}" for lat, lon in points)
    key = {"PK": "WORKSPACE_ROAD", "SK": hashlib.sha256(corridor.encode()).hexdigest()}
    cached = table.get_item(Key=key, ConsistentRead=True).get("Item", {}).get("route")
    if cached:
        return 200, cached
    now = int(time.time())
    if not reserve(table, {"PK": "WORKSPACE_ROAD", "SK": "PUBLIC_LIMIT"}, now + 1, now):
        return 429, {"message": "Routing is busy. Try again shortly."}
    base = os.environ.get("WORKSPACE_OSRM_URL", "https://router.project-osrm.org")
    try:
        request = Request(f"{base.rstrip('/')}/route/v1/driving/{corridor}?overview=full&geometries=geojson",
                          headers={"User-Agent": "BaraatDispatch/1.0"})
        with urlopen(request, timeout=8) as response:
            data = json.loads(response.read(2_000_000))
        row = data["routes"][0]
        line = [[round(lat * 1e6), round(lon * 1e6)] for lon, lat in row["geometry"]["coordinates"]]
        if len(line) < 2 or len(line) > 6500:
            raise ValueError("unsupported geometry size")
        route = {"line": line, "meters": round(row["distance"]), "seconds": round(row["duration"])}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return 503, {"message": "Road geometry unavailable."}
    table.put_item(Item={**key, "ttl": now + 7 * 86400, "route": route})
    return 200, route
