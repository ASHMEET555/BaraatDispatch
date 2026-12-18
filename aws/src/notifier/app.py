"""C5 DynamoDB Streams consumer: delivers OUTBOX# records to private INBOX# with deduplication."""

import json
import os
import time
from typing import Any

import boto3
from botocore.exceptions import ClientError

_dynamodb = boto3.resource("dynamodb")


def _unmarshal_str(attr: dict[str, Any] | None, default: str = "") -> str:
    if not attr:
        return default
    return str(attr.get("S", default))


def _unmarshal_num(attr: dict[str, Any] | None, default: int = 0) -> int:
    if not attr:
        return default
    return int(attr.get("N", default))


def process_outbox_record(table: Any, record: dict[str, Any]) -> None:
    """Process a single DynamoDB Stream INSERT record for OUTBOX#."""
    if record.get("eventName") != "INSERT":
        return

    new_img = record.get("dynamodb", {}).get("NewImage") or {}
    pk = _unmarshal_str(new_img.get("PK"))
    sk = _unmarshal_str(new_img.get("SK"))
    if not pk.startswith("WED#") or not sk.startswith("OUTBOX#"):
        return

    recipient = _unmarshal_str(new_img.get("recipientScope"))
    revision = _unmarshal_num(new_img.get("revision"))
    change_kind = _unmarshal_str(new_img.get("changeKind"))
    message_key = _unmarshal_str(new_img.get("messageKey"))
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    ttl = int(time.time()) + 7 * 24 * 3600

    # Check authoritative PLAN revision to ignore obsolete instructions
    plan = table.get_item(Key={"PK": pk, "SK": "PLAN"}, ConsistentRead=True).get("Item", {})
    current_rev = int(plan.get("revision", 0))
    if current_rev > revision:
        table.update_item(
            Key={"PK": pk, "SK": sk},
            UpdateExpression="SET deliveryState = :st, attemptCount = if_not_exists(attemptCount, :z) + :one",
            ExpressionAttributeValues={":st": "OBSOLETE_IGNORED", ":z": 0, ":one": 1},
        )
        return

    inbox_sk = f"INBOX#{recipient}#{revision:06d}#{change_kind}"
    try:
        table.put_item(
            Item={
                "PK": pk,
                "SK": inbox_sk,
                "messageKey": message_key,
                "recipientScope": recipient,
                "revision": revision,
                "changeKind": change_kind,
                "summary": f"Schedule updated (rev {revision}): {change_kind}",
                "createdAt": now_iso,
                "ttl": ttl,
            },
            ConditionExpression="attribute_not_exists(PK)",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        # Duplicate stream delivery — already delivered to inbox

    table.update_item(
        Key={"PK": pk, "SK": sk},
        UpdateExpression="SET deliveryState = :st, attemptCount = if_not_exists(attemptCount, :z) + :one, deliveredAt = :ts",
        ExpressionAttributeValues={":st": "DELIVERED", ":z": 0, ":one": 1, ":ts": now_iso},
    )


def lambda_handler(event: dict[str, Any], context: object) -> dict[str, Any]:
    table = _dynamodb.Table(os.environ["TABLE_NAME"])
    failures: list[dict[str, str]] = []
    processed = 0

    for record in event.get("Records", []):
        seq = record.get("dynamodb", {}).get("SequenceNumber", "")
        try:
            process_outbox_record(table, record)
            processed += 1
        except Exception as exc:
            print(json.dumps({"level": "ERROR", "component": "notifier", "sequence": seq, "error": str(exc)}))
            if seq:
                failures.append({"itemIdentifier": seq})

    print(json.dumps({"level": "INFO", "component": "notifier", "processed": processed, "failures": len(failures)}))
    return {"batchItemFailures": failures}
