"""Path roles and access rules for held-out case artifacts."""

from __future__ import annotations

import stat
from pathlib import Path
from pathlib import PurePosixPath, PureWindowsPath

MODEL_SOURCE = "model_source"
PROTECTED = "protected"

_PROTECTED_PARTS = {
    "dev_from_heldout_20261117",
    "heldout",
    "heldout_hidden",
    "heldout_logs",
    "heldout_store",
    "hidden_tests",
    "labels",
    "request_logs",
}


def is_symlink_or_junction(path: Path) -> bool:
    """Detect symlinks and Windows reparse-point junctions."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(getattr(info, "st_file_attributes", 0) & reparse_flag)


def is_test_file(path: str) -> bool:
    """Return whether a path names a test or pytest configuration file."""
    parts = [part.casefold() for part in path.replace("\\", "/").split("/")]
    name = parts[-1]
    return (
        any(part in {"test", "tests"} or part.startswith("tests_") for part in parts)
        or name in {"test.py", "tests.py", "conftest.py"}
        or name.startswith(("test_", "test-", "tests_", "tests-"))
        or name.endswith(("_test.py", "_tests.py"))
    )

def is_protected_case_path(path: str | Path) -> bool:
    """Return whether a case-copy path contains protected evaluation artifacts."""
    parts = str(path).replace("\\", "/").split("/")
    return any(
        part.casefold() in {
            "hidden_tests", "labels", "expected.json",
            "heldout_store", "heldout_logs",
        }
        or part.casefold() in {"manifest.json", "manifest.sha256"}
        or part.casefold().startswith("manifest.")
        or part.casefold().endswith(".sha256")
        for part in parts
    )


def ignore_protected_case_artifacts(
    directory: str, names: list[str],
) -> set[str]:
    """Ignore protected files and directories during recursive case copies."""
    return {
        name for name in names
        if is_protected_case_path(Path(directory) / name)
    }


def file_role(path: str, *, heldout: bool) -> str:
    """Classify a manifest path; files without an explicit source role are protected."""
    normalized = path.replace("\\", "/")
    posix_parts = [part.casefold() for part in PurePosixPath(normalized).parts]
    windows_parts = [part.casefold() for part in PureWindowsPath(normalized).parts]
    parts = set(posix_parts + windows_parts)
    name = posix_parts[-1] if posix_parts else ""

    if (
        parts & _PROTECTED_PARTS
        or name == "expected.json"
        or name in {"manifest.json", "manifest.sha256"}
        or name.startswith("manifest.")
        or name.endswith(".sha256")
        or name.endswith((".sha256", ".sha256.json"))
        or (heldout and is_test_file(normalized))
    ):
        return PROTECTED
    if heldout and name.endswith(".py"):
        return MODEL_SOURCE
    return PROTECTED if heldout else MODEL_SOURCE
