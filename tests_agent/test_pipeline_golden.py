"""Behavioral golden test for a fully simulated dependency repair."""

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

import cobbsagent_m2 as cli

GOLDEN = Path(__file__).parent / "fixtures" / "pipeline_golden.json"
_ADDITIVE_GOLDEN_FIELDS = {
    "patch_integrity", "patch_integrity_details", "integrity_passed",
    "patch_verified", "lifecycle",
}
_LEGACY_GOLDEN_SHA256 = (
    "631d10765892bac0621262dd31a81c2af07918aee99dd3acda252e7b3b220e5a"
)


def _legacy_golden_sha256(report: dict[str, Any]) -> str:
    legacy = json.loads(json.dumps(report))
    for attempt in legacy.get("attempts", []):
        for field in _ADDITIVE_GOLDEN_FIELDS:
            attempt.pop(field, None)
    canonical = json.dumps(legacy, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _simulated_report(tmp_path: Path, monkeypatch: Any) -> dict[str, Any]:
    source = tmp_path / "fake-eval"
    source.mkdir()
    (source / "requirements.txt").write_text("sample==1\n", encoding="utf-8")
    (source / "app.py").write_text("value = 0\n", encoding="utf-8")
    sandbox_root = tmp_path / "sandboxes"
    sandbox_root.mkdir()

    def make_sandbox(repo: Path):
        sandbox = sandbox_root / f"sandbox-{len(list(sandbox_root.iterdir()))}"
        work = sandbox / "repo"
        shutil.copytree(repo, work)
        return sandbox, work, sandbox / "python"

    def audit(py: Path, work: Path):
        version = cli._requirement_version(work, "sample")
        if version == "1":
            return ([{
                "name": "sample", "version": "1", "fix_version": "2",
                "vuln_ids": ["FAKE-ADVISORY"],
            }], True)
        return ([], True)

    tests = iter([
        (True, "baseline"),
        (False, "upgrade broke"),
        (True, "independent verification"),
        (True, "final verification"),
    ])

    class FakeBackend:
        backend_name = "ollama"
        model = "fake-model"

        def __call__(self, system: str, messages: list[dict[str, str]]) -> str:
            raise AssertionError("the fake agent must not contact a backend")

    class FakeTrace:
        path = None

    def fake_agent(
        backend: Any, work: Path, py: Path, package: str, old: str,
        new: str, failing_log: str, trace: Any,
    ) -> dict[str, Any]:
        (work / "app.py").write_text("value = 1\n", encoding="utf-8")
        return {
            "status": "fixed", "summary": "simulated repair",
            "steps_used": 1, "input_tokens": 10, "output_tokens": 5,
        }

    monkeypatch.setattr(cli, "make_sandbox", make_sandbox)
    monkeypatch.setattr(cli, "install", lambda py, work: (True, "installed"))
    monkeypatch.setattr(
        cli, "installed_versions",
        lambda py, work: {
            "sample": cli._requirement_version(work, "sample") or "unknown",
        },
    )
    monkeypatch.setattr(cli, "run_tests", lambda py, work: next(tests))
    monkeypatch.setattr(cli, "audit_result", audit)
    monkeypatch.setattr(cli, "run_agent", fake_agent)
    monkeypatch.setattr(cli, "Trace", FakeTrace)
    monkeypatch.setattr(cli, "save_diff", lambda *args: {})

    return cli.run_repository(
        source, FakeBackend(),
        scoring_metadata={
            "package": "sample", "category": "breaking_easy",
            "agent_expected": "agent_fixed",
        },
    )


def _normalize(report: dict[str, Any]) -> dict[str, Any]:
    normalized = json.loads(json.dumps(report))
    normalized["repo"] = "<repo>"
    for attempt in normalized.get("attempts", []):
        attempt.pop("seconds", None)
        resume_state = attempt.get("resume_state")
        if isinstance(resume_state, dict):
            attempt["resume_state"] = {
                path: content.replace("\r\n", "\n")
                for path, content in resume_state.items()
            }
        for run in attempt.get("runs", []):
            resume_files = run.get("resume_files")
            if isinstance(resume_files, dict):
                run["resume_files"] = {
                    path: content.replace("\r\n", "\n")
                    for path, content in resume_files.items()
                }
    return normalized


def test_full_fake_pipeline_matches_normalized_golden(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    report = _normalize(_simulated_report(tmp_path, monkeypatch))
    if os.environ.get("COBBSAGENT_UPDATE_GOLDEN") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert _legacy_golden_sha256(golden) == _LEGACY_GOLDEN_SHA256
    assert report == golden


def test_phase_timing_is_printed_by_existing_fake_pipeline(
    tmp_path: Path, monkeypatch: Any, capsys: Any,
) -> None:
    _simulated_report(tmp_path, monkeypatch)
    lines = capsys.readouterr().out.splitlines()
    for phase in ("baseline tests", "finalize", "attempt sample"):
        pattern = (
            rf"^\d{{4}}-\d{{2}}-\d{{2}}T\d{{2}}:\d{{2}}:\d{{2}}\.\d{{3}}"
            rf"[+-]\d{{2}}:\d{{2}} \[phase={re.escape(phase)}\] "
            r"elapsed=\d+\.\d{3}s$"
        )
        assert any(re.match(pattern, line) for line in lines), phase
