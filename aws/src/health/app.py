"""C1 baseline health and stub verification Lambda handler."""

import json
import os
from datetime import datetime, timezone
import boto3
from botocore.exceptions import ClientError


_dynamodb = boto3.client("dynamodb")


def lambda_handler(event: dict, context: object) -> dict:
    """Return service health and verify DynamoDB table accessibility."""
    table_name = os.environ.get("TABLE_NAME", "")
    stage = os.environ.get("STAGE", "unknown")
    region = os.environ.get("AWS_REGION", "unknown")

    db_status = "UNCONFIGURED"
    if table_name:
        try:
            resp = _dynamodb.describe_table(TableName=table_name)
            db_status = resp["Table"]["TableStatus"]
        except ClientError as exc:
            db_status = f"ERROR:{exc.response['Error']['Code']}"

    body = {
        "status": "ok",
        "stub": True,
        "service": "baraat-dispatch",
        "stage": stage,
        "region": region,
        "tableName": table_name,
        "tableStatus": db_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Cache-Control": "no-store",
        },
        "body": json.dumps(body),
    }
