"""Capture one observation per provider for the local Arrivals dashboard."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages/operations/src"))

from operations.live_probe import run_probe  # noqa: E402

CACHE = ROOT / ".env.arrivals.json"
FIELDS = ("serviceNumber", "serviceDate", "destination", "status",
          "scheduledAt", "estimatedAt", "actualAt", "observedAt")


def snapshot(report):
    """Keep only display fields, never raw payloads, fault messages or headers."""
    feeds = []
    for feed in report["results"].values():
        summary = feed.get("observationSummary", {})
        fault = feed.get("fault", {})
        feeds.append({
            "provider": feed["provider"],
            "mode": feed["mode"],
            "outcome": feed["outcome"],
            "observation": {field: summary.get(field) for field in FIELDS} if summary else None,
            "fault": {"kind": fault.get("kind"), "statusCode": fault.get("statusCode")} if fault else None,
        })
    return {"capturedAt": report["probedAt"], "feeds": feeds}


def main():
    # The existing probe uses one attempt per provider; discovery requests one flight.
    captured = snapshot(run_probe(env_file=str(ROOT / ".env"), any_flight=True, limit=1))
    pending = CACHE.with_suffix(".tmp")
    pending.write_text(json.dumps(captured, indent=2), encoding="utf-8")
    pending.replace(CACHE)
    for feed in captured["feeds"]:
        status = feed["fault"] or {}
        print(feed["provider"], feed["outcome"], status.get("kind") or "", status.get("statusCode") or "")


if __name__ == "__main__":
    main()
