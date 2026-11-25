#!/usr/bin/env python
"""Create or verify a SHA-256 manifest for held-out files."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from cobbs.heldout_files import file_role, is_symlink_or_junction


def _relative_key(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _enumerate_files(root: Path, excluded: set[str]) -> dict[str, Path]:
    if not root.is_dir():
        raise ValueError(f"directory does not exist: {root}")
    found: dict[str, Path] = {}
    for current, dirs, names in os.walk(root, followlinks=False):
        current_path = Path(current)
        for name in list(dirs):
            candidate = current_path / name
            if is_symlink_or_junction(candidate):
                raise ValueError(f"symlink directories are not allowed: {candidate}")
        dirs[:] = [
            name for name in dirs
            if not is_symlink_or_junction(current_path / name)
        ]
        for name in names:
            path = current_path / name
            if name.casefold() == "probe.txt":
                continue
            if is_symlink_or_junction(path):
                raise ValueError(f"symlink files are not allowed: {path}")
            key = _relative_key(path, root)
            if key in excluded:
                continue
            found[key] = path
    return found


def _build_entries(root: Path, excluded: set[str]) -> list[dict[str, str]]:
    entries = []
    for relative, path in sorted(_enumerate_files(root, excluded).items()):
        entries.append({
            "path": relative,
            "sha256": _sha256_file(path),
            "role": file_role(relative, heldout=True),
        })
    return entries


def _manifest_hash(entries: list[dict[str, str]]) -> str:
    encoded = json.dumps(
        entries, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def create_manifest(root: Path, output: Path) -> tuple[int, str]:
    root = root.resolve()
    output = output.resolve()
    excluded = {_relative_key(output, root)} if output.is_relative_to(root) else set()
    entries = _build_entries(root, excluded)
    document = {
        "schema_version": 1,
        "entries": entries,
        "entries_sha256": _manifest_hash(entries),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    temporary.write_text(
        json.dumps(document, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(output)
    return len(entries), document["entries_sha256"]


def verify_manifest(root: Path, manifest: Path) -> tuple[int, str]:
    root = root.resolve()
    manifest = manifest.resolve()
    if not manifest.is_file():
        raise ValueError(f"manifest does not exist: {manifest}")
    try:
        document: Any = json.loads(manifest.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"could not read manifest: {exc}") from exc
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise ValueError("unsupported manifest schema")
    entries = document.get("entries")
    if not isinstance(entries, list):
        raise ValueError("manifest entries must be a list")
    expected: dict[str, tuple[str, str]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("manifest entry must be an object")
        relative = entry.get("path")
        digest = entry.get("sha256")
        role = entry.get("role")
        if (
            not isinstance(relative, str)
            or not isinstance(digest, str)
            or not isinstance(role, str)
            or role not in {"model_source", "protected"}
        ):
            raise ValueError("manifest entry requires path, sha256, and role")
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or relative in expected:
            raise ValueError(f"invalid or duplicate manifest path: {relative}")
        expected[relative] = (digest, role)
    manifest_key = (
        _relative_key(manifest, root) if manifest.is_relative_to(root) else ""
    )
    actual_files = _enumerate_files(root, {manifest_key, "probe.txt"})
    actual = set(actual_files)
    listed = set(expected)
    if actual != listed:
        missing = sorted(listed - actual)
        extra = sorted(actual - listed)
        raise ValueError(
            f"manifest file set differs (missing={missing}, extra={extra})"
        )
    for relative, path in actual_files.items():
        digest, role = expected[relative]
        if _sha256_file(path) != digest:
            raise ValueError(f"SHA-256 mismatch: {relative}")
        if file_role(relative, heldout=True) != role:
            raise ValueError(f"role mismatch: {relative}")
    actual_hash = _manifest_hash(entries)
    if document.get("entries_sha256") != actual_hash:
        raise ValueError("manifest entries hash mismatch")
    return len(entries), actual_hash


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="create a manifest")
    create.add_argument("directory", type=Path)
    create.add_argument("--output", type=Path, required=True)
    verify = commands.add_parser("verify", help="verify a manifest")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            count, digest = create_manifest(args.directory, args.output)
            print(f"Created manifest: {count} files; entries SHA-256 {digest}")
        else:
            count, digest = verify_manifest(args.directory, args.manifest)
            print(f"Verified manifest: {count} files; entries SHA-256 {digest}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
