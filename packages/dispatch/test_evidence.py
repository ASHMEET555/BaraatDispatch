import pytest

from allocation import preview
from evidence import explain_choices
from simulator import perturb, replay
from test_fixture import load


def test_delay_explains_old_and_new_pickups():
    """Tie the explanation to actual departure, readiness and published capacity."""
    result = replay("delay")
    assert result["eventId"] == "fixture-delay"
    assert set(result["decisions"]) == {"G2"}
    old, selected, alternative = result["decisions"]["G2"]
    assert (old["runId"], old["reason"], old["waitMin"]) == ("R1", "WAIT_LIMIT", -40)
    assert (selected["runId"], selected["outcome"], selected["waitMin"]) == ("R2", "SELECTED", 10)
    assert selected["bagsAvailable"] == selected["bagsNeeded"] == 2
    assert (alternative["runId"], alternative["outcome"], alternative["reason"]) == ("R3", "NOT_SELECTED", None)


def test_race_publishes_only_current_proposal_evidence():
    """A rejected planner write yields a receipt but cannot publish rejected instructions."""
    result = replay("driver-first")
    assert [(row["baseRevision"], row["resultingRevision"], row["observedRevision"])
            for row in result["history"]] == [(1, 2, 2), (1, None, 2), (2, 3, 3)]
    _, locked, selected = result["decisions"]["G2"]
    assert (locked["outcome"], locked["reason"]) == ("BLOCKED", "DRIVER_LOCKED")
    assert selected["runId"] == "R3" and selected["outcome"] == "SELECTED"


@pytest.mark.parametrize(("scenario", "budget", "outcome"), [
    ("delay", 0, "TIMEOUT"),
    ("stale", 50_000, "STALE_IGNORED"),
    ("duplicate", 50_000, "DUPLICATE_IGNORED"),
    ("planner-first", 50_000, "CONFLICT"),
])
def test_non_writing_attempt_has_no_resulting_revision(scenario, budget, outcome):
    """Non-writes preserve the last committed revision and never add a proposal."""
    result = replay(scenario, budget=budget)
    attempt = result["history"][-1]
    assert attempt["outcome"] == outcome
    assert attempt["resultingRevision"] is None
    assert attempt["observedRevision"] == result["board"]["revision"]
    if outcome in {"TIMEOUT", "STALE_IGNORED"}:
        assert result["decisions"] == {}


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("bags", 4, "BAG_CAPACITY"),
    ("accessible", True, "ACCESSIBILITY"),
])
def test_evidence_distinguishes_pooled_capacity_from_accessibility(field, value, reason):
    """Use residual capacity for pooled pickups and preserve hard access constraints."""
    board = load("wedding-101.json")
    perturb(board, "delay")
    board["groups"][1][field] = value
    proposal = preview(board, repair=True)
    assert proposal["unserved"] == ["G2"]
    for run in board["runs"]:
        run["groupIds"] = proposal["assignments"][run["runId"]]
    cab02 = explain_choices(board, proposal)["G2"][1]
    assert (cab02["outcome"], cab02["reason"]) == ("BLOCKED", reason)
    assert cab02["bagsAvailable"] == 2
