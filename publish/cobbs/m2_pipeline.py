"""Milestone-two iterative repair orchestration."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from .audit import audit_result
from .m2_metadata import _load_scoring_metadata
from .m2_attempts import process_findings
from .gemini import GeminiBackend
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

def run_repository(
    original: Path, backend: GeminiBackend, runs: int = 1,
    resume_attempts: list[dict[str, Any]] | None = None,
    scoring_metadata: dict[str, Any] | None = None,
    skip_hidden_tests: bool = False,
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
    try:
        installed, log = install(py, work)
        if not installed:
            report["baseline"] = {"installed": False, "log": log}
            print("Baseline install failed.\n", log)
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
    finally:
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
        shutil.rmtree(tmp, ignore_errors=True)
    return report
