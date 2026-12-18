import json
from pathlib import Path

from allocation import delay_preview, preview
from test_fixture import load


def test_initial_allocation():
    board = load("wedding-101.json")
    result = preview(board)
    assert result["status"] == "READY"
    assert result["unserved"] == []
    assert result["assignments"] == {r["runId"]: r["groupIds"] for r in board["runs"]}


def test_invalid_import_is_non_mutating():
    board = load("wedding-101.json")
    board["groups"][0]["people"] = True
    before = json.dumps(board)
    result = preview(board)
    assert result["status"] == "INVALID"
    assert "groups row 1" in result["errors"][0]
    assert json.dumps(board) == before


def test_import_requires_board_envelope():
    board = load("wedding-101.json")
    for field in ("schemaVersion", "weddingId", "revision", "timezone", "origin", "destination"):
        malformed = dict(board)
        malformed.pop(field)
        assert preview(malformed)["status"] == "INVALID"


def test_fixture_repair_matches_web_preview():
    board = load("wedding-101.json")
    result = delay_preview(board, load("arrival-updated.json"))
    generated = Path(__file__).resolve().parents[2] / "web/src/repair-preview.json"
    assert result == json.loads(generated.read_text(encoding="utf-8"))
    assert result["diff"] == [{"groupId": "G2", "from": "R1", "to": "R2"}]


def test_delay_event_must_match_board_and_arrival():
    board = load("wedding-101.json")
    event = load("arrival-updated.json")
    event["weddingId"] = "another-wedding"
    assert delay_preview(board, event)["status"] == "INVALID"

    event = load("arrival-updated.json")
    event["type"] = "EXPECTED_DELAY"
    assert delay_preview(board, event)["status"] == "INVALID"

    event = load("arrival-updated.json")
    event["payload"]["arrivalId"] = "unknown-arrival"
    assert delay_preview(board, event)["status"] == "INVALID"


def test_locked_cabs_fall_back_then_escalate():
    board = load("wedding-101.json")
    event = load("arrival-updated.json")
    board["runs"][1]["state"] = "EN_ROUTE"
    result = delay_preview(board, event)
    assert result["diff"] == [{"groupId": "G2", "from": "R1", "to": "R3"}]
    board["runs"][2]["locked"] = True
    result = delay_preview(board, event)
    assert result["unserved"] == ["G2"]
    assert result["assignments"]["R2"] == ["G3"]
    assert result["assignments"]["R3"] == ["G4"]


def test_priority_and_capacity():
    board = load("wedding-101.json")
    board["runs"] = board["runs"][:1]
    board["cabs"][0]["seats"] = 2
    result = preview(board)
    assert result["assignments"]["R1"] == ["G1"]
    assert result["unserved"] == ["G2", "G3", "G4"]


def test_search_budget():
    assert preview(load("wedding-101.json"), budget=1)["status"] == "TIMEOUT"


# An empty manifest needs one search node and can finish at the exact limit.
def test_search_can_finish_on_last_budget_unit():
    board = load("wedding-101.json")
    board["groups"] = []
    for run in board["runs"]:
        run["groupIds"] = []
    assert preview(board, budget=1)["status"] == "READY"


# Finding a feasible pickup does not resolve a still-unexplored better option.
def test_search_timeout_with_unproven_incumbent():
    board = load("wedding-101.json")
    group = board["groups"][1]
    group["readyAt"] = "2026-12-19T05:55:00+05:30"
    board["groups"] = [group]
    for run in board["runs"]:
        run["groupIds"] = []
    # R2 is visited first, but R3 would pick up Mehta ten minutes earlier.
    board["runs"][1]["departure"], board["runs"][2]["departure"] = (
        board["runs"][2]["departure"], board["runs"][1]["departure"]
    )
    assert preview(board, budget=2)["status"] == "TIMEOUT"
    assert preview(board, budget=3)["assignments"]["R3"] == ["G2"]


def test_driver_cannot_staff_multiple_runs_without_travel_data():
    board = load("wedding-101.json")
    board["runs"][1]["driverId"] = board["runs"][0]["driverId"]
    result = preview(board)
    assert result["assignments"]["R1"] == ["G1", "G2"]
    assert result["assignments"]["R2"] == []
