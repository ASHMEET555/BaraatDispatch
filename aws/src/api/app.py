"""C2 API Gateway HTTP API handler: Coordinator reads, scoped session exchange, and people reads."""

import base64
import hashlib
import hmac
import json
import os
import random
import time
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from solver_stub import solve_stub
import workspaces
from transactions import (
    ALLOWED_DRIVER_TRANSITIONS,
    TransactionConflictError,
    TransactionLimitError,
    _to_ddb,
    build_event_repair_actions,
    execute_transact_write,
    load_consistent_snapshot,
    payload_hash,
)

_dynamodb = boto3.resource("dynamodb")
_ddb_client = boto3.client("dynamodb")
_ssm = boto3.client("ssm")

_SIGNING_SECRET_CACHE: str | None = None


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o: Any) -> Any:
        if isinstance(o, Decimal):
            return int(o) if o % 1 == 0 else float(o)
        return super().default(o)


def _resp(status: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Cache-Control": "no-store",
        },
        "body": json.dumps(body, cls=_DecimalEncoder),
    }


def _err(status: int, code: str, message: str, trace_id: str, retryable: bool = False) -> dict[str, Any]:
    return _resp(
        status,
        {
            "code": code,
            "message": message,
            "traceId": trace_id,
            "retryable": retryable,
        },
    )


def _get_signing_secret() -> str:
    global _SIGNING_SECRET_CACHE
    if _SIGNING_SECRET_CACHE:
        return _SIGNING_SECRET_CACHE
    param_name = os.environ["SESSION_SECRET_PARAM"]
    res = _ssm.get_parameter(Name=param_name, WithDecryption=True)
    _SIGNING_SECRET_CACHE = res["Parameter"]["Value"]
    return _SIGNING_SECRET_CACHE


