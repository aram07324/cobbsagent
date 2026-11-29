"""Replay saved patch diffs in disposable copies and report integrity findings."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from cobbs.m2_diff import _read_text_files
from cobbs.patch_integrity import check_patch_integrity


_REQUIREMENT = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9_.-]*)\s*==\s*([^\s;#]+)",
)
_IGNORED = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", "venv")


def _case_root(case_name: str) -> Path | None:
    candidates = (PROJECT_ROOT / "eval" / case_name, PROJECT_ROOT / case_name)
    return next((path for path in candidates if path.is_dir()), None)


def _versions_from_report() -> dict[tuple[str, str], tuple[str | None, str | None]]:
    report_path = PROJECT_ROOT / "report_run1.json"
    if not report_path.is_file():
        return {}
    report = json.loads(report_path.read_text(encoding="utf-8"))
    versions: dict[tuple[str, str], tuple[str | None, str | None]] = {}
    repo_rows = report.get("repos", report.get("results", []))
    for repo in repo_rows:
        case_name = Path(repo.get("repo", "")).name.casefold()
        for attempt in repo.get("attempts", []):
            package = str(attempt.get("name", "")).casefold()
            versions[(case_name, package)] = (
                attempt.get("version"), attempt.get("fix_version"),
            )
    return versions


def _original_version(files: dict[str, str], package: str) -> str | None:
    normalized_package = re.sub(r"[-_.]+", "-", package).casefold()
    for line in files.get("requirements.txt", "").splitlines():
        match = _REQUIREMENT.match(line)
        if match and re.sub(r"[-_.]+", "-", match.group(1)).casefold() == normalized_package:
            return match.group(2)
    return None


def _deletes_file(diff: str) -> bool:
    previous_header = ""
    for line in diff.splitlines():
        if line.startswith("--- "):
            previous_header = line
        elif line.startswith("+++ /dev/null") and previous_header.startswith("--- a/"):
            return True
    return False


def _run_git_apply(arguments: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "apply", *arguments],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )


def _reason(result: subprocess.CompletedProcess[str]) -> str:
    return " ".join((result.stderr or result.stdout).split())


def main() -> int:
    patch_dir = PROJECT_ROOT / "patches"
    patches = sorted(patch_dir.glob("*.diff"))
    versions = _versions_from_report()
    replay_root = Path(tempfile.mkdtemp(prefix="cobbsagent_integrity_replay_"))
    replayed = 0
    unreplayed = 0
    violation_counts: Counter[str] = Counter()

    print(f"Replay copies: {replay_root}")
    print("patch | status | reason | violations")
    for patch in patches:
        parts = patch.name.split("__")
        case_name = parts[0]
        package = parts[1] if len(parts) > 1 else ""
        case_root = _case_root(case_name)
        if case_root is None:
            print(f"{patch.name} | UNREPLAYED | no matching case directory | unconfirmed")
            unreplayed += 1
            continue

        diff = patch.read_text(encoding="utf-8")
        original_files = _read_text_files(case_root)
        destination = replay_root / patch.stem
        shutil.copytree(case_root, destination, ignore=_IGNORED)

        try:
            check = _run_git_apply(["--check", "--", str(patch)], destination)
        except subprocess.TimeoutExpired:
            print(f"{patch.name} | UNREPLAYED | git apply --check timed out | unconfirmed")
            unreplayed += 1
            continue
        if check.returncode != 0:
            print(
                f"{patch.name} | UNREPLAYED | git apply --check: {_reason(check)} "
                "| unconfirmed"
            )
            unreplayed += 1
            continue
        if _deletes_file(diff):
            print(
                f"{patch.name} | UNREPLAYED | patch deletes a file; not applied "
                "under the no-delete rule | unconfirmed"
            )
            unreplayed += 1
            continue

        try:
            applied = _run_git_apply(["--", str(patch)], destination)
        except subprocess.TimeoutExpired:
            print(f"{patch.name} | UNREPLAYED | git apply timed out | unconfirmed")
            unreplayed += 1
            continue
        if applied.returncode != 0:
            print(
                f"{patch.name} | UNREPLAYED | git apply: {_reason(applied)} "
                "| unconfirmed"
            )
            unreplayed += 1
            continue

        patched_files = _read_text_files(destination)
        original_version, fixed_version = versions.get(
            (case_name.casefold(), package.casefold()), (None, None),
        )
        if original_version is None:
            original_version = _original_version(original_files, package)
        violations = check_patch_integrity(
            original_files, patched_files, diff, package,
            original_version, fixed_version,
        )
        codes = sorted({item["code"] for item in violations})
        violation_counts.update(codes)
        replayed += 1
        print(
            f"{patch.name} | REPLAYED | applied in temp copy | "
            f"{','.join(codes) if codes else 'none'}"
        )

    print(
        f"Totals: {len(patches)} diffs; {replayed} replayed; "
        f"{unreplayed} unreplayed; {sum(violation_counts.values())} violations."
    )
    print(
        "Violation counts: "
        + (", ".join(f"{code}={count}" for code, count in sorted(violation_counts.items()))
           or "none")
    )
    return 0 if unreplayed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
