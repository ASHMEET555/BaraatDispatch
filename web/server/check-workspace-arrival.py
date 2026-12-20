"""Local manual lookup with persistent quota and per-service cooldown."""
import json
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "aws/src/api"), str(root / "packages/operations/src")]
from workspace_intelligence import observation
from operations.live_probe import _get_env, _load_dotenv_if_present


def run(identity):
    mode, service, date, hub = identity
    if mode not in ("Train", "Flight") or not re.fullmatch("[A-Z0-9]{2,10}", service) or not re.fullmatch("[A-Z]{2,5}", hub):
        return {"message": "Enter a valid service and include the destination code in the hub name."}
    datetime.strptime(date, "%Y-%m-%d")
    secret = _get_env("TRAIN_API_KEY" if mode == "Train" else "FLIGHT_API_KEY", _load_dotenv_if_present(root / ".env"))
    if not secret or secret.startswith("MOCK_"):
        return {"message": "Local provider credentials unavailable."}
    now = int(time.time())
    key = "|".join(identity)
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    with sqlite3.connect(root / ".env.workspace-feeds") as db:
        db.execute("CREATE TABLE IF NOT EXISTS feed (id TEXT PRIMARY KEY, next INTEGER, observation TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS budget (id TEXT PRIMARY KEY, count INTEGER)")
        db.execute("BEGIN IMMEDIATE")
        cached = db.execute("SELECT next, observation FROM feed WHERE id=?", (key,)).fetchone()
        old = json.loads(cached[1]) if cached and cached[1] else None
        if cached and cached[0] > now:
            return {"observation": old, "source": "Saved observation", "message": "Refresh cooldown is active."}
        budget = mode + month
        row = db.execute("SELECT count FROM budget WHERE id=?", (budget,)).fetchone()
        if row and row[0] >= (500 if mode == "Train" else 100):
            return {"observation": old, "source": "Saved observation", "message": "Monthly local lookup allowance reached."}
        db.execute("INSERT INTO budget VALUES (?,1) ON CONFLICT(id) DO UPDATE SET count=count+1", (budget,))
        db.execute("INSERT INTO feed VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET next=excluded.next",
                   (key, now+900, json.dumps(old)))
    fresh = observation(identity, secret)
    if fresh:
        with sqlite3.connect(root / ".env.workspace-feeds") as db:
            db.execute("UPDATE feed SET observation=? WHERE id=?", (json.dumps(fresh),key))
    return {"observation": fresh or old, "source": "Live observation" if fresh else "Saved observation",
            "message": "" if fresh else "No matching provider observation. Scheduled time retained."}


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1:])))
