"""Fail-closed, offline Docker test execution using a hashed wheelhouse."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

from .paths import sanitize_host_paths

DOCKER_IMAGE = "python:3.12-slim"
CONTAINER_TIMEOUT = 600
CONTAINER_FLAGS = [
    "--pull=never",
    "--network=none",
    "--user=10001:10001",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--memory=1g",
    "--cpus=1",
    "--pids-limit=128",
    "--read-only",
    "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m,uid=10001,gid=10001",
    "--tmpfs=/work:rw,noexec,nosuid,nodev,size=512m,uid=10001,gid=10001",
]
Runner = Callable[..., tuple[int, str, str]]


@dataclass(frozen=True)
class Wheel:
    name: str
    version: str
    filename: str
    sha256: str


@dataclass
class DockerRunResult:
    passed: bool
    log: str
    report: dict[str, object]
    installed: bool = False


def validate_run_id(run_id: str) -> str:
    """Return a safe run identifier for Docker resource names."""
    if not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("invalid Docker run id")
    return run_id


def _validate_path(path: Path | str) -> str:
    value = os.fspath(path)
    if (
        not value
        or "\x00" in value
        or any(char in value for char in ";&|<>^%$`'\",")
        or any(part == ".." for part in re.split(r"[\\/]", value))
    ):
        raise ValueError("invalid Docker path")
    return str(Path(value).resolve())


def _validate_resource_name(name: str) -> str:
    if not re.fullmatch(r"cobbs-test-[A-Za-z0-9][A-Za-z0-9_-]{7,80}", name):
        raise ValueError("invalid Docker resource name")
    return name


def build_download_command(
    python: Path | str, requirements: Path | str, wheelhouse: Path | str,
) -> list[str]:
    """Build the host-only CPython 3.12 manylinux wheel download command."""
    python_path = _validate_path(python)
    requirements_path = _validate_path(requirements)
    wheelhouse_path = _validate_path(wheelhouse)
    return [
        python_path, "-m", "pip", "download", "--only-binary=:all:",
        "--platform", "manylinux2014_x86_64", "--python-version", "3.12",
        "--implementation", "cp", "--abi", "cp312", "-r",
        requirements_path, "pytest", "-d", wheelhouse_path,
    ]


def validate_wheelhouse(wheelhouse: Path | str) -> list[Wheel]:
    """Reject non-wheel artifacts and calculate each wheel's SHA256."""
    root = Path(wheelhouse).resolve()
    _validate_path(root)
    wheels: list[Wheel] = []
    try:
        artifacts = sorted(root.iterdir(), key=lambda item: item.name.casefold())
    except OSError as exc:
        raise ValueError(f"wheelhouse could not be read: {exc}") from exc
    for artifact in artifacts:
        if (
            artifact.is_symlink() or not artifact.is_file()
            or artifact.suffix.casefold() != ".whl"
        ):
            raise ValueError(f"non-wheel artifact: {artifact.name}")
        parts = artifact.name[:-4].split("-")
        if len(parts) not in {5, 6}:
            raise ValueError(f"non-wheel artifact: {artifact.name}")
        distribution, version = parts[:2]
        if (
            not re.fullmatch(r"[A-Za-z0-9_]+", distribution)
            or not re.fullmatch(r"[A-Za-z0-9_.+!]+", version)
            or len(parts) == 6 and not re.fullmatch(r"[0-9][A-Za-z0-9_]*", parts[2])
        ):
            raise ValueError(f"non-wheel artifact: {artifact.name}")
        name = re.sub(r"[-_.]+", "-", distribution).casefold()
        try:
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        except OSError as exc:
            raise ValueError(f"wheel could not be read: {artifact.name}") from exc
        wheels.append(Wheel(name, version, artifact.name, digest))
    if not wheels:
        raise ValueError("wheel resolution failed: wheelhouse is empty")
    return wheels


