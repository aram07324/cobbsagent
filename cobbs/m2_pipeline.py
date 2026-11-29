"""Milestone-two iterative repair orchestration."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from typing import Any

from .audit import audit_result
from .heldout_files import is_protected_case_path, is_symlink_or_junction
from .m2_metadata import _load_scoring_metadata
from .m2_attempts import process_findings
from .docker_runner import CONTAINER_FLAGS
from .sandbox import (
    clear_docker_run_reports, docker_run_reports, hardened_docker_enabled,
    install, make_sandbox, run_tests,
)
from .progress import log_phase
from .versions import installed_versions

MAX_ROUNDS = 3
INPUT_PRICE_PER_MILLION = 0.0
OUTPUT_PRICE_PER_MILLION = 0.0


def _paths_overlap(first: Path, second: Path) -> bool:
    return first == second or first in second.parents or second in first.parents


def prepare_patched_output_root(
    output_root: Path,
    input_paths: list[Path],
    repository_names: list[str],
    report_paths: list[Path],
) -> Path:
    """Create a new, disjoint output root for held-out patched repositories."""
    root = output_root.expanduser().absolute()
    if os.path.lexists(root):
        raise FileExistsError(f"Patched output root already exists: {root}")
    if not root.parent.is_dir():
        raise ValueError(f"Patched output parent does not exist: {root.parent}")
    if root.parent.name.casefold() != "run_prep":
        raise ValueError("Patched output must be a direct child of run_prep.")
    if is_protected_case_path(root):
        raise ValueError(f"Patched output path is protected: {root}")
    if any(is_symlink_or_junction(path) for path in (root, *root.parents)):
        raise ValueError(f"Patched output path contains a reparse point: {root}")

    resolved_root = root.resolve()
    for path in input_paths:
        if _paths_overlap(resolved_root, path.resolve()):
            raise ValueError(f"Patched output overlaps input path: {path}")
    for path in report_paths:
        if _paths_overlap(resolved_root, path.resolve()):
            raise ValueError(f"Patched output overlaps report path: {path}")

    if any(not name or Path(name).name != name or name in {".", ".."}
           for name in repository_names):
        raise ValueError("Repository names must be safe single path components.")
    normalized_names = [name.casefold() for name in repository_names]
    if len(set(normalized_names)) != len(normalized_names):
        raise ValueError("Repository names collide in the patched output.")

    root.mkdir()
    return root


def _assert_no_reparse_points(root: Path) -> None:
    if is_symlink_or_junction(root):
        raise RuntimeError(f"Refusing reparse point in patched tree: {root}")
    for directory, directories, files in os.walk(root, topdown=True, followlinks=False):
        for name in (*directories, *files):
            candidate = Path(directory) / name
            if is_symlink_or_junction(candidate):
                raise RuntimeError(
                    f"Refusing reparse point in patched tree: {candidate}"
                )


def export_patched_repository(source: Path, destination: Path) -> None:
    """Copy one completed sandbox tree into a new per-case export directory."""
    if not source.is_dir():
        raise RuntimeError(f"Patched source is not a directory: {source}")
    _assert_no_reparse_points(source)
    if os.path.lexists(destination):
        raise RuntimeError(f"Refusing to overwrite patched output: {destination}")
    if not destination.parent.is_dir() or is_symlink_or_junction(destination.parent):
        raise RuntimeError(f"Patched output parent is unavailable: {destination.parent}")
    if _paths_overlap(source.resolve(), destination.resolve()):
        raise RuntimeError("Patched output overlaps its source sandbox.")

    temporary_destination = destination.with_name(
        f".{destination.name}.exporting"
    )
    if os.path.lexists(temporary_destination):
        raise RuntimeError(
            f"Incomplete export already exists: {temporary_destination}"
        )
    try:
        shutil.copytree(source, temporary_destination, symlinks=True)
        _assert_no_reparse_points(temporary_destination)
        temporary_destination.rename(destination)
    except (OSError, shutil.Error, RuntimeError) as exc:
        raise RuntimeError(
            f"Could not export patched repository to {destination}: {exc}"
        ) from exc


def run_repository(
    original: Path, backend: Any, runs: int = 1,
    resume_attempts: list[dict[str, Any]] | None = None,
    scoring_metadata: dict[str, Any] | None = None,
    skip_hidden_tests: bool = False,
    patched_output_dir: Path | None = None,
) -> dict[str, Any]:
    """Upgrade each directly pinned vulnerable package in fresh bounded rounds."""
    if runs < 1:
        raise ValueError("runs must be at least 1")
    docker_mode = hardened_docker_enabled()
    if docker_mode:
        clear_docker_run_reports()
    if scoring_metadata is None:
        scoring_metadata = _load_scoring_metadata(original)
    if docker_mode:
        skip_hidden_tests = True
    tmp, work, py = make_sandbox(original)
    report: dict[str, Any] = {
        "repo": str(original), "baseline": None, "attempts": [],
    }
    if docker_mode:
        report["test_execution"] = {
            "visible_tests": "docker",
            "hidden_tests": "disabled",
            "extra_tests": "disabled",
            "dependency_install": "docker",
            "audit": "host",
        }
    export_ready = False
    try:
        installed, log = install(py, work)
        if not installed:
            report["baseline"] = {"installed": False, "log": log}
            print("Baseline install failed.\n", log)
            export_ready = True
            return report

        latest_versions = installed_versions(py, work)
        tests_started = time.perf_counter()
        try:
            passed, log = run_tests(py, work)
        finally:
            log_phase("baseline tests", tests_started)
        report["baseline"] = {
            "installed": True, "tests_passed": passed, "log": log,
        }
        if not passed:
            print("Baseline tests already failing. Fix those first.")
            export_ready = True
            return report
        findings, audit_succeeded = audit_result(py, work)
        report["baseline"]["audit_succeeded"] = audit_succeeded
        if not audit_succeeded:
            raise RuntimeError("pip-audit returned invalid JSON for the baseline")
        print(f"Found {len(findings)} vulnerable package(s).")
        process_findings(
            original, backend, runs, report, work, findings, passed,
            latest_versions, resume_attempts, scoring_metadata,
            skip_hidden_tests,
        )
        export_ready = True
    finally:
        try:
            if docker_mode:
                run_reports = docker_run_reports()
                wheels_by_filename: dict[str, dict[str, str]] = {}
                for run_report in run_reports:
                    report_wheels = run_report.get("wheels", [])
                    if isinstance(report_wheels, list):
                        for wheel in report_wheels:
                            if (
                                isinstance(wheel, dict)
                                and isinstance(wheel.get("filename"), str)
                                and isinstance(wheel.get("name"), str)
                                and isinstance(wheel.get("sha256"), str)
                            ):
                                wheels_by_filename[wheel["filename"]] = {
                                    key: value for key, value in wheel.items()
                                    if isinstance(key, str) and isinstance(value, str)
                                }
                report["docker_runner"] = {
                    "mode": "offline_wheelhouse",
                    "wheels": list(wheels_by_filename.values()),
                    "network_phases": ["host_download"],
                    "container_flags": (
                        run_reports[-1].get("container_flags", list(CONTAINER_FLAGS))
                        if run_reports else [
                            *CONTAINER_FLAGS,
                            "--mount wheelhouse:read-only",
                            "--mount case:read-only",
                            "--mount packages:read-write during install",
                            "--mount packages:read-only during tests",
                        ]
                    ),
                    "runs": run_reports,
                }
            if patched_output_dir is not None and export_ready:
                export_patched_repository(work, patched_output_dir)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return report
