from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

import cobbs.sandbox as sandbox


@pytest.fixture(autouse=True)
def clear_audit_tools_environment() -> Iterator[None]:
    sandbox.cleanup_audit_tools()
    yield
    sandbox.cleanup_audit_tools()


def _fake_runner(commands: list[list[str]]):
    def run(command, cwd: Path, timeout: int = 900):
        args = [str(part) for part in command]
        commands.append(args)
        if "-m" in args and args[args.index("-m") + 1] == "venv":
            environment = Path(args[-1])
            bindir = "Scripts" if sandbox.sys.platform == "win32" else "bin"
            executable = "python.exe" if sandbox.sys.platform == "win32" else "python"
            python = environment / bindir / executable
            python.parent.mkdir(parents=True, exist_ok=True)
            python.touch()
        return 0, "", ""

    return run


def test_audit_tools_are_created_once_reused_and_cleaned_between_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    commands: list[list[str]] = []
    monkeypatch.setattr(sandbox, "run", _fake_runner(commands))
    cases = []
    for name in ("case-one", "case-two"):
        work = tmp_path / name / "repo"
        work.mkdir(parents=True)
        (work / "requirements.txt").write_text(
            "fixture-project-dependency==1\n", encoding="utf-8",
        )
        cases.append(work)

    project_pythons = [tmp_path / name / "venv" / "python.exe" for name in ("one", "two")]
    first_installed, first_log = sandbox.install(project_pythons[0], cases[0])
    shared_python = sandbox._cached_audit_tool_python()
    assert shared_python is not None
    second_installed, second_log = sandbox.install(project_pythons[1], cases[1])
    reused_python, created = sandbox.ensure_audit_tools_python()

    assert first_installed and second_installed
    assert first_log == second_log == ""
    assert reused_python == shared_python
    assert created is False
    assert sum(
        "-m" in command and command[command.index("-m") + 1] == "venv"
        for command in commands
    ) == 1
    project_installs = [command for command in commands if "-r" in command]
    audit_installs = [
        command for command in commands
        if sandbox.PIP_AUDIT_REQUIREMENT in command
    ]
    assert len(project_installs) == 2
    assert len(audit_installs) == 1
    assert all("pytest" in command for command in project_installs)
    assert all("-r" not in command and "pytest" not in command for command in audit_installs)
    assert Path(audit_installs[0][0]) == shared_python

    phases = capsys.readouterr().out
    assert phases.count("[phase=venv create audit-tools]") == 1
    assert phases.count("[phase=audit-tools install]") == 1
    assert phases.count("[phase=audit-tools reused]") == 1
    audit_root = shared_python.parent.parent.parent
    sandbox.cleanup_audit_tools()
    assert not audit_root.exists()


def test_audit_tools_creation_failure_is_explicit() -> None:
    def failing_runner(command, cwd: Path, timeout: int = 900):
        return 1, "", "venv creation refused"

    with pytest.raises(RuntimeError, match="Audit-tools virtual environment creation failed"):
        sandbox.ensure_audit_tools_python(
            base_python=Path("fixture-python"), runner=failing_runner,
        )


def test_audit_tools_interruption_removes_unregistered_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    audit_root = tmp_path / "audit-tools"
    monkeypatch.setattr(
        sandbox.tempfile, "mkdtemp",
        lambda prefix: str(audit_root.mkdir() or audit_root),
    )

    def interrupt_install(command, cwd: Path, timeout: int = 900):
        args = [str(part) for part in command]
        if "-m" in args and args[args.index("-m") + 1] == "venv":
            environment = Path(args[-1])
            bindir = "Scripts" if sandbox.sys.platform == "win32" else "bin"
            executable = "python.exe" if sandbox.sys.platform == "win32" else "python"
            python = environment / bindir / executable
            python.parent.mkdir(parents=True, exist_ok=True)
            python.touch()
            return 0, "", ""
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        sandbox.ensure_audit_tools_python(
            base_python=Path("fixture-python"), runner=interrupt_install,
        )

    assert not audit_root.exists()


def test_audit_tools_are_not_reused_for_a_different_base_interpreter() -> None:
    commands: list[list[str]] = []
    runner = _fake_runner(commands)

    first_python, first_created = sandbox.ensure_audit_tools_python(
        base_python=Path("interpreter-one"), runner=runner,
    )
    second_python, second_created = sandbox.ensure_audit_tools_python(
        base_python=Path("interpreter-two"), runner=runner,
    )

    assert first_created and second_created
    assert first_python != second_python
