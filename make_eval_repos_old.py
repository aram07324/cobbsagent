"""Create a folder of evaluation repos for the Cobbs dependency agent."""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVAL = ROOT / "eval"


def main() -> None:
    if EVAL.exists():
        shutil.rmtree(EVAL)
    EVAL.mkdir(parents=True, exist_ok=True)
    for repo_name in ("demo-repo", "demo-repo-breaking"):
        src = ROOT / repo_name
        dst = EVAL / repo_name
        shutil.copytree(src, dst, dirs_exist_ok=True)
        print(f"created {dst}")


if __name__ == "__main__":
    main()
