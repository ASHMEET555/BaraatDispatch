"""C4 EventBridge-triggered Planner Lambda: runs packages/dispatch + atomic DynamoDB commit with retries."""

import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Any

import boto3

# Reuse C3 transaction helpers from api/ or local path
_API_DIR = Path(__file__).resolve().parent
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

from dispatch.allocation import preview as dispatch_preview  # noqa: E402
from solver_stub import solve_stub  # noqa: E402
from transactions import (  # noqa: E402
    TransactionConflictError,
    TransactionLimitError,
    build_event_repair_actions,
    execute_transact_write,
    load_consistent_snapshot,
    payload_hash,
)

_dynamodb = boto3.resource("dynamodb")
_ddb_client = boto3.client("dynamodb")


def lambda_handler(event: dict[str, Any], context: object) -> dict[str, Any]:
    detail = event.get("detail", event)
    wedding_id = str(detail.get("weddingId", "101"))
    event_id = detail.get("eventId", f"eb-{int(time.time())}")
    table_name = os.environ["TABLE_NAME"]
    table = _dynamodb.Table(table_name)

    idem_key = f"planner:{event_id}"
    req_hash = payload_hash(detail)
    existing = table.get_item(Key={"PK": f"WED#{wedding_id}", "SK": f"IDEMPOTENCY#{idem_key}"}, ConsistentRead=True).get("Item")
    if existing:
        return {"status": "duplicate", "eventId": event_id, "result": existing.get("responseBody")}

    for attempt in range(3):
        try:
            snapshot = load_consistent_snapshot(table, wedding_id)
            if not snapshot:
                return {"status": "skipped", "reason": "WEDDING_NOT_FOUND"}

            # Validate board with packages/dispatch, then compute proposal
            board_for_dispatch = {
                "schemaVersion": 1,
                "weddingId": wedding_id,
                "revision": snapshot["revision"],
                "timezone": snapshot["meta"].get("timezone", "Asia/Kolkata"),
                "origin": snapshot["meta"].get("origin", "NDLS"),
                "destination": snapshot["meta"].get("destination", "Hotel"),
                "groups": snapshot["groups"],
                "cabs": snapshot["cabs"],
                "runs": snapshot["runs"],
            }
            dispatch_check = dispatch_preview(board_for_dispatch, repair=True)
            proposal = solve_stub(snapshot, detail)
            proposal["dispatchPreviewStatus"] = dispatch_check.get("status", "UNKNOWN")

            actions, new_rev, summary = build_event_repair_actions(
                table_name, wedding_id, snapshot["revision"], detail, proposal, idem_key, req_hash
            )
            execute_transact_write(_ddb_client, actions)
            return {"status": "committed", "revision": new_rev, "summary": summary}
        except TransactionLimitError as exc:
            return {"status": "rejected", "reason": str(exc)}
        except TransactionConflictError:
            if attempt < 2:
                time.sleep(0.05 * (2**attempt) + random.uniform(0, 0.05))
                continue
            return {"status": "conflict_exhausted", "eventId": event_id}
    return {"status": "failed"}
