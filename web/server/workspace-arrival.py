"""One explicit lookup for one service, returning only display fields."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "packages/operations/src"))
sys.path.insert(0, str(root / "aws/src/api"))
from workspace_feed import lookup
from operations.live_probe import _load_dotenv_if_present, _get_env

mode, number, date, hub = sys.argv[1:]
train = mode == "Train"
key = _get_env("TRAIN_API_KEY" if train else "FLIGHT_API_KEY", _load_dotenv_if_present(root / ".env"))
print(json.dumps(lookup(mode, number, date, hub, key)))
