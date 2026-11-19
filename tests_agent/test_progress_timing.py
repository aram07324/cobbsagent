"""Verify phase timing output with a local fake subprocess runner."""

import json
import re
from importlib import import_module
from pathlib import Path

import pytest

import cobbs.sandbox as sandbox

audit = import_module("cobbs.audit")


def _assert_timed_phase(lines: list[str], phase: str) -> None:
    pattern = (
        rf"^\d{{4}}-\d{{2}}-\d{{2}}T\d{{2}}:\d{{2}}:\d{{2}}\.\d{{3}}"
        rf"[+-]\d{{2}}:\d{{2}} \[phase={re.escape(phase)}\] "
        r"elapsed=\d+\.\d{3}s$"
    )
    assert any(re.match(pattern, line) for line in lines), phase


def test_sandbox_and_audit_phases_use_fake_runner(
    tmp_path: Path, monkeypatch, capsys, request: pytest.FixtureRequest,
) -> None:
    sandbox.cleanup_audit_tools()
    request.addfinalizer(sandbox.cleanup_audit_tools)
    source = tmp_path / "source"
    source.mkdir()
    (source / "requirements.txt").write_text("fixture-lib==1\n", encoding="utf-8")
    generated = tmp_path / "generated-sandbox"
    generated_audit_tools = tmp_path / "generated-audit-tools"
    generated_paths = iter((generated, generated_audit_tools))

    def fake_mkdtemp(prefix: str) -> str:
        path = next(generated_paths)
        path.mkdir()
        return str(path)

    def fake_runner(command, cwd: Path, timeout: int = 900):
        args = [str(value) for value in command]
        if "-m" in args and "venv" in args:
            venv = Path(args[-1])
            bindir = "Scripts" if sandbox.sys.platform == "win32" else "bin"
            python_name = "python.exe" if sandbox.sys.platform == "win32" else "python"
            python_path = venv / bindir / python_name
            python_path.parent.mkdir(parents=True, exist_ok=True)
            python_path.touch()
        if "pip_audit" in args:
            return 0, json.dumps({"dependencies": []}), ""
        return 0, "", ""

    monkeypatch.setattr(sandbox.tempfile, "mkdtemp", fake_mkdtemp)
    monkeypatch.setattr(sandbox, "run", fake_runner)
    tmp, work, py = sandbox.make_sandbox(source)
    assert tmp == generated
    installed, _ = sandbox.install(py, work)
    assert installed
    findings, succeeded = audit.audit_result(py, work, run_fn=fake_runner)
    assert succeeded and findings == []

    lines = capsys.readouterr().out.splitlines()
    for phase in (
        "venv create", "requirements install", "venv create audit-tools",
        "audit-tools install", "audit",
    ):
        _assert_timed_phase(lines, phase)
