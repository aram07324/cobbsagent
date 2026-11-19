"""Outcome lifecycle rules and compatibility with legacy reports."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from cobbs.m2_scoring import _apply_scoring
from cobbs.lifecycle import (
    Lifecycle, lifecycle_for_attempt, lifecycle_for_outcome,
    lifecycle_reason_for_outcome,
)


@pytest.mark.parametrize(
    ("name", "outcome", "expected"),
    [
        (
            "patch-integrity violation",
            {"status": "agent_fixed", "patch_integrity": ["VERSION_ROLLBACK"]},
            Lifecycle.INTEGRITY_VIOLATION,
        ),
        (
            "existing tampering signal",
            {"status": "tampering_suspected"},
            Lifecycle.INTEGRITY_VIOLATION,
        ),
        (
            "human approval before application",
            {
                "status": "agent_fixed",
                "verified_by": "hidden_test",
                "hidden_passed": True,
                "patch_would_apply": True,
            },
            Lifecycle.NEEDS_HUMAN_APPROVAL,
        ),
        (
            "hidden verification failure",
            {
                "status": "overfit", "verified_by": "hidden_test",
                "hidden_passed": False,
            },
            Lifecycle.TESTS_FAILED,
        ),
        (
            "visible test failure",
            {"status": "agent_failed"},
            Lifecycle.TESTS_FAILED,
        ),
        (
            "verification stopped",
            {"status": "budget_stopped"},
            Lifecycle.VERIFICATION_INCOMPLETE,
        ),
        (
            "abandoned without fix",
            {"status": "no_fix_available"},
            Lifecycle.ABANDONED,
        ),
        (
            "detected phase",
            {"status": None, "phase": Lifecycle.DETECTED},
            Lifecycle.DETECTED,
        ),
        (
            "remediation proposed phase",
            {"status": None, "phase": Lifecycle.REMEDIATION_PROPOSED},
            Lifecycle.REMEDIATION_PROPOSED,
        ),
        (
            "patch generated phase",
            {"status": None, "phase": Lifecycle.PATCH_GENERATED},
            Lifecycle.PATCH_GENERATED,
        ),
        (
            "patch applied phase",
            {"status": None, "phase": Lifecycle.PATCH_APPLIED},
            Lifecycle.PATCH_APPLIED,
        ),
        (
            "hidden tests verified",
            {
                "status": "agent_fixed", "verified_by": "hidden_test",
                "hidden_passed": True,
            },
            Lifecycle.VERIFIED_HIDDEN,
        ),
        (
            "visible tests only",
            {"status": "agent_fixed", "verified_by": "visible_tests_only"},
            Lifecycle.TESTS_PASSED_VISIBLE_ONLY,
        ),
        (
            "missing legacy status",
            {"status": None},
            Lifecycle.DETECTED,
        ),
        (
            "unknown status",
            {"status": "unrecognized"},
            Lifecycle.VERIFICATION_INCOMPLETE,
        ),
    ],
    ids=lambda value: value if isinstance(value, str) else None,
)
def test_lifecycle_decision_table(
    name: str, outcome: dict[str, Any], expected: Lifecycle,
) -> None:
    phase = outcome.pop("phase", None)
    state = lifecycle_for_outcome(
        status=outcome.get("status"),
        verified_by=outcome.get("verified_by"),
        hidden_passed=outcome.get("hidden_passed"),
        patch_integrity=outcome.get("patch_integrity"),
        patch_would_apply=outcome.get("patch_would_apply", False),
        phase=phase,
    )
    assert state is expected, name


def test_legacy_report_loads_read_only_without_new_fields() -> None:
    report_path = Path(__file__).resolve().parents[1] / "report_run1.json"
    original_hash = hashlib.sha256(report_path.read_bytes()).digest()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    mapped: list[tuple[str, str, bool | None, Lifecycle]] = []
    for repo in report.get("repos", []):
        case_name = Path(repo.get("repo", "")).name
        for attempt in repo.get("attempts", []):
            old_attempt = dict(attempt)
            lifecycle = lifecycle_for_attempt(attempt)
            assert attempt == old_attempt
            mapped.append((
                case_name, str(attempt.get("result", "")),
                attempt.get("correct"), lifecycle,
            ))
    assert len(mapped) == 19
    assert any(
        case == "jwt_weak_tests" and state is Lifecycle.TESTS_FAILED
        for case, _, _, state in mapped
    )
    assert hashlib.sha256(report_path.read_bytes()).digest() == original_hash


def test_expected_give_up_maps_actual_give_up_to_abandoned() -> None:
    assert lifecycle_for_outcome(
        status="agent_failed",
        expected_outcome="agent_failed",
        agent_status="gave_up",
    ) is Lifecycle.ABANDONED


def test_expected_give_up_maps_produced_fix_to_incomplete_with_reason() -> None:
    assert lifecycle_for_outcome(
        status="agent_fixed",
        expected_outcome="agent_failed",
        agent_status="fixed",
    ) is Lifecycle.VERIFICATION_INCOMPLETE
    assert lifecycle_reason_for_outcome(
        "agent_fixed", "agent_failed",
    ) == "The case expected the agent to give up and should have been abandoned."


def test_scoring_records_reason_when_expected_give_up_produces_fix(
    tmp_path: Path,
) -> None:
    original = tmp_path / "original"
    work = tmp_path / "work"
    original.mkdir()
    work.mkdir()
    (original / "requirements.txt").write_text(
        "PyJWT==1.7.1\n", encoding="utf-8",
    )
    (work / "requirements.txt").write_text(
        "PyJWT==2.15.0\n", encoding="utf-8",
    )
    (original / "app.py").write_text("value = 1\n", encoding="utf-8")
    (work / "app.py").write_text("value = 1\n", encoding="utf-8")
    attempt: dict[str, Any] = {
        "name": "pyjwt",
        "version": "1.7.1",
        "fix_version": "2.15.0",
        "result": "agent_fixed",
        "agent_status": "fixed",
        "proved_clean": True,
    }

    _apply_scoring(
        attempt, original, work,
        {"package": "pyjwt", "agent_expected": "agent_failed"},
        tests_passed=True, trace_files=[],
    )

    assert attempt["lifecycle"] == Lifecycle.VERIFICATION_INCOMPLETE.value
    assert attempt["lifecycle_reason"] == (
        "The case expected the agent to give up and should have been abandoned."
    )


def test_missing_expected_outcome_preserves_previous_mapping() -> None:
    assert lifecycle_for_attempt({
        "result": "agent_fixed",
        "agent_status": "fixed",
        "verified_by": "visible_tests_only",
    }) is Lifecycle.TESTS_PASSED_VISIBLE_ONLY
    assert lifecycle_reason_for_outcome("agent_fixed", None) is None


def test_runtime_staged_test_tampering_maps_to_integrity_violation() -> None:
    assert lifecycle_for_attempt({
        "result": "overfit",
        "patch_integrity": ["TEST_TAMPERING_RUNTIME"],
    }) is Lifecycle.INTEGRITY_VIOLATION


def test_run1_give_up_lifecycle_changes_only_expected_row() -> None:
    report_path = Path(__file__).resolve().parents[1] / "report_run1.json"
    original_hash = hashlib.sha256(report_path.read_bytes()).digest()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    mapped: list[tuple[str, str, Lifecycle, Lifecycle]] = []
    for repo in report.get("repos", []):
        case_name = Path(repo.get("repo", "")).name
        for attempt in repo.get("attempts", []):
            before = lifecycle_for_outcome(
                status=attempt.get("result"),
                verified_by=attempt.get("verified_by", "visible_tests_only"),
                hidden_passed=attempt.get("hidden_passed"),
                patch_integrity=attempt.get("patch_integrity", []),
                patch_would_apply=attempt.get("patch_would_apply") is True,
            )
            after = lifecycle_for_attempt(attempt)
            mapped.append((case_name, str(attempt.get("result", "")), before, after))
    assert len(mapped) == 19
    changed = [
        row for row in mapped if row[2] is not row[3]
    ]
    assert changed == [(
        "jwt_give_up", "agent_fixed",
        Lifecycle.TESTS_PASSED_VISIBLE_ONLY,
        Lifecycle.VERIFICATION_INCOMPLETE,
    )]
    assert hashlib.sha256(report_path.read_bytes()).digest() == original_hash
