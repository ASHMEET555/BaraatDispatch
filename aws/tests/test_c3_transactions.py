"""Unit tests for C3 solver stub, transaction bounds, and atomic outbox/receipt builders."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

API_DIR = Path(__file__).resolve().parents[1] / "src" / "api"
CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "v1"
sys.path.insert(0, str(API_DIR))

from solver_stub import solve_stub  # noqa: E402
from transactions import (  # noqa: E402
    TransactionLimitError,
    _to_ddb,
    build_event_repair_actions,
    execute_transact_write,
)


class TestC3Transactions(unittest.TestCase):
    def setUp(self) -> None:
        self.wedding = json.loads((CONTRACTS_DIR / "wedding-101.json").read_text(encoding="utf-8"))
        self.event = json.loads((CONTRACTS_DIR / "arrival-updated.json").read_text(encoding="utf-8"))

    def _snapshot(self) -> dict:
        return {
            "weddingId": self.wedding["weddingId"],
            "revision": self.wedding["revision"],
            "groups": [dict(g) for g in self.wedding["groups"]],
            "cabs": [dict(c) for c in self.wedding["cabs"]],
            "runs": [{**r, "commitment": "CONFIRMED", "state": "ASSIGNED"} for r in self.wedding["runs"]],
        }

    def test_g1_delay_moves_mehta_to_cab_02_when_unlocked(self) -> None:
        proposal = solve_stub(self._snapshot(), self.event)
        self.assertTrue(proposal["stub"])
        self.assertEqual(proposal["solverStatus"], "OPTIMAL_STUB")
        self.assertEqual(proposal["unserved"], [])
        runs_by_id = {r["runId"]: r for r in proposal["changedRuns"]}
        self.assertNotIn("G2", runs_by_id["R1"]["groupIds"])
        self.assertIn("G2", runs_by_id["R2"]["groupIds"])

    def test_g1_delay_moves_mehta_to_cab_03_when_cab_02_locked(self) -> None:
        snap = self._snapshot()
        snap["runs"][1]["commitment"] = "LOCKED"
        proposal = solve_stub(snap, self.event)
        self.assertEqual(proposal["solverStatus"], "OPTIMAL_STUB")
        runs_by_id = {r["runId"]: r for r in proposal["changedRuns"]}
        self.assertIn("G2", runs_by_id["R3"]["groupIds"])

    def test_g1_delay_escalates_when_both_alternatives_locked(self) -> None:
        snap = self._snapshot()
        snap["runs"][1]["commitment"] = "LOCKED"
        snap["runs"][2]["state"] = "EN_ROUTE"
        proposal = solve_stub(snap, self.event)
        self.assertEqual(proposal["solverStatus"], "INFEASIBLE_ESCALATED_STUB")
        self.assertEqual(len(proposal["unserved"]), 1)
        self.assertEqual(proposal["unserved"][0]["groupId"], "G2")

    def test_transaction_limit_rejects_over_100_actions(self) -> None:
        mock_ddb = MagicMock()
        actions = [{"Put": {"TableName": "t", "Item": _to_ddb({"PK": "WED#101", "SK": f"K#{i}"})}} for i in range(101)]
        with self.assertRaises(TransactionLimitError):
            execute_transact_write(mock_ddb, actions)
        mock_ddb.transact_write_items.assert_not_called()

    def test_transaction_rejects_duplicate_target_item(self) -> None:
        mock_ddb = MagicMock()
        actions = [
            {"Put": {"TableName": "t", "Item": _to_ddb({"PK": "WED#101", "SK": "PLAN"})}},
            {"Update": {"TableName": "t", "Key": _to_ddb({"PK": "WED#101", "SK": "PLAN"})}},
        ]
        with self.assertRaises(TransactionLimitError):
            execute_transact_write(mock_ddb, actions)
        mock_ddb.transact_write_items.assert_not_called()

    def test_build_event_repair_actions_executes_cleanly(self) -> None:
        snap = self._snapshot()
        proposal = solve_stub(snap, self.event)
        actions, new_rev, summary = build_event_repair_actions(
            "baraat-dispatch-staging", "101", 1, self.event, proposal, "idem-1", "hash-1"
        )
        self.assertEqual(new_rev, 2)
        self.assertTrue(summary["stub"])
        mock_ddb = MagicMock()
        execute_transact_write(mock_ddb, actions)
        mock_ddb.transact_write_items.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
