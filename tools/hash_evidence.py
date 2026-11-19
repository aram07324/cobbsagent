#!/usr/bin/env python
"""Print SHA-256 hashes for the preserved held-out provenance evidence."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import sys

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from cobbs.heldout_files import is_symlink_or_junction


FIXED_FILES = (
    "heldout_agent_20261117.json",
    "report.resume.json",
)
EVIDENCE_DIRECTORIES = ("traces", "cache", "patches")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_evidence_hashes(root: Path) -> list[tuple[str, str]]:
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"workspace root does not exist: {root}")
    paths: list[Path] = []
    for relative in FIXED_FILES:
        path = root / relative
        if is_symlink_or_junction(path):
            raise ValueError(f"evidence file must not be a symlink: {relative}")
        if not path.is_file():
            raise ValueError(f"required evidence file is missing: {relative}")
        paths.append(path)
    for relative in EVIDENCE_DIRECTORIES:
        directory = root / relative
        if is_symlink_or_junction(directory):
            raise ValueError(f"evidence directory must not be a symlink: {relative}")
        if not directory.is_dir():
            raise ValueError(f"required evidence directory is missing: {relative}")
        for current, dirs, names in os.walk(directory, followlinks=False):
            current_path = Path(current)
            for name in dirs:
                child = current_path / name
                if is_symlink_or_junction(child):
                    raise ValueError(
                        f"evidence directory must not be a symlink: "
                        f"{child.relative_to(root).as_posix()}"
                    )
            for name in names:
                path = current_path / name
                if is_symlink_or_junction(path):
                    raise ValueError(
                        f"evidence file must not be a symlink: "
                        f"{path.relative_to(root).as_posix()}"
                    )
                paths.append(path)
    return [
        (
            path.relative_to(root).as_posix(),
            _sha256_file(path),
        )
        for path in sorted(paths, key=lambda item: item.relative_to(root).as_posix())
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=REPOSITORY_ROOT,
        help="workspace root containing the evidence paths",
    )
    args = parser.parse_args(argv)
    try:
        hashes = collect_evidence_hashes(args.root)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    for relative, digest in hashes:
        print(f"{digest}  {relative}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
