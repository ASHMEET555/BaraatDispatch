"""Seed isolated demo tenant WED#101 and SSM Parameter Store secrets for C2."""

import argparse
import hashlib
import json
import secrets
import time
from pathlib import Path

import boto3


def ensure_ssm_secrets(ssm_client: object, stage: str) -> None:
    prefix = f"/baraat-dispatch/{stage}"
    params = {
        f"{prefix}/session-signing-secret": secrets.token_hex(32),
        f"{prefix}/train-api-key": "MOCK_TRAIN_API_KEY_UNSET",
        f"{prefix}/flight-api-key": "MOCK_FLIGHT_API_KEY_UNSET",
    }
    for name, default_val in params.items():
        try:
            ssm_client.get_parameter(Name=name)
            print(f"SSM exists: {name}")
        except ssm_client.exceptions.ParameterNotFound:
            ssm_client.put_parameter(Name=name, Value=default_val, Type="SecureString")
            print(f"SSM created: {name}")


def seed_wedding_101(table: object, fixture_path: Path) -> None:
    data = json.loads(fixture_path.read_text(encoding="utf-8"))
    wid = data["weddingId"]
    pk = f"WED#{wid}"
    ttl_demo = int(time.time()) + 7 * 24 * 3600

    items = [
        {
            "PK": pk,
            "SK": "META",
            "weddingId": wid,
            "timezone": data["timezone"],
            "clock": data["clock"],
            "origin": data["origin"],
            "destination": data["destination"],
            "schemaVersion": data["schemaVersion"],
            "isDemo": True,
            "ttl": ttl_demo,
        },
        {
            "PK": pk,
            "SK": "PLAN",
            "weddingId": wid,
            "revision": data["revision"],
            "activePlanId": "PLAN-1",
            "pendingRepair": False,
            "exceptions": [],
            "ttl": ttl_demo,
        },
    ]

    for g in data["groups"]:
        items.append({"PK": pk, "SK": f"GROUP#{g['groupId']}", **g, "ttl": ttl_demo})

    for c in data["cabs"]:
        items.append({"PK": pk, "SK": f"CAB#{c['cabId']}", **c, "version": 1, "ttl": ttl_demo})

    for r in data["runs"]:
        items.append(
            {
                "PK": pk,
                "SK": f"RUN#{r['runId']}",
                **r,
                "commitment": "CONFIRMED",
                "state": "ASSIGNED",
                "version": 1,
                "ttl": ttl_demo,
            }
        )

    # Seed non-secret demo invite tokens for driver D1 and guest G2 (Mehta)
    demo_invites = [
        ("demo-invite-driver-d1", "driver", "D1"),
        ("demo-invite-guest-g2", "guest", "G2"),
    ]
    for raw_token, role, actor_id in demo_invites:
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        items.append(
            {
                "PK": f"INVITE#{token_hash}",
                "SK": "META",
                "weddingId": wid,
                "role": role,
                "actorId": actor_id,
                "revoked": False,
                "ttl": ttl_demo,
            }
        )

    # Clean existing WED#<id> items so reset starts with zero leftover OUTBOX#/EVENT# records
    existing = table.query(KeyConditionExpression=boto3.dynamodb.conditions.Key("PK").eq(pk)).get("Items", [])
    if existing:
        with table.batch_writer() as del_batch:
            for old in existing:
                del_batch.delete_item(Key={"PK": old["PK"], "SK": old["SK"]})
    with table.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=item)

    print(f"Seeded {len(items)} items for {pk} into {table.name}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="ap-southeast-2")
    parser.add_argument("--stage", default="staging")
    parser.add_argument("--table", default="baraat-dispatch-staging")
    args = parser.parse_args()

    ssm = boto3.client("ssm", region_name=args.region)
    ddb = boto3.resource("dynamodb", region_name=args.region)
    table = ddb.Table(args.table)

    fixture_path = Path(__file__).resolve().parents[2] / "contracts" / "v1" / "wedding-101.json"
    ensure_ssm_secrets(ssm, args.stage)
    seed_wedding_101(table, fixture_path)


if __name__ == "__main__":
    main()
