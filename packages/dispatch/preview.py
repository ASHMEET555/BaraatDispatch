import argparse
import json
import sys
from pathlib import Path

from allocation import delay_preview, preview

fixtures = Path(__file__).resolve().parents[2] / "contracts/v1"


def main():
    parser = argparse.ArgumentParser(description="Preview a local dispatch import without writing a plan.")
    parser.add_argument("board", type=Path, nargs="?", default=fixtures / "wedding-101.json")
    parser.add_argument("--fixture-delay", action="store_true", help="Replay G1 with the canonical 45-minute delay")
    args = parser.parse_args()
    if args.fixture_delay and args.board.resolve() != fixtures / "wedding-101.json":
        parser.error("--fixture-delay requires the canonical fixture")
    try:
        with args.board.open("rb") as source:
            contents = source.read(1024 * 1024 + 1)
        if len(contents) > 1024 * 1024:
            raise ValueError("preview input exceeds 1 MiB")
        board = json.loads(contents)
        result = delay_preview(board, json.loads((fixtures / "arrival-updated.json").read_text())) if args.fixture_delay else preview(board)
    except (OSError, ValueError, RecursionError) as error:
        result = {"status": "INVALID", "errors": [str(error)]}
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())
