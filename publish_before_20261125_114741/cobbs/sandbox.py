"""Deterministic milestone-one dependency pipeline components."""

from __future__ import annotations

import atexit
from collections.abc import Callable, Sequence
import os

import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .docker_runner import DockerRunResult, run_docker_tests
from .progress import log_phase

VENV_CREATE_TIMEOUT = 1800
AUDIT_TOOLS_INSTALL_TIMEOUT = 900

VENV_CREATE_ATTEMPTS = 2

PIP_AUDIT_REQUIREMENT = "pip-audit>=2.10.1"
AUDIT_TOOLS_VENV = "audit-tools"

DOCKER_TIMEOUT = 900
DOCKER_IMAGE = "python:3.12-slim"
DOCKER_LIMITS = [
    "--memory=1g", "--cpus=1", "--pids-limit=128", "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
]
_test_mode = "venv"
_docker_image = DOCKER_IMAGE
_docker_runner: Callable[..., tuple[int, str, str]] | None = None
_use_hardened_docker = False
_docker_run_reports: list[dict[str, object]] = []
_docker_precomputed_results: dict[str, DockerRunResult] = {}
_audit_tools_cache: dict[str, tuple[Path, Path]] = {}
_audit_tools_lock = threading.RLock()


def run(
    cmd: Sequence[str | Path], cwd: Path, timeout: int = 900,
) -> tuple[int, str, str]:
    """Run a command, return (returncode, stdout, stderr)."""
    p = subprocess.run(
        [str(c) for c in cmd], cwd=cwd, capture_output=True, text=True,
        timeout=timeout,
    )
    return p.returncode, p.stdout, p.stderr


@contextmanager
def configured_test_sandbox(
    mode: str = "venv", image: str = DOCKER_IMAGE,
    runner: Callable[..., tuple[int, str, str]] | None = None,
    *, use_hardened_docker: bool | None = None,
) -> Iterator[None]:
    """Temporarily select the test executor without leaking settings to callers."""
    global _test_mode, _docker_image, _docker_runner, _use_hardened_docker
    if mode not in {"venv", "docker"}:
        raise ValueError("sandbox must be 'venv' or 'docker'")
    if not image.strip():
        raise ValueError("Docker image cannot be empty")
    previous = (_test_mode, _docker_image, _docker_runner, _use_hardened_docker)
    if use_hardened_docker is None:
        use_hardened_docker = runner is None
    _test_mode, _docker_image, _docker_runner = mode, image, runner
    _use_hardened_docker = use_hardened_docker
    try:
        yield
    finally:
        _test_mode, _docker_image, _docker_runner, _use_hardened_docker = previous


def hardened_docker_enabled() -> bool:
    return _test_mode == "docker" and _use_hardened_docker


def clear_docker_run_reports() -> None:
    _docker_run_reports.clear()
    _docker_precomputed_results.clear()


def docker_run_reports() -> list[dict[str, object]]:
    return [dict(item) for item in _docker_run_reports]


def docker_package_versions(work: Path) -> dict[str, str] | None:
    result = _docker_precomputed_results.get(os.path.normcase(str(work.resolve())))
    if result is None:
        return None
    wheels = result.report.get("wheels")
    if not isinstance(wheels, list):
        return None
    return {
        item["name"].casefold(): item["version"]
        for item in wheels
        if isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and isinstance(item.get("version"), str)
    }


def _docker_command(
    work: Path, packages: Path, image: str, *, install: bool,
) -> list[str]:
    """Build a container command with no inherited host environment or network in tests."""
    command = [
        "docker", "run", "--rm", "--pull=never",
        "--network", "bridge" if install else "none",
        *DOCKER_LIMITS, "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "--mount", f"type=bind,source={work.resolve()},target=/workspace,readonly",
        "--mount",
        f"type=bind,source={packages.resolve()},target=/packages"
        + ("" if install else ",readonly"),
        "--workdir", "/workspace",
    ]
    if install:
        command.extend([
            "--entrypoint", "python", image, "-m", "pip", "install",
            "--disable-pip-version-check", "--no-input", "--no-cache-dir",
            "--target", "/packages", "-r", "requirements.txt", "pytest",
        ])
    else:
        command.extend([
            "--env", "PYTHONPATH=/packages",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
            "--env", "HOME=/tmp",
            "--entrypoint", "python", image, "-m", "pytest",
            "-x", "-q", "-p", "no:cacheprovider",
        ])
    return command


