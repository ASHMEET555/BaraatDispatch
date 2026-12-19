"""Check what the dashboard can receive without contacting providers."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

SPEC = spec_from_file_location("capture_arrivals", Path(__file__).with_name("capture-arrivals.py"))
capture = module_from_spec(SPEC)
SPEC.loader.exec_module(capture)


class SnapshotTest(unittest.TestCase):
    def test_success_and_fault_keep_only_display_fields(self):
        report = {"probedAt": "2026-12-19T12:00:00+05:30", "results": {
            "train": {
                "provider": "railradar", "mode": "TRAIN", "outcome": "LIVE_SUCCESS",
                "observationSummary": {"serviceNumber": "12919", "status": "DELAYED", "raw": "private"},
                "rateLimitHeaders": {"x-request-id": "private"},
            },
            "flight": {
                "provider": "aviationstack", "mode": "FLIGHT", "outcome": "LIVE_FAULT",
                "fault": {"kind": "RATE_LIMITED", "statusCode": 429, "message": "private"},
            },
        }}
        train, flight = capture.snapshot(report)["feeds"]
        self.assertEqual(train["observation"]["serviceNumber"], "12919")
        self.assertNotIn("raw", train["observation"])
        self.assertNotIn("rateLimitHeaders", train)
        self.assertIsNone(flight["observation"])
        self.assertEqual(flight["fault"], {"kind": "RATE_LIMITED", "statusCode": 429})
