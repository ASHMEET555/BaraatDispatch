"""Offline checks for shared arrival lookups and operational planning."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "api"))
import workspace_intelligence as feed
import workspaces


class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.family = {"id": "G1", "mode": "Train", "service": " 12-919 ",
                       "serviceDate": "2026-12-19", "arrival": "2026-12-20T08:05",
                       "people": 2, "bags": 1, "wait": 30, "gate": "Gate 2",
                       "priority": False, "accessible": False}
        self.wedding = {"station": "New Delhi (NDLS)", "airport": "Delhi (DEL)",
                        "families": [self.family, {**self.family, "id": "G2", "service": "12919"}],
                        "cabs": [{"id": "C", "seats": 4, "bags": 4, "accessible": False,
                                  "available": "2026-12-20T08:00"}], "trainMinutes": 35, "flightMinutes": 60}

    def test_operating_date_and_normalization_deduplicate_families(self):
        first, second = self.wedding["families"]
        self.assertEqual(feed.identity(self.wedding, first), ("Train", "12919", "2026-12-19", "NDLS"))
        self.assertEqual(feed.identity(self.wedding, first), feed.identity(self.wedding, second))

    def test_cooldown_returns_saved_observation_without_quota_use(self):
        table = Mock()
        saved = {"status": "DELAYED", "checked": "2026-12-20T02:00:00+00:00"}
        table.get_item.return_value = {"Item": {"result": saved}}
        table.put_item.side_effect = ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
        secret = Mock()
        status, payload = feed.check(table, self.wedding, "G2", secret)
        self.assertEqual((status, payload["observation"]), (200, saved))
        secret.assert_not_called()
        table.update_item.assert_not_called()

    def test_monthly_limit_blocks_lookup(self):
        table = Mock()
        table.get_item.return_value = {}
        table.update_item.side_effect = ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
        with patch.object(feed, "observation") as upstream:
            _, payload = feed.check(table, self.wedding, "G1", lambda _: "fixture-secret")
        self.assertIn("Monthly", payload["message"])
        self.assertEqual(table.update_item.call_args.kwargs["ExpressionAttributeValues"][":limit"], 500)
        upstream.assert_not_called()

    def test_journey_delay_updates_pooled_pickup_and_cancellation_suspends_it(self):
        initial = workspaces.itinerary(self.wedding)
        self.assertEqual(len(initial), 1)
        self.assertEqual(set(initial[0]["families"]), {"G1", "G2"})
        key = "|".join(feed.identity(self.wedding, self.family))
        self.wedding["disruptions"] = {key: {"kind": "Delay", "eta": initial[0]["at"] + 15*60000, "gate": "Gate 4"}}
        delayed = workspaces.itinerary(self.wedding)
        self.assertEqual(delayed[0]["at"], initial[0]["at"] + 25*60000)
        self.assertEqual(delayed[0]["gate"], "Gate 4")
        self.wedding["disruptions"][key]["kind"] = "Cancellation"
        self.assertEqual(workspaces.itinerary(self.wedding), [])

    def test_routing_converts_lon_lat_and_keeps_duration(self):
        table = Mock()
        table.get_item.return_value = {}
        data = b'{"routes":[{"geometry":{"coordinates":[[77,28],[78,29]]},"distance":123,"duration":45}]}'
        with patch.object(feed, "urlopen") as request:
            request.return_value.__enter__.return_value.read.return_value = data
            status, route = feed.road(table, [(28_000_000,77_000_000),(29_000_000,78_000_000)])
        self.assertEqual((status, route), (200, {"line": [[28_000_000,77_000_000],[29_000_000,78_000_000]], "meters": 123, "seconds": 45}))
        self.assertIn("/77.000000,28.000000;78.000000,29.000000?", request.call_args.args[0].full_url)
