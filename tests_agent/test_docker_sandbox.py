"""The Docker executor is verified with a fake runner and never starts Docker."""

import subprocess
import sys
from pathlib import Path
from typing import Callable, Sequence

import pytest

from cobbs.docker_runner import DockerRunResult
from cobbs import sandbox
from cobbs.sandbox import configured_test_sandbox, run_tests


class FakeDocker:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str], Path, int]] = []

    def __call__(
        self, command: Sequence[str], cwd: Path, timeout: int,
    ) -> tuple[int, str, str]:
        self.calls.append((list(command), cwd, timeout))
        return 0, "ok", ""


def test_docker_mode_uses_hardened_runner_with_injected_runner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    work = tmp_path / "repo"
    work.mkdir()
    fake = FakeDocker()
    calls: list[
        tuple[Path, str, Callable[..., tuple[int, str, str]] | None]
    ] = []

    def hardened_run(
        case: Path, image: str,
        runner: Callable[..., tuple[int, str, str]] | None,
    ) -> DockerRunResult:
        calls.append((case, image, runner))
        return DockerRunResult(True, "ok", {"mode": "offline_wheelhouse"})

    monkeypatch.setattr(sandbox, "run_docker_tests", hardened_run)
    with configured_test_sandbox("docker", "python:test", fake):
        assert sandbox.hardened_docker_enabled()
        assert run_tests(Path("unused"), work) == (True, "ok")
        assert run_tests(Path("unused"), work) == (True, "ok")

    assert calls == [(work, "python:test", fake), (work, "python:test", fake)]
    assert fake.calls == []


def test_hardened_docker_failure_result_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    work = tmp_path / "repo"
    work.mkdir()
    fake = FakeDocker()
    error = "Docker tests timed out after 600s."

    monkeypatch.setattr(
        sandbox, "run_docker_tests",
        lambda *_args, **_kwargs: DockerRunResult(
            False, error, {"mode": "offline_wheelhouse"},
        ),
    )

    with configured_test_sandbox("docker", "python:test", fake):
        passed, log = run_tests(Path("unused"), work)
    assert not passed
    assert log == error
    assert fake.calls == []


def test_venv_test_timeout_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def timeout_runner(
        command: Sequence[str | Path], cwd: Path, timeout: int = 900,
    ) -> tuple[int, str, str]:
        raise subprocess.TimeoutExpired(
            command, timeout, output=b"pytest output", stderr=b"pytest error",
        )

    monkeypatch.setattr("cobbs.sandbox.run", timeout_runner)
    with configured_test_sandbox("venv"):
        passed, log = run_tests(Path("unused"), tmp_path)
    assert not passed
    assert log == (
        "Tests timed out after 900s.\nPartial output:\n"
        "pytest output\npytest error"
    )


def test_vanilla_venv_is_restored_after_docker_context() -> None:
    import tempfile

    with configured_test_sandbox("docker", "python:test", FakeDocker()):
        pass
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "test_smoke.py").write_text(
            "def test_smoke():\n    assert True\n", encoding="utf-8",
        )
        passed, _ = run_tests(Path(sys.executable), work)
    assert passed
    try:
        with configured_test_sandbox("invalid"):
            pass
    except ValueError as exc:
        assert "venv" in str(exc) and "docker" in str(exc)
    else:
        raise AssertionError("invalid mode should be rejected")
