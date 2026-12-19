"""Local regression coverage for the scheduled poller's fixture and live queries."""

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages/operations/src"))

SPEC = importlib.util.spec_from_file_location("poller_app", ROOT / "aws/src/poller/app.py")
poller = importlib.util.module_from_spec(SPEC)
with patch("boto3.client"):
    SPEC.loader.exec_module(poller)


class PollerTests(unittest.TestCase):
    def test_mock_queries_use_the_fixture_even_with_live_overrides(self):
        """The rehearsal's train and flight must both normalize and publish."""
        with patch.object(poller, "_get_param", return_value="MOCK_UNSET"), patch.object(poller, "_events") as events:
            result = poller.lambda_handler({
                "useMock": True, "serviceDate": "2026-12-20",
                "trainNumber": "12919", "flightNumber": "6E246",
            }, None)
        self.assertTrue(result["trainOk"], result["trainFault"])
        self.assertTrue(result["flightOk"], result["flightFault"])
        calls = events.put_events.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(
            [json.loads(call.kwargs["Entries"][0]["Detail"])["source"] for call in calls],
            ["MOCK_POLLER", "MOCK_POLLER"],
        )

    def test_live_queries_forward_credentials_and_use_existing_client(self):
        """Check live routing without making an upstream request."""
        failed = MagicMock(ok=False, fault=None)
        with patch.object(poller, "_get_param", side_effect=["fixture-train", "fixture-flight"]), \
             patch.object(poller, "UrllibHttpClient") as client, \
             patch.object(poller, "fetch_train", return_value=failed) as train, \
             patch.object(poller, "fetch_flight", return_value=failed) as flight:
            result = poller.lambda_handler({
                "useMock": False, "serviceDate": "2026-12-20",
                "trainNumber": "12919", "flightNumber": "6E246",
            }, None)
        self.assertFalse(result["useMock"])
        for adapter, number, key in [(train, "12919", "fixture-train"), (flight, "6E246", "fixture-flight")]:
            self.assertEqual(adapter.call_args.args[0].service_number, number)
            self.assertEqual(adapter.call_args.args[0].service_date, "2026-12-20")
            self.assertIs(adapter.call_args.kwargs["client"], client.return_value)
            self.assertEqual(adapter.call_args.kwargs["api_key"], key)
        self.assertIsNone(train.call_args.args[0].stop_sequence)
        self.assertTrue(flight.call_args.kwargs["free_tier_mode"])
