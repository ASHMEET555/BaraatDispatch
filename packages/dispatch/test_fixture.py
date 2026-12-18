import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from interfaces import FixtureClock

DATA = Path(__file__).resolve().parents[2] / "contracts/v1"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def test_clock():
    start = datetime.fromisoformat(load("wedding-101.json")["clock"])
    clock = FixtureClock(start)
    assert clock.now() == start
    clock.advance(45)
    assert clock.now() == start + timedelta(minutes=45)
    with pytest.raises(ValueError):
        FixtureClock(datetime(2026, 12, 19))


def test_initial_manifest():
    board = load("wedding-101.json")
    assigned = [gid for run in board["runs"] for gid in run["groupIds"]]
    assert sorted(assigned) == sorted(group["groupId"] for group in board["groups"])
    assert [r["cabId"] for r in board["runs"]] == [c["cabId"] for c in board["cabs"]]


def test_canonical_event():
    board = load("wedding-101.json")
    event = load("arrival-updated.json")
    expected = load("expected-delay.json")
    assert event["weddingId"] == board["weddingId"] == "101"
    assert event["eventId"] == expected["eventId"]
    group = next(g for g in board["groups"] if g["groupId"] == expected["groupId"])
    assert group["arrivalId"] == event["payload"]["arrivalId"]
    ready = datetime.fromisoformat(event["payload"]["estimatedAt"]) + timedelta(minutes=10)
    assert ready == datetime.fromisoformat(expected["readyAt"])
    run = next(r for r in board["runs"] if r["cabId"] == expected["preferredCab"])
    assert datetime.fromisoformat(run["departure"]) - ready == timedelta(minutes=expected["waitMin"])