def _sign_session(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_get_signing_secret().encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_session(auth_header: str) -> dict[str, Any] | None:
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:].strip()
    if "." not in token:
        return None
    b64, sig = token.split(".", 1)
    expected = hmac.new(_get_signing_secret().encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    padded = b64 + "=" * (-len(b64) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        return None
    if payload.get("exp", 0) < int(time.time()):
        return None
    return payload


def _load_wedding_items(table: Any, wedding_id: str) -> list[dict[str, Any]]:
    pk = f"WED#{wedding_id}"
    items: list[dict[str, Any]] = []
    kwargs: dict[str, Any] = {
        "KeyConditionExpression": Key("PK").eq(pk),
        "ConsistentRead": True,
    }
    while True:
        res = table.query(**kwargs)
        items.extend(res.get("Items", []))
        if "LastEvaluatedKey" not in res:
            break
        kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]
    return items


def _handle_get_board(table: Any, wedding_id: str, trace_id: str) -> dict[str, Any]:
    items = _load_wedding_items(table, wedding_id)
    if not items:
        return _err(404, "WEDDING_NOT_FOUND", "Wedding not found", trace_id)

    meta: dict[str, Any] = {}
    plan: dict[str, Any] = {}
    groups, cabs, runs, arrivals = [], [], [], []

    for item in items:
        sk = item.get("SK", "")
        if sk == "META":
            meta = item
        elif sk == "PLAN":
            plan = item
        elif sk.startswith("GROUP#"):
            groups.append(item)
        elif sk.startswith("CAB#"):
            cabs.append(item)
        elif sk.startswith("RUN#"):
            runs.append(item)
        elif sk.startswith("ARRIVAL#"):
            arrivals.append(item)

    return _resp(
        200,
        {
            "weddingId": wedding_id,
            "revision": plan.get("revision", meta.get("revision", 0)),
            "timezone": meta.get("timezone", "Asia/Kolkata"),
            "clock": meta.get("clock"),
            "groups": groups,
            "cabs": cabs,
            "runs": runs,
            "arrivals": arrivals,
            "feedHealth": meta.get("feedHealth", {"train": "STUB", "flight": "STUB"}),
            "exceptions": plan.get("exceptions", []),
            "pendingRepair": plan.get("pendingRepair", False),
        },
    )


def _handle_get_decisions(table: Any, wedding_id: str, trace_id: str) -> dict[str, Any]:
    res = table.query(
        KeyConditionExpression=Key("PK").eq(f"WED#{wedding_id}") & Key("SK").begins_with("DECISION#"),
        ConsistentRead=True,
        ScanIndexForward=False,
        Limit=25,
    )
    return _resp(200, {"weddingId": wedding_id, "decisions": res.get("Items", [])})


def _handle_session_exchange(table: Any, body: dict[str, Any], trace_id: str) -> dict[str, Any]:
    invite_token = (body.get("token") or "").strip()
    if not invite_token:
        return _err(400, "MISSING_TOKEN", "Invitation token is required", trace_id)

    token_hash = hashlib.sha256(invite_token.encode("utf-8")).hexdigest()
    res = table.get_item(Key={"PK": f"INVITE#{token_hash}", "SK": "META"}, ConsistentRead=True)
    invite = res.get("Item")
    if not invite or invite.get("revoked"):
        return _err(401, "INVALID_INVITE", "Invalid or revoked invitation token", trace_id)
    if invite.get("ttl", 0) and int(invite["ttl"]) < int(time.time()):
        return _err(401, "EXPIRED_INVITE", "Invitation token has expired", trace_id)

    exp = int(time.time()) + 12 * 3600
    session_payload = {
        "weddingId": invite["weddingId"],
        "role": invite["role"],
        "actorId": invite["actorId"],
        "exp": exp,
    }
    return _resp(
        200,
        {
            "sessionToken": _sign_session(session_payload),
            "role": invite["role"],
            "actorId": invite["actorId"],
            "weddingId": invite["weddingId"],
            "expiresAt": exp,
        },
    )


def _handle_me_pickup(table: Any, session: dict[str, Any], trace_id: str) -> dict[str, Any]:
    wedding_id = session["weddingId"]
    role = session["role"]
    actor_id = session["actorId"]
    items = _load_wedding_items(table, wedding_id)

    plan = next((i for i in items if i.get("SK") == "PLAN"), {})
    runs = [i for i in items if i.get("SK", "").startswith("RUN#")]

    if role == "driver":
        my_runs = [r for r in runs if r.get("driverId") == actor_id]
        return _resp(
            200,
            {
                "role": "driver",
                "actorId": actor_id,
                "weddingId": wedding_id,
                "revision": plan.get("revision", 0),
                "runs": my_runs,
            },
        )

    if role == "guest":
        my_group = next((i for i in items if i.get("SK") == f"GROUP#{actor_id}"), None)
        my_run = next((r for r in runs if actor_id in r.get("groupIds", [])), None)
        return _resp(
            200,
            {
                "role": "guest",
                "actorId": actor_id,
                "weddingId": wedding_id,
                "revision": plan.get("revision", 0),
                "group": my_group,
                "run": my_run,
            },
        )

    return _err(403, "FORBIDDEN_ROLE", "Unsupported session role", trace_id)


def _handle_me_inbox(table: Any, session: dict[str, Any]) -> dict[str, Any]:
    wedding_id = session["weddingId"]
    actor_id = session["actorId"]
    res = table.query(
        KeyConditionExpression=Key("PK").eq(f"WED#{wedding_id}") & Key("SK").begins_with(f"INBOX#{actor_id}#"),
        ConsistentRead=True,
        ScanIndexForward=False,
        Limit=20,
    )
    return _resp(200, {"actorId": actor_id, "messages": res.get("Items", [])})


def _handle_simulations(table: Any, wedding_id: str, body: dict[str, Any], trace_id: str) -> dict[str, Any]:
    """Demo-only server-side race barrier and session generation reset."""
    pk = f"WED#{wedding_id}"
    meta = table.get_item(Key={"PK": pk, "SK": "META"}, ConsistentRead=True).get("Item")
    if not meta or not meta.get("isDemo"):
        return _err(403, "DEMO_ONLY_FORBIDDEN", "Simulations are disabled outside synthetic demo sessions", trace_id)

    action = (body.get("action") or "").strip().lower()
    now = int(time.time())
    ttl = now + 3600

    if action == "pause_planner":
        expires_at = now + min(int(body.get("ttlSeconds", 15)), 30)
        table.put_item(
            Item={
                "PK": pk,
                "SK": "BARRIER#PLANNER",
                "paused": True,
                "expiresAt": expires_at,
                "ttl": ttl,
            }
        )
        return _resp(200, {"weddingId": wedding_id, "action": action, "paused": True, "expiresAt": expires_at})

    if action == "resume_planner":
        table.put_item(
            Item={"PK": pk, "SK": "BARRIER#PLANNER", "paused": False, "expiresAt": now, "ttl": ttl}
        )
        return _resp(200, {"weddingId": wedding_id, "action": action, "paused": False})

    if action == "reset":
        gen = int(meta.get("sessionGeneration", 1)) + 1
        table.update_item(
            Key={"PK": pk, "SK": "META"},
            UpdateExpression="SET sessionGeneration = :g",
            ExpressionAttributeValues={":g": gen},
        )
        return _resp(200, {"weddingId": wedding_id, "action": action, "sessionGeneration": gen})

    return _err(422, "INVALID_SIMULATION_ACTION", "Supported actions: pause_planner, resume_planner, reset", trace_id)


def _handle_post_events(table: Any, wedding_id: str, body: dict[str, Any], idempotency_key: str, trace_id: str) -> dict[str, Any]:
    event_id = (body.get("eventId") or "").strip()
    if not event_id:
        return _err(400, "MISSING_EVENT_ID", "eventId is required", trace_id)
    idem_key = idempotency_key or f"event:{event_id}"
    req_hash = payload_hash(body)

    existing = table.get_item(Key={"PK": f"WED#{wedding_id}", "SK": f"IDEMPOTENCY#{idem_key}"}, ConsistentRead=True).get("Item")
    if existing:
        if existing.get("requestHash") != req_hash:
            return _err(409, "IDEMPOTENCY_CONFLICT", "Idempotency key reused with different payload", trace_id)
        return _resp(200, existing["responseBody"])

    table_name = os.environ["TABLE_NAME"]
    t0 = time.monotonic()
    conflicts = 0
    for attempt in range(3):
        try:
            snapshot = load_consistent_snapshot(table, wedding_id)
            if not snapshot:
                return _err(404, "WEDDING_NOT_FOUND", "Wedding not found", trace_id)

            # Demo-only race barrier check (short-lived, auto-expires)
            if snapshot["meta"].get("isDemo"):
                barrier = table.get_item(Key={"PK": f"WED#{wedding_id}", "SK": "BARRIER#PLANNER"}, ConsistentRead=True).get("Item")
                if barrier and barrier.get("paused") and int(barrier.get("expiresAt", 0)) > int(time.time()):
                    time.sleep(0.5)

            proposal = solve_stub(snapshot, body)
            actions, _, result_summary = build_event_repair_actions(
                table_name, wedding_id, snapshot["revision"], body, proposal, idem_key, req_hash
            )
            execute_transact_write(_ddb_client, actions)
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            print(json.dumps({"level": "INFO", "component": "events", "traceId": trace_id, "weddingId": wedding_id, "revision": result_summary["resultingRevision"], "solveDurationMs": elapsed_ms, "conflictCount": conflicts}))
            return _resp(200, result_summary)
        except TransactionLimitError as exc:
            return _err(422, "TRANSACTION_LIMIT_EXCEEDED", str(exc), trace_id)
        except TransactionConflictError:
            conflicts += 1
            if attempt < 2:
                time.sleep(0.05 * (2**attempt) + random.uniform(0, 0.05))
                continue
            return _err(409, "REVISION_CONFLICT", "Concurrent update conflict; pending intervention", trace_id, retryable=True)
    return _err(503, "REPAIR_FAILED", "Exhausted retries", trace_id, retryable=True)


def _handle_driver_action(table: Any, session: dict[str, Any], run_id: str, body: dict[str, Any], idempotency_key: str, trace_id: str) -> dict[str, Any]:
    if session.get("role") != "driver":
        return _err(403, "FORBIDDEN", "Only assigned drivers may update run state", trace_id)
    wedding_id = session["weddingId"]
    actor_id = session["actorId"]
    pk = f"WED#{wedding_id}"

    expected_rev = body.get("expectedRevision")
    run_version = body.get("runVersion")
    target_state = (body.get("action") or body.get("state") or "").strip().upper()
    if expected_rev is None or run_version is None or not target_state:
        return _err(400, "MISSING_FIELDS", "expectedRevision, runVersion, and action are required", trace_id)

    idem_key = idempotency_key or f"run:{run_id}:{actor_id}:{run_version}:{target_state}"
    req_hash = payload_hash(body)
    existing = table.get_item(Key={"PK": pk, "SK": f"IDEMPOTENCY#{idem_key}"}, ConsistentRead=True).get("Item")
    if existing:
        if existing.get("requestHash") != req_hash:
            return _err(409, "IDEMPOTENCY_CONFLICT", "Idempotency key reused with different payload", trace_id)
        return _resp(200, existing["responseBody"])

    allowed_from = [k for k, v in ALLOWED_DRIVER_TRANSITIONS.items() if v == target_state]
    if not allowed_from:
        return _err(422, "INVALID_ACTION", f"Unsupported driver state: {target_state}", trace_id)

    new_rev = int(expected_rev) + 1
    new_run_ver = int(run_version) + 1
    new_commitment = "LOCKED" if target_state in ("EN_ROUTE", "ARRIVED", "PICKED_UP", "COMPLETED") else "CONFIRMED"
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    ttl = int(time.time()) + 7 * 24 * 3600

    result_body = {
        "weddingId": wedding_id,
        "runId": run_id,
        "state": target_state,
        "commitment": new_commitment,
        "runVersion": new_run_ver,
        "revision": new_rev,
    }
    table_name = os.environ["TABLE_NAME"]
    actions = [
        {
            "Update": {
                "TableName": table_name,
                "Key": _to_ddb({"PK": pk, "SK": "PLAN"}),
                "ConditionExpression": "revision = :exp_rev",
                "UpdateExpression": "SET revision = :new_rev",
                "ExpressionAttributeValues": _to_ddb({":exp_rev": int(expected_rev), ":new_rev": new_rev}),
            }
        },
        {
            "Update": {
                "TableName": table_name,
                "Key": _to_ddb({"PK": pk, "SK": f"RUN#{run_id}"}),
                "ConditionExpression": "driverId = :drv AND #ver = :exp_ver AND #st = :from_st",
                "UpdateExpression": "SET #st = :to_st, commitment = :comm, #ver = :new_ver",
                "ExpressionAttributeNames": {"#st": "state", "#ver": "version"},
                "ExpressionAttributeValues": _to_ddb(
                    {
                        ":drv": actor_id,
                        ":exp_ver": int(run_version),
                        ":from_st": allowed_from[0],
                        ":to_st": target_state,
                        ":comm": new_commitment,
                        ":new_ver": new_run_ver,
                    }
                ),
            }
        },
        {
            "Put": {
                "TableName": table_name,
                "Item": _to_ddb(
                    {
                        "PK": pk,
                        "SK": f"OUTBOX#{new_rev:06d}#{run_id}#DRIVER_{target_state}",
                        "messageKey": f"{wedding_id}:{new_rev}:{run_id}:DRIVER_{target_state}",
                        "recipientScope": run_id,
                        "revision": new_rev,
                        "changeKind": f"DRIVER_{target_state}",
                        "attemptCount": 0,
                        "deliveryState": "PENDING",
                        "createdAt": now_iso,
                        "ttl": ttl,
                    }
                ),
                "ConditionExpression": "attribute_not_exists(PK)",
            }
        },
        {
            "Put": {
                "TableName": table_name,
                "Item": _to_ddb(
                    {
                        "PK": pk,
                        "SK": f"IDEMPOTENCY#{idem_key}",
                        "requestHash": req_hash,
                        "statusCode": 200,
                        "responseBody": result_body,
                        "ttl": ttl,
                    }
                ),
                "ConditionExpression": "attribute_not_exists(PK)",
            }
        },
    ]

    try:
        execute_transact_write(_ddb_client, actions)
        return _resp(200, result_body)
    except TransactionConflictError:
        plan = table.get_item(Key={"PK": pk, "SK": "PLAN"}, ConsistentRead=True).get("Item", {})
        return _resp(
            409,
            {
                "code": "STALE_VERSION",
                "message": "Schedule revision or run version changed; refresh manifest",
                "traceId": trace_id,
                "retryable": False,
                "currentRevision": plan.get("revision"),
            },
        )


def lambda_handler(event: dict[str, Any], context: object) -> dict[str, Any]:
    trace_id = event.get("requestContext", {}).get("requestId", "local")
    route_key = event.get("routeKey", "")
    path_params = event.get("pathParameters") or {}
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    idempotency_key = (headers.get("idempotency-key") or "").strip()
    table = _dynamodb.Table(os.environ["TABLE_NAME"])

    try:
        body = json.loads(event.get("body") or "{}") if event.get("body") else {}
    except json.JSONDecodeError:
        return _err(400, "MALFORMED_JSON", "Request body must be valid JSON", trace_id)

    try:
        if not isinstance(body, dict):
            return _err(400, "MALFORMED_JSON", "Expected an object", trace_id)
        if route_key == "POST /v1/workspace-links/exchange":
            result = workspaces.role_view(table, body.get("token"))
            return _resp(200, result) if result else _err(404, "LINK_UNAVAILABLE", "Link expired or unavailable", trace_id)

        wedding_id = path_params.get("id", "")
        if workspaces.WORKSPACE_ID.fullmatch(wedding_id):
            claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
            owner = claims.get("sub")
            if not owner:
                return _err(401, "UNAUTHORIZED", "Coordinator sign-in required", trace_id)
            if route_key == "GET /v1/weddings/{id}/board":
                workspace = workspaces.read(table, wedding_id, owner)
                return _resp(200, workspace) if workspace else _err(404, "WORKSPACE_NOT_FOUND", "Workspace not found", trace_id)
            if route_key == "POST /v1/weddings/{id}/imports":
                status, result = workspaces.save(table, wedding_id, owner, body)
                return _resp(status, result)
            if route_key == "POST /v1/weddings/{id}/arrival-check":
                from workspace_feed import lookup
                import re

                board = workspaces.read(table, wedding_id, owner)
                if not board:
                    return _resp(404, {"message": "Workspace unavailable."})
                family = next((f for f in board["wedding"]["families"] if f["id"] == body.get("actor")), None)
                hub = body.get("hub")
                if not family or not isinstance(hub, str) or not re.fullmatch("[A-Z]{2,5}", hub):
                    return _resp(422, {"message": "Select a saved service and valid destination code."})
                mode, service, date = family["mode"], family["service"], family["arrival"][:10]
                key = {"PK": "PROVIDER_LOOKUP", "SK": json.dumps([mode, service, date, hub])}
                now = int(time.time())
                # Reserve the lookup before contacting the provider, including concurrent clicks.
                try:
                    table.put_item(Item={**key, "ttl": now + 900}, ConditionExpression="attribute_not_exists(PK) OR #expiry < :now",
                                   ExpressionAttributeNames={"#expiry": "ttl"}, ExpressionAttributeValues={":now": now})
                except ClientError as exc:
                    if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                        raise
                    cached = table.get_item(Key=key, ConsistentRead=True).get("Item", {})
                    return _resp(200, cached.get("result", {"message": "Lookup already in progress."}))
                stage = os.environ.get("STAGE", "staging")
                param = "train-api-key" if mode == "Train" else "flight-api-key"
                secret = _ssm.get_parameter(Name=f"/baraat-dispatch/{stage}/{param}", WithDecryption=True)["Parameter"]["Value"]
                result = lookup(mode, service, date, hub, "" if secret.startswith("MOCK_") else secret)
                table.put_item(Item={**key, "ttl": now + 900, "result": result})
                return _resp(200, result)
            if route_key == "POST /v1/weddings/{id}/workspace-links":
                status, result = workspaces.issue(table, wedding_id, owner, body)
                return _resp(status, result)
            return _err(404, "ROUTE_NOT_FOUND", "Unsupported custom workspace route", trace_id)

        if route_key == "GET /v1/weddings/{id}/board":
            return _handle_get_board(table, path_params["id"], trace_id)

        if route_key == "GET /v1/weddings/{id}/decisions":
            return _handle_get_decisions(table, path_params["id"], trace_id)

        if route_key == "POST /v1/weddings/{id}/events":
            return _handle_post_events(table, path_params["id"], body, idempotency_key, trace_id)

        if route_key == "POST /v1/weddings/{id}/simulations":
            return _handle_simulations(table, path_params["id"], body, trace_id)

        if route_key == "POST /v1/weddings/{id}/imports":
            return _resp(
                202,
                {
                    "stub": True,
                    "status": "ACCEPTED_STUB",
                    "route": route_key,
                    "weddingId": path_params.get("id"),
                    "traceId": trace_id,
                },
            )

        if route_key == "POST /v1/sessions/exchange":
            return _handle_session_exchange(table, body, trace_id)

        if route_key.startswith("GET /v1/me/") or route_key.startswith("POST /v1/me/"):
            session = _verify_session(headers.get("authorization", ""))
            if not session:
                return _err(401, "UNAUTHORIZED", "Valid scoped session token required", trace_id)

            if route_key == "GET /v1/me/pickup":
                return _handle_me_pickup(table, session, trace_id)
            if route_key == "GET /v1/me/inbox":
                return _handle_me_inbox(table, session)
            if route_key == "POST /v1/me/runs/{id}/actions":
                return _handle_driver_action(table, session, path_params["id"], body, idempotency_key, trace_id)
            return _resp(
                202,
                {
                    "stub": True,
                    "status": "ACCEPTED_STUB",
                    "route": route_key,
                    "actorId": session["actorId"],
                    "traceId": trace_id,
                },
            )

        return _err(404, "ROUTE_NOT_FOUND", f"Unsupported route: {route_key}", trace_id)
    except ClientError as exc:
        return _err(503, "AWS_BACKEND_ERROR", exc.response["Error"]["Code"], trace_id, retryable=True)
