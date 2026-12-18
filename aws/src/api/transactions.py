"""C3 atomic DynamoDB transaction helpers, consistent snapshot reads, and outbox builders."""

import hashlib
import json
import time
from decimal import Decimal
from typing import Any

from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

_serializer = TypeSerializer()

MAX_TX_ACTIONS = 100
MAX_TX_BYTES = 3_500_000  # Safe margin below DynamoDB's 4 MB transaction limit

ALLOWED_DRIVER_TRANSITIONS: dict[str, str] = {
    "ASSIGNED": "CONFIRMED",
    "CONFIRMED": "EN_ROUTE",
    "EN_ROUTE": "ARRIVED",
    "ARRIVED": "PICKED_UP",
    "PICKED_UP": "COMPLETED",
}


class TransactionConflictError(Exception):
    def __init__(self, message: str, reasons: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.reasons = reasons or []


class TransactionLimitError(Exception):
    pass


def _to_ddb(item: dict[str, Any]) -> dict[str, Any]:
    """Serialize Python dict to low-level DynamoDB AttributeValue map."""
    def _conv(v: Any) -> Any:
        if isinstance(v, float):
            return Decimal(str(v))
        if isinstance(v, dict):
            return {k: _conv(val) for k, val in v.items()}
        if isinstance(v, list):
            return [_conv(x) for x in v]
        return v

    return {k: _serializer.serialize(_conv(v)) for k, v in item.items()}


def payload_hash(body: dict[str, Any]) -> str:
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_consistent_snapshot(table: Any, wedding_id: str) -> dict[str, Any] | None:
    """Load WED#<id> with ConsistentRead=True and retry if PLAN.revision changes mid-pagination."""
    pk = f"WED#{wedding_id}"
    for _ in range(3):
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

        if not items:
            return None

        plan = next((i for i in items if i.get("SK") == "PLAN"), {})
        rev_before = int(plan.get("revision", 0))
        plan_check = table.get_item(Key={"PK": pk, "SK": "PLAN"}, ConsistentRead=True).get("Item", {})
        rev_after = int(plan_check.get("revision", 0))
        if rev_before != rev_after:
            continue

        meta = next((i for i in items if i.get("SK") == "META"), {})
        return {
            "weddingId": wedding_id,
            "revision": rev_before,
            "meta": meta,
            "plan": plan,
            "groups": [i for i in items if i.get("SK", "").startswith("GROUP#")],
            "cabs": [i for i in items if i.get("SK", "").startswith("CAB#")],
            "runs": [i for i in items if i.get("SK", "").startswith("RUN#")],
            "arrivals": [i for i in items if i.get("SK", "").startswith("ARRIVAL#")],
        }
    raise TransactionConflictError("Snapshot revision changed repeatedly during consistent read")


def execute_transact_write(ddb_client: Any, actions: list[dict[str, Any]]) -> None:
    """Validate 100-action and 4 MB bounds, deduplicate check, and execute TransactWriteItems."""
    if len(actions) > MAX_TX_ACTIONS:
        raise TransactionLimitError(f"Transaction has {len(actions)} actions (limit {MAX_TX_ACTIONS})")

    seen_keys: set[tuple[str, str]] = set()
    for act in actions:
        op = next(iter(act.values()))
        key = op.get("Key") or {"PK": op["Item"]["PK"], "SK": op["Item"]["SK"]}
        pk_sk = (key["PK"]["S"], key["SK"]["S"])
        if pk_sk in seen_keys:
            raise TransactionLimitError(f"Duplicate target item in transaction: {pk_sk}")
        seen_keys.add(pk_sk)

    encoded_size = len(json.dumps(actions).encode("utf-8"))
    if encoded_size > MAX_TX_BYTES:
        raise TransactionLimitError(f"Transaction payload {encoded_size} bytes exceeds safe limit")

    try:
        ddb_client.transact_write_items(TransactItems=actions)
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code == "TransactionCanceledException":
            reasons = exc.response.get("CancellationReasons", [])
            raise TransactionConflictError("Atomic transaction rejected", reasons=reasons) from exc
        raise


def build_event_repair_actions(
    table_name: str,
    wedding_id: str,
    expected_rev: int,
    event: dict[str, Any],
    proposal: dict[str, Any],
    idempotency_key: str,
    req_hash: str,
) -> tuple[list[dict[str, Any]], int, dict[str, Any]]:
    """Build atomic TransactWriteItems for event receipt, arrival, runs, decision, outbox, and idempotency."""
    pk = f"WED#{wedding_id}"
    new_rev = expected_rev + 1
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    ttl = int(time.time()) + 7 * 24 * 3600

    event_id = event["eventId"]
    payload = event.get("payload", {})
    arrival_id = payload.get("arrivalId", "UNKNOWN")
    decision_id = f"DECISION#{new_rev:06d}#{event_id}"

    result_summary = {
        "weddingId": wedding_id,
        "eventId": event_id,
        "baseRevision": expected_rev,
        "resultingRevision": new_rev,
        "stub": proposal.get("stub", True),
        "solverStatus": proposal["solverStatus"],
        "changedRuns": proposal["changedRuns"],
        "unserved": proposal["unserved"],
        "reasons": proposal["reasons"],
    }

    actions: list[dict[str, Any]] = [
        {
            "Update": {
                "TableName": table_name,
                "Key": _to_ddb({"PK": pk, "SK": "PLAN"}),
                "ConditionExpression": "revision = :exp_rev",
                "UpdateExpression": "SET revision = :new_rev, activePlanId = :plan_id, pendingRepair = :pending, #exc = :unserved",
                "ExpressionAttributeNames": {"#exc": "exceptions"},
                "ExpressionAttributeValues": _to_ddb(
                    {
                        ":exp_rev": expected_rev,
                        ":new_rev": new_rev,
                        ":plan_id": f"PLAN-{new_rev}",
                        ":pending": False,
                        ":unserved": proposal["unserved"],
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
                        "SK": f"EVENT#{event_id}",
                        "eventId": event_id,
                        "type": event.get("type", "ARRIVAL_UPDATED"),
                        "source": event.get("source", "API"),
                        "observedAt": event.get("observedAt", now_iso),
                        "payload": payload,
                        "resultingRevision": new_rev,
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
                        "SK": f"ARRIVAL#{arrival_id}",
                        "arrivalId": arrival_id,
                        **payload,
                        "observedAt": event.get("observedAt", now_iso),
                        "ttl": ttl,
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
                        "SK": decision_id,
                        "decisionId": decision_id,
                        "sourceRevision": expected_rev,
                        "resultingRevision": new_rev,
                        "triggeringEvent": event_id,
                        "solverStatus": proposal["solverStatus"],
                        "stub": proposal.get("stub", True),
                        "reasons": proposal["reasons"],
                        "unserved": proposal["unserved"],
                        "createdAt": now_iso,
                        "ttl": ttl,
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
                        "SK": f"IDEMPOTENCY#{idempotency_key}",
                        "requestHash": req_hash,
                        "statusCode": 200,
                        "responseBody": result_summary,
                        "ttl": ttl,
                    }
                ),
                "ConditionExpression": "attribute_not_exists(PK)",
            }
        },
    ]

    for g in proposal.get("updatedGroups", []):
        actions.append(
            {
                "Update": {
                    "TableName": table_name,
                    "Key": _to_ddb({"PK": pk, "SK": f"GROUP#{g['groupId']}"}),
                    "UpdateExpression": "SET readyAt = :ready",
                    "ExpressionAttributeValues": _to_ddb({":ready": g["readyAt"]}),
                }
            }
        )

    for r in proposal.get("changedRuns", []):
        actions.append(
            {
                "Update": {
                    "TableName": table_name,
                    "Key": _to_ddb({"PK": pk, "SK": f"RUN#{r['runId']}"}),
                    "ConditionExpression": "attribute_not_exists(#st) OR (#st <> :en_route AND #st <> :arrived AND #st <> :picked_up)",
                    "UpdateExpression": "SET groupIds = :gids, #ver = if_not_exists(#ver, :zero) + :one",
                    "ExpressionAttributeNames": {"#st": "state", "#ver": "version"},
                    "ExpressionAttributeValues": _to_ddb(
                        {
                            ":gids": r["groupIds"],
                            ":en_route": "EN_ROUTE",
                            ":arrived": "ARRIVED",
                            ":picked_up": "PICKED_UP",
                            ":zero": 0,
                            ":one": 1,
                        }
                    ),
                }
            }
        )

    # Transactional outbox per affected driver/group
    outbox_targets: set[tuple[str, str]] = set()
    for reason in proposal.get("reasons", []):
        if reason.get("code") == "REASSIGNED":
            outbox_targets.add((reason["groupId"], "REASSIGNMENT"))
            outbox_targets.add((reason["toRun"], "MANIFEST_UPDATED"))
    for u in proposal.get("unserved", []):
        outbox_targets.add((u["groupId"], "ESCALATION"))

    for recipient_id, change_kind in sorted(outbox_targets):
        outbox_sk = f"OUTBOX#{new_rev:06d}#{recipient_id}#{change_kind}"
        actions.append(
            {
                "Put": {
                    "TableName": table_name,
                    "Item": _to_ddb(
                        {
                            "PK": pk,
                            "SK": outbox_sk,
                            "messageKey": f"{wedding_id}:{new_rev}:{recipient_id}:{change_kind}",
                            "recipientScope": recipient_id,
                            "revision": new_rev,
                            "changeKind": change_kind,
                            "attemptCount": 0,
                            "deliveryState": "PENDING",
                            "createdAt": now_iso,
                            "ttl": ttl,
                        }
                    ),
                    "ConditionExpression": "attribute_not_exists(PK)",
                }
            }
        )

    return actions, new_rev, result_summary
