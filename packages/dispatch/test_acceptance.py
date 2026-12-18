import json
import subprocess
import sys
from pathlib import Path

import pytest

import acceptance
from acceptance import CASES, load_case, measure
from allocation import preview

CLI = Path(__file__).with_name("preview.py")


# A zero CLI budget must reach both the warm solver and cold child processes.
def test_benchmark_uses_cli_budget(monkeypatch, capsys):
    cold_commands = []
    monkeypatch.setattr(sys, "argv", ["acceptance.py", "--budget", "0"])
    monkeypatch.setattr(acceptance.subprocess, "run", lambda command, **kwargs: cold_commands.append(command))
    acceptance.main()
    report = json.loads(capsys.readouterr().out)
    assert report["nodeBudget"] == 0
    assert len(report["results"]) == 2 * len(CASES)
    assert all(row["metrics"]["status"] == "TIMEOUT" for row in report["results"])
    assert len(cold_commands) == 10 * len(CASES)
    assert all(command[-2:] == ["--budget", "0"] for command in cold_commands)


@pytest.mark.parametrize(("case", "unserved"), [
    ("overnight", []),
    ("midnight-delay", ["G02"]),
    ("accessible-cab-outage", ["G10", "G11"]),
    ("locked-capacity", ["G09"]),
    ("past-departure", ["G08", "G09"]),
])
def test_custom_case_acceptance(case, unserved):
    """Check the expected unserved groups and audit both planners independently."""
    assert case in CASES
    board = load_case(case)
    before = json.dumps(board)
    repair = preview(board, repair=True)
    assert repair["unserved"] == unserved
    greedy = preview(board, repair=True, greedy=True)
    for proposal in (repair, greedy):
        metrics = measure(board, proposal)
        assert metrics["status"] == "READY"
        assert metrics["servedGroups"] + metrics["unservedGroups"] == len(board["groups"])
        for key in ("capacityViolations", "doubleBookings", "lockedRosterChanges", "invalidPickups", "unservedMismatch"):
            assert not metrics[key], (case, key)
    assert json.dumps(board) == before


@pytest.mark.parametrize(("departure", "expected"), [
    ("2026-12-19T18:42:00Z", True),  # Exactly 15 minutes after 23:57 IST.
    ("2026-12-20T00:13:00+05:30", False),
    ("2026-12-19T23:56:00+05:30", False),
])
def test_wait_limit_over_midnight(departure, expected):
    """Use elapsed time across offsets and include the exact wait cap."""
    board = load_case("overnight")
    group = dict(board["groups"][0], readyAt="2026-12-19T23:57:00+05:30")
    board["groups"] = [group]
    board["runs"] = [dict(board["runs"][0], departure=departure, groupIds=[])]
    result = preview(board)
    assert bool(result["assignments"]["R01"]) is expected
    assert result["unserved"] == ([] if expected else [group["groupId"]])


def test_departure_at_clock_is_allowed_but_past_unlocked_departure_is_closed():
    """A started run keeps its roster while a past unlocked run closes."""
    board = load_case("past-departure")
    result = preview(board, repair=True)
    assert result["assignments"]["R01"] == board["runs"][0]["groupIds"]
    assert result["rejections"]["G08"]["R05"] == "DEPARTURE_PASSED"
    board["clock"] = board["runs"][4]["departure"]
    assert preview(board, repair=True)["assignments"]["R05"] == ["G08", "G09"]


@pytest.mark.parametrize(("section", "field", "value"), [
    ("groups", "readyAt", "2026-12-19"),
    ("groups", "readyAt", "2026-12-19T23:40:00"),
    ("groups", "readyAt", "2026-12-19T23:40:00+00:95"),
    ("runs", "departure", "2026-02-30T23:50:00+05:30"),
    ("groups", "accessible", "yes"),
    ("runs", "locked", 1),
    ("cabs", "available", "false"),
    ("cabs", "seats", 0),
])
def test_invalid_import_field_has_row_error(section, field, value):
    """Reject malformed time and safety fields before solving."""
    board = load_case("overnight")
    board[section][0][field] = value
    result = preview(board)
    assert result["status"] == "INVALID"
    assert result["errors"][0].startswith(f"{section} row 1:")


def test_group_count_limit_and_zero_budget():
    """Separate bounded search from a successful all-unserved proposal."""
    board = load_case("overnight")
    sample = board["groups"][0]
    board.update(groups=[dict(sample, groupId=str(i)) for i in range(100)], runs=[])
    result = preview(board)
    assert result["status"] == "READY" and len(result["unserved"]) == 100
    board["groups"].append(dict(sample, groupId="100"))
    assert preview(board)["status"] == "TIMEOUT"
    assert preview(load_case("overnight"), budget=0)["status"] == "TIMEOUT"
    assert preview(load_case("overnight"), budget=True)["status"] == "INVALID"


@pytest.mark.parametrize("payload", [b'{"broken":', b" " * (1024 * 1024 + 1)],
                         ids=["malformed-json", "oversize"])
def test_cli_rejects_invalid_and_oversize_input(tmp_path, payload):
    """Return structured rejection and a failure exit code from the real CLI."""
    path = tmp_path / "import.json"
    path.write_bytes(payload)
    run = subprocess.run([sys.executable, str(CLI), str(path)], capture_output=True, check=False)
    assert run.returncode == 1
    assert json.loads(run.stdout)["status"] == "INVALID"
    assert path.read_bytes() == payload
