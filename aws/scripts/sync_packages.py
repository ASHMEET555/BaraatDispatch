"""Sync pure-Python packages/dispatch and packages/operations into aws/layers/packages/python for SAM."""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAYER_PY = ROOT / "aws" / "layers" / "packages" / "python"


def main() -> None:
    if LAYER_PY.exists():
        shutil.rmtree(LAYER_PY)
    LAYER_PY.mkdir(parents=True, exist_ok=True)

    # Copy packages/dispatch/*.py -> dispatch/
    dispatch_dst = LAYER_PY / "dispatch"
    dispatch_dst.mkdir(parents=True, exist_ok=True)
    (dispatch_dst / "__init__.py").write_text("", encoding="utf-8")
    for py_file in (ROOT / "packages" / "dispatch").glob("*.py"):
        if not py_file.name.startswith("test_"):
            shutil.copy2(py_file, dispatch_dst / py_file.name)

    # Copy packages/operations/src/operations -> operations/
    ops_src = ROOT / "packages" / "operations" / "src" / "operations"
    ops_dst = LAYER_PY / "operations"
    shutil.copytree(ops_src, ops_dst)

    # Share C3 transaction & stub helpers across Lambdas
    for helper in ("transactions.py", "solver_stub.py"):
        shutil.copy2(ROOT / "aws" / "src" / "api" / helper, LAYER_PY / helper)

    print(f"Synced dispatch, operations, and helpers into {LAYER_PY}")


if __name__ == "__main__":
    main()