def build_hashed_lock(wheels: Sequence[Wheel]) -> str:
    """Build pinned requirements lines with hashes for every resolved wheel."""
    grouped: dict[tuple[str, str], set[str]] = {}
    for wheel in wheels:
        key = (wheel.name, wheel.version)
        grouped.setdefault(key, set()).add(wheel.sha256)
    lines = []
    for (name, version), hashes in sorted(grouped.items()):
        hash_options = " ".join(
            f"--hash=sha256:{digest}" for digest in sorted(hashes)
        )
        lines.append(f"{name}=={version} {hash_options}")
    return "\n".join(lines) + "\n"


def _base_container_command(
    name: str, image: str, work: Path | str,
) -> list[str]:
    if work not in {"/input", "/work"}:
        raise ValueError("invalid container work directory")
    return [
        "docker", "create", "--name", _validate_resource_name(name),
        *CONTAINER_FLAGS, "--workdir", str(work),
    ]


def build_install_command(
    name: str, volume: str, wheelhouse: Path | str, case: Path | str,
    image: str = DOCKER_IMAGE,
) -> list[str]:
    """Build an offline container command that installs into its package volume."""
    if image != DOCKER_IMAGE:
        raise ValueError(f"only the local {DOCKER_IMAGE} image is supported")
    command = _base_container_command(name, image, "/input")
    command.extend([
        "--mount", f"type=bind,source={_validate_path(wheelhouse)},target=/wheels,readonly",
        "--mount", f"type=bind,source={_validate_path(case)},target=/input,readonly",
        "--mount", f"type=volume,source={_validate_resource_name(volume)},target=/packages",
        "--entrypoint", "python", image,
        "-m", "pip", "install", "--no-index", "--find-links=/wheels",
        "--only-binary=:all:", "--require-hashes", "--no-cache-dir",
        "--target=/packages", "-r", "/wheels/requirements-hashed.txt",
    ])
    return command


def build_test_command(
    name: str, volume: str, case: Path | str, image: str = DOCKER_IMAGE,
) -> list[str]:
    """Build an offline test command that copies the case to writable tmpfs."""
    if image != DOCKER_IMAGE:
        raise ValueError(f"only the local {DOCKER_IMAGE} image is supported")
    command = _base_container_command(name, image, "/work")
    command.extend([
        "--mount", f"type=bind,source={_validate_path(case)},target=/input,readonly",
        "--mount",
        f"type=volume,source={_validate_resource_name(volume)},target=/packages,readonly",
        "--entrypoint", "python", image, "-c",
        (
            "import os,shutil,subprocess,sys;"
            "shutil.copytree('/input','/work',dirs_exist_ok=True,symlinks=True,"
            "ignore=lambda d,n:{x for x in n if "
            "x.casefold() in ('hidden_tests','labels','expected.json',"
            "'heldout_store','heldout_logs','manifest.json','manifest.sha256') or "
            "x.casefold().startswith('manifest.') or "
            "x.casefold().endswith('.sha256')});"
            "os.chdir('/work');"
            "env=os.environ.copy();env['PYTHONPATH']='/packages';"
            "raise SystemExit(subprocess.run([sys.executable,'-m','pytest','-q',"
            "'-p','no:cacheprovider'],env=env).returncode)"
        ),
    ])
    return command


def build_volume_holder_command(
    name: str, volume: str, image: str = DOCKER_IMAGE,
) -> list[str]:
    """Keep the per-run tmpfs volume mounted while install and test containers run."""
    if image != DOCKER_IMAGE:
        raise ValueError(f"only the local {DOCKER_IMAGE} image is supported")
    command = _base_container_command(name, image, "/work")
    command.extend([
        "--mount", f"type=volume,source={_validate_resource_name(volume)},target=/packages",
        "--entrypoint", "python", image, "-c", "import time;time.sleep(1800)",
    ])
    return command


def parse_results(
    phase: str, returncode: int, output: str,
) -> tuple[bool, str]:
    """Convert subprocess results into explicit, bounded phase outcomes."""
    output = sanitize_host_paths(output, tempfile.gettempdir(), Path.home())
    bounded = output[-3000:]
    if returncode == 0:
        return True, bounded
    if phase == "download":
        return False, f"Wheel resolution failed (exit code {returncode}):\n{bounded}"
    if phase == "install":
        if re.search(
            r"hash(?:es)? (?:do not match|mismatch)|THESE PACKAGES DO NOT MATCH",
            output, re.IGNORECASE,
        ):
            return False, f"Hash mismatch during Docker install:\n{bounded}"
        return False, f"Install failed (exit code {returncode}):\n{bounded}"
    if phase == "test":
        return False, f"Tests failed (exit code {returncode}):\n{bounded}"
    raise ValueError(f"unknown Docker result phase: {phase}")


