from concurrent.futures import ThreadPoolExecutor
from itertools import product
from random import Random
from threading import Barrier

import pytest

from allocation import instant, preview
from simulator import FixtureStore, perturb, repair, replay
from test_fixture import load


@pytest.mark.parametrize(("scenario", "moves", "unserved", "revision"), [
    ("delay", 1, 0, 2), ("fog", 1, 1, 2), ("minor", 0, 0, 2),
    ("breakdown", 2, 2, 2), ("extra-family", 0, 1, 2), ("stale", 0, 0, 1),
    ("luggage", 1, 1, 2), ("duplicate", 1, 0, 2),
])
def test_scenarios(scenario, moves, unserved, revision):
    result = replay(scenario)
    assert len(result["changes"]) == moves
    assert len(result["escalations"]) == unserved
    assert result["board"]["revision"] == revision
    if scenario in {"stale", "duplicate"}:
        assert result["history"][-1]["outcome"] == {
            "stale": "STALE_IGNORED", "duplicate": "DUPLICATE_IGNORED"
        }[scenario]


def test_both_race_orders_and_escalation_deadline():
    driver = replay("driver-first")
    assert [step["outcome"] for step in driver["history"]] == ["COMMITTED", "CONFLICT", "COMMITTED"]
    assert driver["board"]["runs"][1]["groupIds"] == ["G3"]
    assert driver["board"]["runs"][1]["state"] == "EN_ROUTE"
    assert driver["board"]["runs"][2]["groupIds"] == ["G2", "G4"]
    planner = replay("planner-first")
    assert [step["outcome"] for step in planner["history"]] == ["COMMITTED", "CONFLICT"]
    assert planner["board"]["runs"][1]["groupIds"] == ["G2", "G3"]
    assert "state" not in planner["board"]["runs"][1]
    item, = replay("fog")["escalations"]
    assert (item["groupId"], item["seats"], item["bags"]) == ("G2", 2, 2)
    assert item["deadline"] == "2026-12-19T08:20:00+05:30"


def test_two_threads_cannot_publish_same_revision():
    store = FixtureStore(load("wedding-101.json"))
    ready = Barrier(2, timeout=3)

    def publish(label):
        snapshot = store.read()
        snapshot["label"] = label
        ready.wait()
        return label, store.commit(snapshot, event_id=label)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(pool.map(publish, ["planner", "driver"]))
    assert sorted(results.values()) == ["COMMITTED", "CONFLICT"]
    final = store.read()
    assert final["revision"] == 2
    assert results[final["label"]] == "COMMITTED"


def test_timeout_keeps_original_board():
    result = replay("driver-first", budget=1)
    assert result["history"][-1]["outcome"] == "TIMEOUT"
    assert not result["changes"]
    assert result["board"]["runs"][1]["groupIds"] == ["G3"]
    assert result["board"]["runs"][1]["state"] == "EN_ROUTE"


def test_scope_expands_to_move_other_family_for_coverage():
    board = load("wedding-101.json")
    # G2 can only fit on R2; G3 can move to R3 alongside G4.
    board["cabs"][1]["seats"] = 5
    board["cabs"][2].update(seats=6, bags=5)
    board["groups"][1]["maxWaitMin"] = 15
    affected = perturb(board, "delay")
    result, scope = repair(board, affected, 50_000)
    assert scope == "expanded"
    assert result["assignments"] == {"R1": ["G1"], "R2": ["G2"], "R3": ["G3", "G4"]}


def oracle_score(board, choices):
    groups, runs, cabs = (board[k] for k in ("groups", "runs", "cabs"))
    waits = []
    for group, run_index in zip(groups, choices):
        if run_index is None:
            waits.append(None)
            continue
        wait = (instant(runs[run_index]["departure"]) - instant(group["readyAt"])).total_seconds() / 60
        if not 0 <= wait <= group["maxWaitMin"]:
            return None
        waits.append(wait)
    for i, cab in enumerate(cabs):
        riders = [g for g, choice in zip(groups, choices) if choice == i]
        if sum(g["people"] for g in riders) > cab["seats"] or sum(g["bags"] for g in riders) > cab["bags"]:
            return None
    return (
        sum(g["priority"] and w is None for g, w in zip(groups, waits)),
        waits.count(None),
        0,
        sum(w or 0 for g, w in zip(groups, waits) if g["priority"]),
        sum(w or 0 for w in waits),
        len(set(choices) - {None}),
    )


def test_g1_enumerates_two_complete_solutions():
    board = load("wedding-101.json")
    perturb(board, "delay")
    assert sum(oracle_score(board, choices) is not None for choices in product(range(3), repeat=4)) == 2


@pytest.mark.parametrize("seed", range(50))
def test_seeded_initial_dispatch_matches_oracle(seed):
    rng = Random(seed)
    board = load("wedding-101.json")
    for group in board["groups"]:
        group.update(people=rng.randint(1, 6), bags=rng.randrange(5), maxWaitMin=rng.randrange(61))
    result = preview(board)
    assert result["status"] == "READY"
    owners = {gid: i for i, run in enumerate(board["runs"]) for gid in result["assignments"][run["runId"]]}
    choices = tuple(owners.get(group["groupId"]) for group in board["groups"])
    candidates = (oracle_score(board, option) for option in product([None, 0, 1, 2], repeat=4))
    exact_score = oracle_score(board, choices)
    assert exact_score == min(score for score in candidates if score is not None)
    # The greedy baseline must be feasible and cannot beat the exhaustive optimum.
    greedy = preview(board, greedy=True)
    owners = {gid: i for i, run in enumerate(board["runs"]) for gid in greedy["assignments"][run["runId"]]}
    greedy_choices = tuple(owners.get(group["groupId"]) for group in board["groups"])
    greedy_score = oracle_score(board, greedy_choices)
    assert greedy_score is not None and exact_score <= greedy_score
