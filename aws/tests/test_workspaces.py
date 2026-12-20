"""Exercise workspace writes, tenant isolation and role projections without AWS calls."""

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "api"))
spec = importlib.util.spec_from_file_location("workspace_api", Path(sys.path[0]) / "app.py")
app = importlib.util.module_from_spec(spec)
with patch("boto3.resource"), patch("boto3.client"):
    spec.loader.exec_module(app)


class MemoryTable:
    def __init__(self):
        self.rows = {}

    def get_item(self, *, Key, **options):
        return {"Item": self.rows.get((Key["PK"], Key["SK"]))}

    def put_item(self, *, Item, ConditionExpression=None, **options):
        key = Item["PK"], Item["SK"]
        existing = self.rows.get(key)
        values = options.get("ExpressionAttributeValues", {})
        conflict = ConditionExpression == "attribute_not_exists(PK)" and existing
        if values:
            conflict = not existing or (existing["revision"], existing["owner"]) != (values[":revision"], values[":owner"])
        if conflict:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
        self.rows[key] = Item


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.table = MemoryTable()
        self.id = str(uuid4())
        self.guest = str(uuid4())
        self.other = str(uuid4())
        self.cab = str(uuid4())
        self.wedding = {
            "id": self.id, "name": "Wedding", "city": "Delhi", "hotel": "Hall", "station": "NDLS",
            "airport": "DEL", "trainMinutes": 35, "flightMinutes": 60,
            "cabs": [{"id": self.cab, "name": "Cab A", "driver": "Arun", "seats": 4, "bags": 6,
                      "accessible": False, "available": "2026-12-19T05:00"}],
            "families": [{"id": key, "name": name, "people": 2, "bags": 2, "priority": False,
                          "accessible": False, "wait": 20, "mode": "Train", "service": "12919",
                          "arrival": "2026-12-19T05:10", "gate": "Gate 4"}
                         for key, name in ((self.guest, "Kapoor"), (self.other, "Gill"))],
            "desks": [],
        }

    def request(self, route, body=None, owner="alice"):
        event = {"routeKey": route, "pathParameters": {"id": self.id},
                 "requestContext": {"authorizer": {"jwt": {"claims": {"sub": owner}}}},
                 "body": json.dumps(body or {})}
        with patch.dict(os.environ, {"TABLE_NAME": "offline-test"}), patch.object(app._dynamodb, "Table", return_value=self.table):
            result = app.lambda_handler(event, None)
        return result["statusCode"], json.loads(result["body"])

    def save(self, revision=0, owner="alice"):
        return self.request("POST /v1/weddings/{id}/imports", {"wedding": self.wedding, "revision": revision}, owner)

    def test_create_load_and_conditional_edits(self):
        self.assertEqual(self.save()[0], 200)
        self.assertEqual(self.request("GET /v1/weddings/{id}/board")[1]["revision"], 1)
        self.assertEqual(self.save(1)[1]["revision"], 2)
        self.assertEqual(self.save(1)[0], 409)

    def test_other_accounts_and_unsigned_requests_cannot_access_workspaces(self):
        self.assertEqual(self.save()[0], 200)
        self.assertEqual(self.request("GET /v1/weddings/{id}/board", owner="bob")[0], 404)
        self.assertEqual(self.save(1, owner="bob")[0], 409)
        self.assertEqual(self.save(owner=None)[0], 401)

    def test_guest_role_link_only_reads_own_family_and_expires(self):
        self.save()
        _, data = self.request("POST /v1/weddings/{id}/workspace-links", {"role": "Guest", "actor": self.guest})
        body = {"token": data["token"]}
        status, view = self.request("POST /v1/workspace-links/exchange", body, owner=None)
        self.assertEqual(status, 200)
        self.assertEqual(view["pickups"][0]["families"], ["Kapoor"])
        self.assertNotIn("wedding", view)
        with patch("workspaces.time.time", return_value=4_000_000_000):
            self.assertEqual(self.request("POST /v1/workspace-links/exchange", body, owner=None)[0], 404)

    def test_invalid_dates_and_duplicate_drivers_are_rejected(self):
        self.wedding["families"][0]["arrival"] = "2026-02-30T10:00"
        self.assertEqual(self.save()[0], 422)
        self.wedding["families"][0]["arrival"] = "2026-12-19T05:10"
        self.wedding["cabs"].append({**self.wedding["cabs"][0], "id": str(uuid4()), "name": "Cab B"})
        self.assertEqual(self.save()[0], 422)

    def test_itinerary_respects_accessibility_and_return_time(self):
        first, second = self.wedding["families"]
        second.update(accessible=True, gate="Gate 5")
        self.assertEqual(len(app.workspaces.itinerary(self.wedding)), 1)
        self.wedding["cabs"][0]["accessible"] = True
        second.update(arrival="2026-12-19T06:15", wait=10)
        runs = app.workspaces.itinerary(self.wedding)
        self.assertEqual(len(runs), 2)
        self.assertEqual(runs[1]["at"], runs[0]["at"] + 70 * 60_000)
        second.update(mode="Flight", wait=40)
        runs = app.workspaces.itinerary(self.wedding)
        self.assertEqual(runs[1]["at"], runs[0]["drop"] + 60 * 60_000)