def _run_tests_docker_legacy(
    work: Path, image: str = DOCKER_IMAGE,
    runner: Callable[..., tuple[int, str, str]] | None = None,
) -> tuple[bool, str]:
    """Install test dependencies in a bounded container, then test offline."""
    packages = work.parent / "docker-site-packages"
    marker = packages / ".ready"
    packages.mkdir(parents=True, exist_ok=True)
    run_fn = runner or run
    if not marker.is_file():
        try:
            code, out, err = run_fn(
                _docker_command(work, packages, image, install=True),
                work, timeout=DOCKER_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            return False, f"Docker dependency install timed out after {DOCKER_TIMEOUT}s."
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"Docker dependency install failed: {type(exc).__name__}"
        if code:
            return False, f"Docker dependency install failed:\n{(out + err)[-3000:]}"
        marker.write_text("ready\n", encoding="utf-8")
    try:
        code, out, err = run_fn(
            _docker_command(work, packages, image, install=False),
            work, timeout=DOCKER_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return False, f"Docker tests timed out after {DOCKER_TIMEOUT}s."
    except OSError as exc:
        return False, f"Docker tests could not start: {type(exc).__name__}"
    return code == 0, (out + err)[-3000:]


def run_tests_docker(
    work: Path, image: str = DOCKER_IMAGE,
    runner: Callable[..., tuple[int, str, str]] | None = None,
) -> tuple[bool, str]:
    """Run visible tests with the selected Docker implementation."""
    if not _use_hardened_docker:
        return _run_tests_docker_legacy(work, image, runner)
    cached = _docker_precomputed_results.pop(
        os.path.normcase(str(work.resolve())), None,
    )
    if cached is not None:
        return cached.passed, cached.log
    result = run_docker_tests(work, image, runner)
    _docker_run_reports.append(result.report)
    return result.passed, result.log


def make_sandbox(
    repo: Path,
    run_fn: Callable[..., tuple[int, str, str]] | None = None,
) -> tuple[Path, Path, Path]:
    """Copy a repository into a fresh venv sandbox and return its paths."""
    tmp = Path(tempfile.mkdtemp(prefix="cobbsagent_"))
    work = tmp / "repo"
    runner = run_fn or run

    def ignored(directory: str, names: list[str]) -> set[str]:
        """Exclude generated, hidden-evaluation, and repository-local venv data."""
        current = Path(directory)
        ignored_names = {
            name for name in names
            if name.casefold() in {
                ".git", ".venv", "venv", "__pycache__", ".pytest_cache",
                "eval_hidden",
            }
        }
        if current.name.casefold() == "eval":
            ignored_names.update(
                name for name in names if name.casefold() == "expected.json"
            )
        return ignored_names

    shutil.copytree(
        repo, work, ignore=ignored,
    )
    bindir = "Scripts" if sys.platform == "win32" else "bin"
    python_name = "python.exe" if sys.platform == "win32" else "python"
    py = tmp / "venv" / bindir / python_name
    last_error = ""
    for attempt in range(VENV_CREATE_ATTEMPTS):
        started = time.perf_counter()
        try:
            try:
                code, out, err = runner(
                    [sys.executable, "-m", "venv", tmp / "venv"],
                    tmp, timeout=VENV_CREATE_TIMEOUT,
                )
            except subprocess.TimeoutExpired:
                last_error = f"venv creation timed out after {VENV_CREATE_TIMEOUT}s"
            else:
                if code == 0 and py.is_file():
                    return tmp, work, py
                last_error = (out + err)[-2000:] or f"venv creation exited with status {code}"
        finally:
            log_phase("venv create", started)
        if attempt + 1 < VENV_CREATE_ATTEMPTS:
            shutil.rmtree(tmp / "venv", ignore_errors=True)
    shutil.rmtree(tmp, ignore_errors=True)
    raise RuntimeError(
        f"Could not create sandbox venv after {VENV_CREATE_ATTEMPTS} attempts: {last_error}"
    )

def _audit_tools_key(base_python: Path | str) -> str:
    return os.path.normcase(str(Path(base_python).resolve()))


def ensure_audit_tools_python(
    base_python: Path | str = sys.executable,
    runner: Callable[..., tuple[int, str, str]] | None = None,
) -> tuple[Path, bool]:
    """Create or reuse an isolated pip-audit environment for this interpreter."""
    run_fn = runner or run
    key = _audit_tools_key(base_python)
    with _audit_tools_lock:
        cached = _audit_tools_cache.get(key)
        if cached is not None and cached[1].is_file():
            return cached[1], False
        if cached is not None:
            _audit_tools_cache.pop(key)
            if cached[0].exists():
                shutil.rmtree(cached[0])

        try:
            root = Path(tempfile.mkdtemp(prefix="cobbsagent_audit_tools_"))
        except OSError as exc:
            raise RuntimeError(
                f"Could not create audit-tools temporary directory: {exc}"
            ) from exc
        bindir = "Scripts" if sys.platform == "win32" else "bin"
        python_name = "python.exe" if sys.platform == "win32" else "python"
        venv = root / "venv"
        audit_python = venv / bindir / python_name
        create_started = time.perf_counter()
        try:
            try:
                code, out, err = run_fn(
                    [base_python, "-m", "venv", venv],
                    root, timeout=VENV_CREATE_TIMEOUT,
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    f"Audit-tools virtual environment creation timed out "
                    f"after {VENV_CREATE_TIMEOUT}s."
                ) from exc
            except (OSError, subprocess.SubprocessError) as exc:
                raise RuntimeError(
                    "Audit-tools virtual environment creation failed: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
        except RuntimeError:
            shutil.rmtree(root, ignore_errors=True)
            raise
        finally:
            log_phase("venv create audit-tools", create_started)
        if code != 0 or not audit_python.is_file():
            detail = (out + err)[-2000:] or f"venv command exited with status {code}"
            shutil.rmtree(root, ignore_errors=True)
            raise RuntimeError(
                f"Audit-tools virtual environment creation failed: {detail}"
            )

        install_started = time.perf_counter()
        try:
            try:
                code, out, err = run_fn(
                    [
                        audit_python, "-m", "pip", "install", "-q",
                        PIP_AUDIT_REQUIREMENT,
                    ],
                    root, timeout=AUDIT_TOOLS_INSTALL_TIMEOUT,
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    f"Audit-tools installation timed out after "
                    f"{AUDIT_TOOLS_INSTALL_TIMEOUT}s."
                ) from exc
            except (OSError, subprocess.SubprocessError) as exc:
                raise RuntimeError(
                    f"Audit-tools installation failed: {type(exc).__name__}: {exc}"
                ) from exc
        except RuntimeError:
            shutil.rmtree(root, ignore_errors=True)
            raise
        finally:
            log_phase("audit-tools install", install_started)
        if code != 0:
            detail = (out + err)[-2000:] or f"pip exited with status {code}"
            shutil.rmtree(root, ignore_errors=True)
            raise RuntimeError(f"Audit-tools installation failed: {detail}")

        _audit_tools_cache[key] = (root, audit_python)
        return audit_python, True


def cleanup_audit_tools() -> None:
    """Remove only audit-tools environments created by this process."""
    with _audit_tools_lock:
        roots = [root for root, _ in _audit_tools_cache.values()]
        _audit_tools_cache.clear()
    for root in roots:
        if root.exists():
            shutil.rmtree(root)


atexit.register(cleanup_audit_tools)


def _audit_tool_python(work: Path) -> Path:
    """Return the legacy case-local audit-tools Python path."""
    bindir = "Scripts" if sys.platform == "win32" else "bin"
    python_name = "python.exe" if sys.platform == "win32" else "python"
    return work.parent / AUDIT_TOOLS_VENV / bindir / python_name


def _cached_audit_tool_python(
    base_python: Path | str = sys.executable,
) -> Path | None:
    """Return the cached shared tool Python for a base interpreter, if present."""
    key = _audit_tools_key(base_python)
    with _audit_tools_lock:
        cached = _audit_tools_cache.get(key)
        if cached is not None and cached[1].is_file():
            return cached[1]
    return None


def install(py: Path, work: Path) -> tuple[bool, str]:
    """Install repository requirements separately from audit tooling."""
    if hardened_docker_enabled():
        docker_started = time.perf_counter()
        try:
            result = run_docker_tests(work, _docker_image, _docker_runner)
        finally:
            log_phase("Docker wheel install and visible tests", docker_started)
        _docker_run_reports.append(result.report)
        _docker_precomputed_results[
            os.path.normcase(str(work.resolve()))
        ] = result
        if not result.installed:
            return False, result.log
        audit_tools_started = time.perf_counter()
        try:
            _, created = ensure_audit_tools_python(sys.executable, runner=run)
            if not created:
                log_phase("audit-tools reused", audit_tools_started)
            return True, ""
        except RuntimeError as exc:
            _docker_precomputed_results.pop(
                os.path.normcase(str(work.resolve())), None,
            )
            return False, str(exc)

    requirements_started = time.perf_counter()
    try:
        code, out, err = run(
            [
                py, "-m", "pip", "install", "-q", "-r", "requirements.txt",
                "pytest",
            ],
            work,
        )
    finally:
        log_phase("requirements install", requirements_started)
    if code:
        return False, (out + err)[-2000:]

    audit_tools_started = time.perf_counter()
    try:
        _, created = ensure_audit_tools_python(sys.executable, runner=run)
        if not created:
            log_phase("audit-tools reused", audit_tools_started)
        return True, ""
    except RuntimeError as exc:
        return False, str(exc)

def run_tests(py: Path, work: Path) -> tuple[bool, str]:
    """Run pytest in the sandbox and return its status and bounded log."""
    if _test_mode == "docker":
        return run_tests_docker(work, _docker_image, _docker_runner)
    try:
        code, out, err = run([py, "-m", "pytest", "-x", "-q"], work)
    except subprocess.TimeoutExpired as exc:
        output = []
        for stream in (exc.stdout, exc.stderr):
            if stream:
                output.append(
                    stream.decode("utf-8", errors="replace")
                    if isinstance(stream, bytes) else stream
                )
        log = f"Tests timed out after {exc.timeout}s."
        if output:
            log += "\nPartial output:\n" + "\n".join(output)[-3000:]
        return False, log
    return code == 0, (out + err)[-3000:]