def _report(wheels: Sequence[Wheel] = ()) -> dict[str, object]:
    return {
        "mode": "offline_wheelhouse",
        "wheels": [
            {
                "name": wheel.name,
                "version": wheel.version,
                "filename": wheel.filename,
                "sha256": wheel.sha256,
            }
            for wheel in wheels
        ],
        "network_phases": ["host_download"],
        "container_flags": [
            *CONTAINER_FLAGS,
            "--mount wheelhouse:read-only",
            "--mount case:read-only",
            "--mount packages:read-write volume holder",
            "--mount packages:read-write during install",
            "--mount packages:read-only during tests",
        ],
    }


def _failure(
    message: str, wheels: Sequence[Wheel] = (), installed: bool = False,
) -> DockerRunResult:
    sanitized = sanitize_host_paths(message, tempfile.gettempdir(), Path.home())
    return DockerRunResult(False, sanitized[-3000:], _report(wheels), installed)


class _AbortRun(Exception):
    def __init__(self, result: DockerRunResult) -> None:
        super().__init__(result.log)
        self.result = result


def run_docker_tests(
    work: Path, image: str = DOCKER_IMAGE, runner: Runner | None = None,
    run_id: str | None = None,
) -> DockerRunResult:
    """Download wheels on the host, then install and test in offline containers."""
    run_fn = runner or _default_runner
    identifier = validate_run_id(
        uuid.uuid4().hex if run_id is None else run_id,
    )
    if image != DOCKER_IMAGE:
        return _failure(f"Image missing: only the local {DOCKER_IMAGE} image is allowed.")

    case = Path(work).resolve()
    try:
        case_path = _validate_path(case)
        if not case.is_dir() or not (case / "requirements.txt").is_file():
            return _failure("Wheel resolution failed: case requirements.txt is missing.")
    except ValueError as exc:
        return _failure(f"Wheel resolution failed: {exc}")

    temp_root: Path | None = None
    created_containers: list[str] = []
    created_volume = False
    volume = f"cobbs-test-{identifier}-packages"
    wheels: list[Wheel] = []
    result = _failure("Docker not available.")
    try:
        try:
            code, out, err = run_fn(
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                case, timeout=CONTAINER_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            return _failure("Timeout: Docker availability check exceeded 600 seconds.")
        except (OSError, subprocess.SubprocessError) as exc:
            return _failure(f"Docker not available: {type(exc).__name__}.")
        if code != 0:
            return _failure(f"Docker not available:\n{(out + err)[-3000:]}")
        try:
            code, out, err = run_fn(
                ["docker", "image", "inspect", DOCKER_IMAGE],
                case, timeout=CONTAINER_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            return _failure("Timeout: Docker image inspection exceeded 600 seconds.")
        except (OSError, subprocess.SubprocessError) as exc:
            return _failure(f"Docker not available: {type(exc).__name__}.")
        if code != 0:
            return _failure(f"Image missing: {DOCKER_IMAGE} is not available locally.")

        try:
            temp_root = Path(tempfile.mkdtemp(
                prefix=f"cobbs-test-{identifier}-", dir=tempfile.gettempdir(),
            ))
        except OSError as exc:
            raise _AbortRun(_failure(
                f"Wheel resolution failed: temporary directory creation failed: "
                f"{type(exc).__name__}.",
            ))
        wheelhouse = temp_root / "wheelhouse"
        download_venv = temp_root / "download-venv"
        try:
            wheelhouse.mkdir()
        except OSError as exc:
            raise _AbortRun(_failure(
                f"Wheel resolution failed: wheelhouse creation failed: "
                f"{type(exc).__name__}.",
            ))
        venv_command = [sys.executable, "-m", "venv", str(download_venv)]
        try:
            code, out, err = run_fn(
                venv_command, temp_root, timeout=CONTAINER_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise _AbortRun(_failure("Wheel resolution failed: download venv creation timed out."))
        except (OSError, subprocess.SubprocessError) as exc:
            raise _AbortRun(_failure(f"Wheel resolution failed: {type(exc).__name__}."))
        if code != 0:
            raise _AbortRun(_failure(
                f"Wheel resolution failed: download venv creation failed:\n"
                f"{(out + err)[-3000:]}"
            ))

        python_name = "python.exe" if os.name == "nt" else "python"
        pip_python = download_venv / ("Scripts" if os.name == "nt" else "bin") / python_name
        try:
            download_command = build_download_command(
                pip_python, case / "requirements.txt", wheelhouse,
            )
            code, out, err = run_fn(
                download_command, case, timeout=CONTAINER_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise _AbortRun(_failure("Wheel resolution failed: host wheel download timed out."))
        except (OSError, subprocess.SubprocessError) as exc:
            raise _AbortRun(_failure(f"Wheel resolution failed: {type(exc).__name__}."))
        ok, message = parse_results("download", code, out + err)
        if not ok:
            raise _AbortRun(_failure(message))
        try:
            wheels = validate_wheelhouse(wheelhouse)
        except ValueError as exc:
            raise _AbortRun(_failure(str(exc), wheels))
        try:
            (wheelhouse / "requirements-hashed.txt").write_text(
                build_hashed_lock(wheels), encoding="utf-8",
            )
        except OSError as exc:
            raise _AbortRun(_failure(
                f"Wheel resolution failed: hashed lock could not be written: "
                f"{type(exc).__name__}.",
                wheels,
            ))

        try:
            code, out, err = run_fn(
                [
                    "docker", "volume", "create", "--driver", "local",
                    "--opt", "type=tmpfs", "--opt", "device=tmpfs",
                    "--opt", "o=uid=10001,gid=10001,mode=0775", volume,
                ],
                case, timeout=CONTAINER_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise _AbortRun(_failure(
                "Timeout: package volume creation exceeded 600 seconds.", wheels,
            ))
        except (OSError, subprocess.SubprocessError) as exc:
            raise _AbortRun(_failure(
                f"Install failed: package volume creation failed: {type(exc).__name__}.",
                wheels,
            ))
        if code != 0:
            raise _AbortRun(_failure(
                f"Install failed: package volume creation failed:\n{(out + err)[-3000:]}",
                wheels,
            ))
        created_volume = True

        holder_name = f"cobbs-test-{identifier}-volume-holder"
        try:
            command = build_volume_holder_command(holder_name, volume, image)
            code, out, err = run_fn(command, case, timeout=CONTAINER_TIMEOUT)
        except (OSError, subprocess.SubprocessError) as exc:
            if isinstance(exc, subprocess.TimeoutExpired):
                raise _AbortRun(_failure("Timeout: package volume holder creation timed out.", wheels))
            raise _AbortRun(_failure(
                f"Install failed: package volume holder creation failed: {type(exc).__name__}.",
                wheels,
            ))
        if code != 0:
            raise _AbortRun(_failure(
                f"Install failed: package volume holder creation failed:\n{(out + err)[-3000:]}",
                wheels,
            ))
        created_containers.append(holder_name)
        try:
            code, out, err = run_fn(
                ["docker", "start", holder_name], case,
                timeout=CONTAINER_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise _AbortRun(_failure("Timeout: package volume holder start timed out.", wheels))
        except (OSError, subprocess.SubprocessError) as exc:
            raise _AbortRun(_failure(
                f"Install failed: package volume holder start failed: {type(exc).__name__}.",
                wheels,
            ))
        if code != 0:
            raise _AbortRun(_failure(
                f"Install failed: package volume holder start failed:\n{(out + err)[-3000:]}",
                wheels,
            ))

        install_name = f"cobbs-test-{identifier}-install"
        try:
            command = build_install_command(
                install_name, volume, wheelhouse, case, image,
            )
            code, out, err = run_fn(command, case, timeout=CONTAINER_TIMEOUT)
        except (OSError, subprocess.SubprocessError) as exc:
            if isinstance(exc, subprocess.TimeoutExpired):
                raise _AbortRun(_failure("Timeout: Docker install container creation timed out.", wheels))
            raise _AbortRun(_failure(
                f"Install failed: container creation failed: {type(exc).__name__}.",
                wheels,
            ))
        if code != 0:
            raise _AbortRun(_failure(f"Install failed: {(out + err)[-3000:]}", wheels))
        created_containers.append(install_name)
        try:
            code, out, err = run_fn(
                ["docker", "start", "--attach", install_name],
                case, timeout=CONTAINER_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise _AbortRun(_failure("Timeout: Docker install container exceeded 600 seconds.", wheels))
        except (OSError, subprocess.SubprocessError) as exc:
            raise _AbortRun(_failure(f"Install failed: {type(exc).__name__}.", wheels))
        ok, message = parse_results("install", code, out + err)
        if not ok:
            raise _AbortRun(_failure(message, wheels))

        test_name = f"cobbs-test-{identifier}-test"
        try:
            command = build_test_command(test_name, volume, case, image)
            code, out, err = run_fn(command, case, timeout=CONTAINER_TIMEOUT)
        except (OSError, subprocess.SubprocessError) as exc:
            if isinstance(exc, subprocess.TimeoutExpired):
                raise _AbortRun(_failure(
                    "Timeout: Docker test container creation timed out.",
                    wheels, installed=True,
                ))
            raise _AbortRun(_failure(
                f"Tests failed: container creation failed: {type(exc).__name__}.",
                wheels, installed=True,
            ))
        if code != 0:
            raise _AbortRun(_failure(
                f"Tests failed: {(out + err)[-3000:]}", wheels, installed=True,
            ))
        created_containers.append(test_name)
        try:
            code, out, err = run_fn(
                ["docker", "start", "--attach", test_name],
                case, timeout=CONTAINER_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise _AbortRun(_failure(
                "Timeout: Docker test container exceeded 600 seconds.",
                wheels, installed=True,
            ))
        except (OSError, subprocess.SubprocessError) as exc:
            raise _AbortRun(_failure(
                f"Tests failed: {type(exc).__name__}.", wheels, installed=True,
            ))
        ok, message = parse_results("test", code, out + err)
        result = DockerRunResult(ok, message, _report(wheels), installed=True)
    except _AbortRun as exc:
        result = exc.result
    finally:
        cleanup_errors: list[str] = []
        for container in reversed(created_containers):
            try:
                code, out, err = run_fn(
                    ["docker", "rm", "--force", container],
                    case, timeout=CONTAINER_TIMEOUT,
                )
                if code != 0:
                    cleanup_errors.append((out + err)[-1000:])
            except (OSError, subprocess.SubprocessError) as exc:
                cleanup_errors.append(f"{container}: {type(exc).__name__}")
        if created_volume:
            try:
                code, out, err = run_fn(
                    ["docker", "volume", "rm", volume],
                    case, timeout=CONTAINER_TIMEOUT,
                )
                if code != 0:
                    cleanup_errors.append((out + err)[-1000:])
            except (OSError, subprocess.SubprocessError) as exc:
                cleanup_errors.append(f"{volume}: {type(exc).__name__}")
        if temp_root is not None:
            try:
                shutil.rmtree(temp_root)
            except OSError as exc:
                cleanup_errors.append(f"temporary files: {type(exc).__name__}")
        if cleanup_errors:
            result.passed = False
            result.log = (
                f"{result.log}\nDocker resource cleanup failed:\n"
                + "\n".join(cleanup_errors)
            )
        result.log = sanitize_host_paths(
            result.log, tempfile.gettempdir(), Path.home(),
        )[-3000:]
    return result


def _default_runner(
    command: Sequence[str | Path], cwd: Path, timeout: int = CONTAINER_TIMEOUT,
) -> tuple[int, str, str]:
    process = subprocess.run(
        [str(part) for part in command], cwd=cwd,
        capture_output=True, text=True, timeout=timeout,
    )
    return process.returncode, process.stdout, process.stderr
