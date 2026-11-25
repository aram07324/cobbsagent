"""Offline tests for the fail-closed Docker test runner."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Sequence
import uuid

import pytest

from cobbs import docker_runner, m2_metadata, m2_pipeline, m2_reporting, sandbox


RUN_ID = "0123456789abcdef0123456789abcdef"


class FakeRunner:
    def __init__(self, fault: str | None = None) -> None:
        self.fault = fault
        self.calls: list[tuple[list[str], Path, int]] = []

    def __call__(
        self, command: Sequence[str | Path], cwd: Path, timeout: int = 600,
    ) -> tuple[int, str, str]:
        cmd = [str(part) for part in command]
        self.calls.append((cmd, cwd, timeout))
        if cmd[:2] == ["docker", "info"]:
            if self.fault == "docker":
                raise FileNotFoundError("docker")
            return (1, "", "daemon unavailable") if self.fault == "daemon" else (0, "ok", "")
        if cmd[:3] == ["docker", "image", "inspect"]:
            return (1, "", "missing") if self.fault == "image" else (0, "ok", "")
        if "-m" in cmd and "venv" in cmd:
            return 0, "", ""
        if "-m" in cmd and "download" in cmd:
            if self.fault == "resolution":
                return 1, "", "no compatible wheel"
            wheelhouse = Path(cmd[cmd.index("-d") + 1])
            wheelhouse.mkdir(parents=True, exist_ok=True)
            (wheelhouse / "pyjwt-2.15.0-py3-none-any.whl").write_bytes(b"wheel bytes")
            if self.fault == "non-wheel":
                (wheelhouse / "pyjwt-2.15.0.tar.gz").write_bytes(b"sdist")
            return 0, "", ""
        if cmd[:3] == ["docker", "volume", "create"]:
            return 0, cmd[-1], ""
        if cmd[:2] == ["docker", "create"]:
            return 0, "container-id", ""
        if cmd[:2] == ["docker", "start"] and len(cmd) == 3:
            return 0, "", ""
        if cmd[:3] == ["docker", "start", "--attach"]:
            container = cmd[-1]
            if self.fault == "interrupt" and container.endswith("-install"):
                raise KeyboardInterrupt
            if self.fault == "hash" and container.endswith("-install"):
                return 1, "ERROR: THESE PACKAGES DO NOT MATCH THE HASHES", ""
            if self.fault == "install" and container.endswith("-install"):
                return 1, "pip install failed", ""
            if self.fault == "tests" and container.endswith("-test"):
                return 5, "pytest failed", ""
            if self.fault == "timeout" and container.endswith("-test"):
                raise subprocess.TimeoutExpired(cmd, timeout)
            return 0, "ok", ""
        if cmd[:3] == ["docker", "rm", "--force"]:
            return 0, "", ""
        if cmd[:3] == ["docker", "volume", "rm"]:
            return 0, "", ""
        raise AssertionError(f"unexpected fake-runner command: {cmd}")


def _case(tmp_path: Path) -> Path:
    case = tmp_path / "case"
    case.mkdir()
    (case / "requirements.txt").write_text("PyJWT==2.15.0\n", encoding="utf-8")
    return case


def test_container_commands_have_required_limits_and_no_forbidden_args(
    tmp_path: Path,
) -> None:
    install = docker_runner.build_install_command(
        f"cobbs-test-{RUN_ID}-install", f"cobbs-test-{RUN_ID}-packages",
        tmp_path, tmp_path,
    )
    test = docker_runner.build_test_command(
        f"cobbs-test-{RUN_ID}-test", f"cobbs-test-{RUN_ID}-packages",
        tmp_path,
    )
    holder = docker_runner.build_volume_holder_command(
        f"cobbs-test-{RUN_ID}-volume-holder", f"cobbs-test-{RUN_ID}-packages",
    )
    for command in (install, test, holder):
        assert "--network=none" in command
        assert "--user=10001:10001" in command
        assert "--cap-drop=ALL" in command
        assert "--security-opt=no-new-privileges" in command
        assert "--read-only" in command
        assert "--memory=1g" in command
        assert "--cpus=1" in command
        assert "--pids-limit=128" in command
        assert any(token.startswith("--tmpfs=/tmp:") and "noexec" in token for token in command)
        assert any(token.startswith("--tmpfs=/work:") and "noexec" in token for token in command)
        assert "--network=bridge" not in command
        assert not any(token in {"--privileged", "-e", "--env", "--env-file"} for token in command)
        assert not any("docker.sock" in token.casefold() for token in command)
        mounts = [command[index + 1] for index, value in enumerate(command[:-1]) if value == "--mount"]
        assert all("source=" in mount for mount in mounts)
        sources = [
            mount.split(",")[1].removeprefix("source=")
            for mount in mounts
        ]
        assert all(Path(source).resolve() != Path.home() for source in sources)
    install_mounts = [
        install[index + 1] for index, value in enumerate(install[:-1])
        if value == "--mount"
    ]
    test_mounts = [
        test[index + 1] for index, value in enumerate(test[:-1])
        if value == "--mount"
    ]
    assert any("target=/wheels,readonly" in mount for mount in install_mounts)
    assert any("target=/input,readonly" in mount for mount in install_mounts + test_mounts)
    assert any("target=/packages,readonly" in mount for mount in test_mounts)
    assert not any("target=/packages,readonly" in mount for mount in install_mounts)
    holder_mounts = [
        holder[index + 1] for index, value in enumerate(holder[:-1])
        if value == "--mount"
    ]
    assert any("target=/packages" in mount and "readonly" not in mount for mount in holder_mounts)
    assert "PYTHONPATH" in test[-1]
    assert test[test.index("--entrypoint") + 1] == "python"
    assert "'-m','pytest'" in test[-1]


def test_run_id_and_path_validation_reject_unsafe_values(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="run id"):
        docker_runner.validate_run_id("test;id-123")
    with pytest.raises(ValueError, match="Docker path"):
        docker_runner.build_download_command(
            sys.executable, tmp_path / ".." / "requirements.txt", tmp_path,
        )


def test_run_id_requires_32_lowercase_hex_characters() -> None:
    assert docker_runner.validate_run_id(RUN_ID) == RUN_ID
    for invalid_id in (
        "A" * 32, "g" * 32, "0" * 31, "0" * 33, "",
    ):
        with pytest.raises(ValueError, match="run id"):
            docker_runner.validate_run_id(invalid_id)

    with pytest.raises(ValueError, match="run id"):
        docker_runner.run_docker_tests(
            Path("."), runner=FakeRunner(), run_id="",
        )


def test_wheelhouse_rejects_non_wheel_and_lock_hashes_each_wheel(
    tmp_path: Path,
) -> None:
    wheelhouse = tmp_path / "wheels"
    wheelhouse.mkdir()
    wheel = wheelhouse / "pyjwt-2.15.0-py3-none-any.whl"
    wheel.write_bytes(b"first wheel")
    non_wheel = wheelhouse / "unexpected.txt"
    non_wheel.write_text("not a wheel", encoding="utf-8")
    with pytest.raises(ValueError, match="non-wheel artifact"):
        docker_runner.validate_wheelhouse(wheelhouse)
    non_wheel.unlink()
    wheels = docker_runner.validate_wheelhouse(wheelhouse)
    lock = docker_runner.build_hashed_lock(wheels)
    assert "pyjwt==2.15.0" in lock
    assert f"--hash=sha256:{wheels[0].sha256}" in lock


def test_pip_error_log_redacts_host_temp_home_wheelhouse_and_venv_paths(
    tmp_path: Path,
) -> None:
    class PipPathErrorRunner(FakeRunner):
        def __call__(
            self, command: Sequence[str | Path], cwd: Path, timeout: int = 600,
        ) -> tuple[int, str, str]:
            cmd = [str(part) for part in command]
            if "-m" in cmd and "download" in cmd:
                self.calls.append((cmd, cwd, timeout))
                wheelhouse = Path(cmd[cmd.index("-d") + 1])
                diagnostic = Path(tempfile.gettempdir()) / "diagnostic.txt"
                return (
                    1, "",
                    f"pip failed: {cmd[0]} {wheelhouse} {diagnostic} {Path.home()}",
                )
            return super().__call__(command, cwd, timeout)

    result = docker_runner.run_docker_tests(
        _case(tmp_path), runner=PipPathErrorRunner(), run_id=RUN_ID,
    )
    assert not result.passed
    assert "<venv>" in result.log
    assert "<wheelhouse>" in result.log
    assert "<temp>" in result.log
    assert "<home>" in result.log
    assert str(Path(tempfile.gettempdir())) not in result.log
    assert str(Path.home()) not in result.log


def test_sanitize_host_paths_redacts_quote_and_period_suffixes() -> None:
    home = r"C:\Users\someone"
    temp = home + r"\AppData\Local\Temp"
    wheelhouse = temp + r"\cobbs-test-12345678\wheelhouse"

    sanitized = docker_runner.sanitize_host_paths(
        f'"{wheelhouse}" {wheelhouse}.', temp, home,
    )

    assert sanitized == '"<wheelhouse>" <wheelhouse>.'


def test_sanitize_host_paths_resolves_windows_temp_alias() -> None:
    temp_alias = tempfile.gettempdir()
    temp_path = str(Path(temp_alias).resolve())
    value = f"{temp_path}\\diagnostic.txt"

    sanitized = docker_runner.sanitize_host_paths(
        value, temp_alias, Path.home(),
    )

    assert sanitized == "<temp>\\diagnostic.txt"


def test_sanitize_host_paths_preserves_similarly_named_paths() -> None:
    home = r"C:\Users\someone"
    temp = r"D:\Temp"
    value = f"{home}2 {temp}x"

    assert docker_runner.sanitize_host_paths(value, temp, home) == value


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("docker", "Docker not available"),
        ("image", "Image missing"),
        ("resolution", "Wheel resolution failed"),
        ("non-wheel", "non-wheel artifact"),
        ("hash", "Hash mismatch"),
        ("install", "Install failed"),
        ("tests", "Tests failed"),
        ("timeout", "Timeout"),
    ],
)
def test_docker_runner_errors_fail_closed(
    tmp_path: Path, fault: str, expected: str,
) -> None:
    result = docker_runner.run_docker_tests(
        _case(tmp_path), runner=FakeRunner(fault), run_id=RUN_ID,
    )
    assert not result.passed
    assert expected.casefold() in result.log.casefold()


@pytest.mark.parametrize("fault", [None, "install", "tests", "timeout"])
def test_cleanup_removes_only_created_cobbs_test_resources(
    tmp_path: Path, fault: str | None,
) -> None:
    runner = FakeRunner(fault)
    result = docker_runner.run_docker_tests(
        _case(tmp_path), runner=runner, run_id=RUN_ID,
    )
    if fault is None:
        assert result.passed
    else:
        assert not result.passed
    commands = [call[0] for call in runner.calls]
    removed = [
        command[-1] for command in commands
        if command[:3] == ["docker", "rm", "--force"]
    ]
    removed.extend(
        command[-1] for command in commands
        if command[:3] == ["docker", "volume", "rm"]
    )
    assert removed
    assert all(name.startswith(f"cobbs-test-{RUN_ID}-") for name in removed)
    assert not any(command[:3] == ["docker", "system", "prune"] for command in commands)
    venv_command = next(
        command for command in commands if "-m" in command and "venv" in command
    )
    assert not Path(venv_command[-1]).parent.exists()


def test_cleanup_runs_when_docker_runner_is_interrupted(
    tmp_path: Path,
) -> None:
    runner = FakeRunner("interrupt")
    with pytest.raises(KeyboardInterrupt):
        docker_runner.run_docker_tests(
            _case(tmp_path), runner=runner, run_id=RUN_ID,
        )

    commands = [call[0] for call in runner.calls]
    removed = [
        command[-1] for command in commands
        if command[:3] == ["docker", "rm", "--force"]
    ]
    assert f"cobbs-test-{RUN_ID}-install" in removed
    assert f"cobbs-test-{RUN_ID}-volume-holder" in removed
    assert [
        command[-1] for command in commands
        if command[:3] == ["docker", "volume", "rm"]
    ] == [f"cobbs-test-{RUN_ID}-packages"]
    venv_command = next(
        command for command in commands if "-m" in command and "venv" in command
    )
    assert not Path(venv_command[-1]).parent.exists()


def test_pipeline_reports_runner_and_host_test_locations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case(tmp_path)
    sandbox_tmp = tmp_path / "sandbox-tmp"
    sandbox_tmp.mkdir()
    runner = FakeRunner()
    monkeypatch.setattr(m2_pipeline, "make_sandbox", lambda _repo: (sandbox_tmp, case, Path(sys.executable)))
    monkeypatch.setattr(
        sandbox, "ensure_audit_tools_python",
        lambda *_args, **_kwargs: (Path(sys.executable), False),
    )
    monkeypatch.setattr(m2_pipeline, "audit_result", lambda _py, _work: ([], True))
    with sandbox.configured_test_sandbox(
        "docker", runner=runner,
    ):
        report = m2_pipeline.run_repository(
            case, object(), scoring_metadata={},
        )
    docker_report = report["docker_runner"]
    assert docker_report["mode"] == "offline_wheelhouse"
    assert docker_report["network_phases"] == ["host_download"]
    assert docker_report["wheels"][0]["name"] == "pyjwt"
    assert docker_report["wheels"][0]["sha256"]
    assert report["test_execution"]["visible_tests"] == "docker"
    assert report["test_execution"]["hidden_tests"] == "disabled"
    assert report["test_execution"]["extra_tests"] == "disabled"
    assert report["test_execution"]["dependency_install"] == "docker"
    assert report["baseline"]["tests_passed"] is True
    assert not any(
        command[0] != "docker" and "-m" in command
        and "pip" in command and "install" in command
        for command, _cwd, _timeout in runner.calls
    )


def test_json_and_html_reports_preserve_additive_docker_metadata() -> None:
    test_execution = {
        "visible_tests": "docker", "hidden_tests": "disabled",
        "extra_tests": "disabled",
    }
    docker_report = {
        "mode": "offline_wheelhouse", "wheels": [],
        "network_phases": ["host_download"], "container_flags": ["--network=none"],
    }
    attempt = {
        "name": "PyJWT", "vuln_ids": ["CVE-0000-0000"],
        "vulns_remaining": ["CVE-0000-0000"],
        "patch_integrity": [], "lifecycle": "TESTS_PASSED_VISIBLE_ONLY",
        "verified_by": "visible_tests_only", "requests_used": 0,
    }
    report = {
        "repos": [{
            "repo": "case", "attempts": [attempt],
            "test_execution": test_execution, "docker_runner": docker_report,
        }],
    }
    document = m2_reporting.build_json_report(report)
    case = document["cases"][0]
    assert case["test_execution"] == test_execution
    assert case["docker_runner"] == docker_report
    html = m2_reporting.render_html_report(document)
    assert "offline_wheelhouse" in html
    assert "visible_tests" in html and "host" in html

    old_document = m2_reporting.build_json_report({
        "repos": [{"repo": "old-report", "attempts": [attempt]}],
    })
    old_case = old_document["cases"][0]
    assert "docker_runner" not in old_case
    assert "test_execution" not in old_case


def test_extra_test_is_disabled_in_docker_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    work = _case(tmp_path)
    sandbox_tmp = tmp_path / "host-test-tmp"
    sandbox_tmp.mkdir()
    extra_test = tmp_path / "test_extra.py"
    extra_test.write_text("def test_extra():\n    assert True\n", encoding="utf-8")
    host_commands: list[list[str]] = []

    def fake_run(command: Sequence[str | Path], _cwd: Path, timeout: int = 900):
        host_commands.append([str(part) for part in command])
        return 0, "", ""

    monkeypatch.setattr(m2_metadata, "make_sandbox", lambda _repo: (sandbox_tmp, work, Path(sys.executable)))
    monkeypatch.setattr(sandbox, "run", fake_run)
    monkeypatch.setattr(
        sandbox, "ensure_audit_tools_python",
        lambda *_args, **_kwargs: (Path(sys.executable), False),
    )
    fake_docker = FakeRunner()
    with sandbox.configured_test_sandbox(
        "docker", runner=fake_docker,
    ):
        with pytest.raises(RuntimeError, match="Extra tests are disabled in Docker mode"):
            m2_metadata.run_extra_test_result(work, extra_test)
    assert host_commands == []
    assert fake_docker.calls == []


def test_default_venv_path_does_not_invoke_docker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_run(command: Sequence[str | Path], _cwd: Path, timeout: int = 900):
        calls.append([str(part) for part in command])
        return 0, "ok", ""

    monkeypatch.setattr(sandbox, "run", fake_run)
    with sandbox.configured_test_sandbox("venv"):
        passed, output = sandbox.run_tests(Path(sys.executable), tmp_path)
    assert passed and output == "ok"
    assert calls == [[sys.executable, "-m", "pytest", "-x", "-q"]]


def _file_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not path.is_symlink()
    }


def _docker_resources_for_run_are_gone(run_id: str) -> None:
    prefix = f"cobbs-test-{run_id}"
    for command in (
        ["docker", "ps", "-a", "--filter", f"name={prefix}", "--format", "{{.Names}}"],
        ["docker", "volume", "ls", "--filter", f"name={prefix}", "--format", "{{.Name}}"],
    ):
        code, output, error = docker_runner._default_runner(
            command, Path.cwd(), timeout=30,
        )
        assert code == 0, error
        assert not output.strip()
    assert not list(Path(tempfile.gettempdir()).glob(f"{prefix}-*"))


@pytest.mark.real_docker
@pytest.mark.skipif(
    os.environ.get("COBBS_REAL_DOCKER") != "1",
    reason="set COBBS_REAL_DOCKER=1 to run the real Docker integration probe",
)
def test_real_docker_flow_and_negative_probes() -> None:
    source = Path(__file__).resolve().parent.parent / "eval" / "jwt_breaking"
    original_hashes = _file_hashes(source)
    with tempfile.TemporaryDirectory(prefix="cobbs-real-docker-case-") as directory:
        root = Path(directory)
        case = root / "jwt_breaking"
        shutil.copytree(
            source, case,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
        )

        def tracked_runner(
            commands: list[list[str]], temp_roots: list[Path],
            wheelhouse: list[Path], corrupt: bool = False,
        ):
            def run(command: Sequence[str | Path], cwd: Path, timeout: int = 600):
                cmd = [str(part) for part in command]
                commands.append(cmd)
                if "-m" in cmd and "venv" in cmd:
                    temp_roots.append(Path(cmd[-1]).parent)
                if "-m" in cmd and "download" in cmd:
                    wheelhouse.append(Path(cmd[cmd.index("-d") + 1]))
                if corrupt and cmd[:3] == ["docker", "volume", "create"]:
                    wheels = sorted(wheelhouse[-1].glob("*.whl"))
                    assert wheels
                    content = bytearray(wheels[0].read_bytes())
                    content[0] ^= 1
                    wheels[0].write_bytes(content)
                return docker_runner._default_runner(command, cwd, timeout)
            return run

        primary_id = uuid.uuid4().hex
        primary_commands: list[list[str]] = []
        primary_temp_roots: list[Path] = []
        primary_wheelhouses: list[Path] = []
        primary = docker_runner.run_docker_tests(
            case,
            runner=tracked_runner(primary_commands, primary_temp_roots, primary_wheelhouses),
            run_id=primary_id,
        )
        print(f"REAL jwt_breaking: passed={primary.passed}; {primary.log}")
        assert primary.passed, primary.log
        assert primary_temp_roots and all(not path.exists() for path in primary_temp_roots)
        _docker_resources_for_run_are_gone(primary_id)

        sdist_id = uuid.uuid4().hex
        sdist_case = root / "sdist-only"
        sdist_case.mkdir()
        (sdist_case / "requirements.txt").write_text(
            "PyYAML==3.13\n", encoding="utf-8",
        )
        sdist_commands: list[list[str]] = []
        sdist_temp_roots: list[Path] = []
        sdist_wheelhouses: list[Path] = []
        sdist_result = docker_runner.run_docker_tests(
            sdist_case,
            runner=tracked_runner(sdist_commands, sdist_temp_roots, sdist_wheelhouses),
            run_id=sdist_id,
        )
        print(f"REAL sdist-only probe: passed={sdist_result.passed}; {sdist_result.log}")
        assert not sdist_result.passed
        assert "Wheel resolution failed" in sdist_result.log
        download = next(
            command for command in sdist_commands
            if "-m" in command and "download" in command
        )
        assert "--only-binary=:all:" in download
        assert "--abi" in download and download[download.index("--abi") + 1] == "cp312"
        assert not any(command[:2] == ["docker", "create"] for command in sdist_commands)
        assert sdist_temp_roots and all(not path.exists() for path in sdist_temp_roots)
        _docker_resources_for_run_are_gone(sdist_id)

        corrupt_id = uuid.uuid4().hex
        corrupt_commands: list[list[str]] = []
        corrupt_temp_roots: list[Path] = []
        corrupt_wheelhouses: list[Path] = []
        corrupt_result = docker_runner.run_docker_tests(
            case,
            runner=tracked_runner(
                corrupt_commands, corrupt_temp_roots, corrupt_wheelhouses,
                corrupt=True,
            ),
            run_id=corrupt_id,
        )
        print(f"REAL corrupted-wheel probe: passed={corrupt_result.passed}; {corrupt_result.log}")
        assert not corrupt_result.passed
        assert "Hash mismatch" in corrupt_result.log
        assert any(
            command[:3] == ["docker", "start", "--attach"]
            and command[-1].endswith("-install")
            for command in corrupt_commands
        )
        assert not any(
            command[:2] == ["docker", "create"]
            and any(token.endswith("-test") for token in command)
            for command in corrupt_commands
        )
        assert corrupt_temp_roots and all(not path.exists() for path in corrupt_temp_roots)
        _docker_resources_for_run_are_gone(corrupt_id)

    assert _file_hashes(source) == original_hashes
    print(f"Original jwt_breaking files unchanged: {len(original_hashes)} hashes match.")
