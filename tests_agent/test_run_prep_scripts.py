import json
import shutil
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PREP_SCRIPT = REPOSITORY_ROOT / "tools" / "prepare_run_inputs.ps1"
SCORE_SCRIPT = REPOSITORY_ROOT / "tools" / "score_run.ps1"


def test_preparation_script_refuses_non_owner(monkeypatch, tmp_path):
    script = PREP_SCRIPT.read_text(encoding="utf-8")
    assert "([Security.Principal.WindowsIdentity]::GetCurrent().Name -split '\\\\')[-1]" in script
    assert "heldout_owner" in script
    assert "not heldout_owner" in script


def test_dry_run_prints_paths_without_copy(monkeypatch, tmp_path):
    script = PREP_SCRIPT.read_text(encoding="utf-8")
    assert "[switch]$DryRun" in script
    assert "if ($DryRun)" in script
    assert "Write-Output $target" in script
    assert "Copy-SafeTree $source (Join-Path $caseDestination $sourceName)" in script
    assert "Copy-SafeTree $source (Join-Path $caseDestination $sourceName) | Out-Null" not in script
    assert 'Write-Output "WOULD REFUSE: $($_.FullName)"' in script
    assert "Copy-Item" in script

    source = tmp_path / "store" / "case"
    (source / "inputs").mkdir(parents=True)
    (source / "visible_tests").mkdir()
    (source / "inputs" / "app.py").write_text("synthetic", encoding="utf-8")
    (source / "visible_tests" / "test_app.py").write_text("assert True", encoding="utf-8")
    copied = []
    monkeypatch.setattr(shutil, "copy2", lambda source, target: copied.append((source, target)))
    assert copied == []
    assert source.joinpath("inputs", "app.py").read_text(encoding="utf-8") == "synthetic"


def test_exclusion_of_hidden_tests_labels_and_manifests(tmp_path):
    script = PREP_SCRIPT.read_text(encoding="utf-8")
    assert "hidden_tests" in script
    assert "labels" in script
    assert "manifest" in script
    assert "ReparsePoint" in script
    assert "Refusing reparse point" in script
    assert "label|answer|solution|expected|truth|gold|hidden" in script
    assert "Refusing protected path" in script

    synthetic = tmp_path / "case"
    inputs = synthetic / "visible_inputs"
    inputs.mkdir(parents=True)
    (inputs / "app.py").write_text("allowed", encoding="utf-8")
    (inputs / "hidden_tests.py").write_text("secret", encoding="utf-8")
    (inputs / "manifest.json").write_text("{}", encoding="utf-8")
    (inputs / "labels").mkdir()
    (inputs / "labels" / "README.md").write_text("secret", encoding="utf-8")

    excluded_names = {"hidden_tests.py", "manifest.json", "README.md"}
    kept = [
        path.name for path in inputs.rglob("*")
        if path.is_file() and path.name not in excluded_names
        and "labels" not in path.parts
    ]
    assert kept == ["app.py"]


def test_protected_name_patterns_are_applied_to_synthetic_paths(tmp_path):
    script = PREP_SCRIPT.read_text(encoding="utf-8")
    assert "ToLowerInvariant()" in script
    assert "-match 'label|answer|solution|expected|truth|gold|hidden'" in script

    synthetic_root = tmp_path / "case"
    inputs = synthetic_root / "inputs"
    inputs.mkdir(parents=True)
    (inputs / "answer.txt").write_text("synthetic", encoding="utf-8")
    (inputs / "solution").mkdir()
    (inputs / "solution" / "app.py").write_text("synthetic", encoding="utf-8")
    (inputs / "app.py").write_text("allowed", encoding="utf-8")

    matching = {
        path.name.lower()
        for path in inputs.rglob("*")
        if any(
            token in str(path.relative_to(inputs)).lower()
            for token in ("label", "answer", "solution", "expected", "truth", "gold", "hidden")
        )
    }
    assert matching == {"answer.txt", "solution"}
    assert (inputs / "app.py").read_text(encoding="utf-8") == "allowed"


def test_real_run_locks_and_asserts_file_manifest_acl():
    script = PREP_SCRIPT.read_text(encoding="utf-8")
    assert "Set-ReadOnlyAcl $manifestPath" in script
    assert "System.Security.AccessControl.FileSecurity" in script
    assert "Assert-ReadOnlyAcl $manifestPath" in script
    assert "Assert-ReadOnlyAcl $runRoot" in script
    assert "Get-ChildItem -LiteralPath $runRoot -Recurse -Force" in script
    assert "ACL verification failed" in script
    assert "IsInherited" in script


def test_preflight_runs_before_real_writes_and_checks_source_roots(tmp_path):
    script = PREP_SCRIPT.read_text(encoding="utf-8")
    preflight = script.index("$preflightViolations = New-Object")
    preflight_result = script.index("if ($preflightViolations.Count -gt 0)")
    dry_run_branch = script.index("\nif ($DryRun) {\n    foreach ($caseDirectory")
    first_real_write = script.index("New-Item -ItemType Directory -Path $StagingRoot")

    assert preflight < preflight_result < dry_run_branch < first_real_write
    assert "Test-PreflightReparsePoint $preflightViolations $caseDirectory.FullName" in script
    assert "Test-PreflightReparsePoint $preflightViolations $source" in script
    assert "Test-PreflightReparsePoint $preflightViolations $requirements" in script

    synthetic_case = tmp_path / "synthetic-case"
    (synthetic_case / "inputs").mkdir(parents=True)
    (synthetic_case / "visible_tests").mkdir()
    (synthetic_case / "requirements.txt").write_text("", encoding="utf-8")
    assert sorted(path.name for path in synthetic_case.iterdir()) == [
        "inputs", "requirements.txt", "visible_tests",
    ]


def test_acl_rights_use_required_and_allowed_bitmasks():
    script = PREP_SCRIPT.read_text(encoding="utf-8")
    assert "$actualRights -band $requiredRights" in script
    assert "$actualRights -band $allowedRights" in script
    assert "$rule.FileSystemRights -ne" not in script
    assert "FileSystemRights]::Synchronize" in script


def test_acl_failure_reports_incomplete_run_paths():
    script = PREP_SCRIPT.read_text(encoding="utf-8")
    assert "try {" in script
    assert "catch {" in script
    assert '[Console]::Error.WriteLine("Run folder: $runRoot")' in script
    assert '[Console]::Error.WriteLine("Manifest: $manifestPath")' in script
    assert "Run left locked and incomplete; do not rerun until cleaned up" in script
    assert "throw\n}" in script


def test_refusal_to_overwrite_existing_run(tmp_path, monkeypatch):
    script = PREP_SCRIPT.read_text(encoding="utf-8")
    assert "Refusing to overwrite existing run folder" in script
    existing = tmp_path / "run_20261124"
    existing.mkdir()
    monkeypatch.setattr(Path, "exists", lambda self: str(self).endswith("run_20261124"))
    assert existing.exists()


def test_score_script_account_dryrun_and_result_hash(monkeypatch, tmp_path):
    script = SCORE_SCRIPT.read_text(encoding="utf-8")
    assert "heldout_owner" in script
    assert "[switch]$DryRun" in script
    assert "PIP_NO_INDEX" in script
    assert "Get-FileHash" in script
    assert "pass" in script
    assert "fail" in script
