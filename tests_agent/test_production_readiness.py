"""Offline tests for consent, Docker boundaries, and interrupted-run recovery."""

import io
import json
import signal
import sys
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

import cobbs.m2_cli as m2_cli
import cobbs.m2_metadata as m2_metadata
import cobbs.m2_pipeline as m2_pipeline
import cobbs.m2_reporting as m2_reporting
import cobbs.sandbox as sandbox
import cobbsagent_pr
from cobbs.gemini import GeminiBackend


def test_gemini_backend_denies_requests_without_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[Any] = []
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        "cobbs.gemini.urllib.request.urlopen",
        lambda *args, **kwargs: calls.append(args) or io.BytesIO(b"{}"),
    )

    backend = GeminiBackend()
    with pytest.raises(RuntimeError, match="Gemini code upload is disabled"):
        backend("system", [{"role": "user", "text": "source"}])

    assert calls == []


def test_backend_chain_records_explicit_gemini_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(m2_cli, "GeminiBackend", GeminiBackend)
    denied = m2_cli.create_backend_chain("gemini:test-model", 1, None)
    allowed = m2_cli.create_backend_chain(
        "gemini:test-model", 1, None, allow_code_upload=True,
    )

    assert denied.backends[0].allow_code_upload is False
    assert allowed.backends[0].allow_code_upload is True


def test_json_report_records_gemini_upload_opt_in() -> None:
    report = m2_reporting.build_json_report({
        "repos": [], "gemini_code_upload_opt_in": True,
    })

    assert report["gemini_code_upload_opt_in"] is True


def test_docker_pipeline_disables_hidden_test_host_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = tmp_path / "case"
    original.mkdir()
    temp = tmp_path / "sandbox"
    temp.mkdir()
    work = temp / "work"
    work.mkdir()
    observed: dict[str, Any] = {}

    monkeypatch.setattr(m2_pipeline, "hardened_docker_enabled", lambda: True)
    monkeypatch.setattr(m2_pipeline, "clear_docker_run_reports", lambda: None)
    monkeypatch.setattr(
        m2_pipeline, "make_sandbox",
        lambda _original: (temp, work, Path(sys.executable)),
    )
    monkeypatch.setattr(m2_pipeline, "install", lambda _py, _work: (True, "ok"))
    monkeypatch.setattr(m2_pipeline, "installed_versions", lambda _py, _work: {})
    monkeypatch.setattr(m2_pipeline, "run_tests", lambda _py, _work: (True, "passed"))
    monkeypatch.setattr(m2_pipeline, "audit_result", lambda _py, _work: ([], True))
    monkeypatch.setattr(m2_pipeline, "docker_run_reports", lambda: [])
    monkeypatch.setattr(
        m2_pipeline, "process_findings",
        lambda *args: observed.update(skip_hidden_tests=args[-1]),
    )

    report = m2_pipeline.run_repository(
        original, object(), scoring_metadata={"hidden_test": "case/test_hidden.py"},
    )

    assert observed["skip_hidden_tests"] is True
    assert report["test_execution"] == {
        "visible_tests": "docker", "hidden_tests": "disabled",
        "extra_tests": "disabled", "dependency_install": "docker", "audit": "host",
    }


@pytest.mark.parametrize(
    ("runner", "message"),
    [
        ("hidden", "Hidden tests are disabled in Docker mode"),
        ("extra", "Extra tests are disabled in Docker mode"),
    ],
)
def test_docker_mode_helpers_never_fall_back_to_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runner: str, message: str,
) -> None:
    host_calls: list[Path] = []
    monkeypatch.setattr(
        m2_metadata, "_run_test_file",
        lambda work, source: host_calls.append(source),
    )
    test_file = tmp_path / "test_extra.py"
    test_file.write_text("def test_example(): pass\n", encoding="utf-8")

    with sandbox.configured_test_sandbox("docker"):
        with pytest.raises(RuntimeError, match=message):
            if runner == "hidden":
                m2_metadata._run_hidden_test(tmp_path, "case/test_hidden.py")
            else:
                m2_metadata.run_extra_test_result(tmp_path, test_file)

    assert host_calls == []


def test_pr_workflow_rejects_extra_tests_in_docker_mode(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "allowed_repos.txt").write_text("acme/repository\n", encoding="utf-8")
    case = project / "case"
    case.mkdir()
    (case / "requirements.txt").write_text("sample==1\n", encoding="utf-8")
    extra_test = project / "test_extra.py"
    extra_test.write_text("def test_example(): pass\n", encoding="utf-8")

    with sandbox.configured_test_sandbox("docker"):
        with pytest.raises(cobbsagent_pr.PRWorkflowError, match="disabled in Docker mode"):
            cobbsagent_pr.run_pr(
                "https://github.com/acme/repository", case,
                project_root=project, extra_tests=extra_test,
            )


def test_interrupted_cli_checkpoints_and_retries_current_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    (repository / "requirements.txt").write_text("sample==1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        m2_cli, "discover_repositories", lambda _paths: [repository],
    )

    class FakeOllama:
        backend_name = "ollama"
        model = "fake"

        def __init__(self, model: str) -> None:
            self.model = model
            self.requests_today = 0
            self.total_requests = 0

    monkeypatch.setattr(m2_cli, "OllamaBackend", FakeOllama)
    monkeypatch.setattr(
        m2_cli, "run_repository",
        lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt()),
    )

    assert m2_cli.main(["--backends", "ollama:fake", str(repository)]) == 2
    checkpoint_path = tmp_path / "report.resume.json"
    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    assert checkpoint["interrupted"] is True
    assert checkpoint["repos"][0]["error"].startswith("Interrupted;")

    observed_resume_attempts: list[list[dict[str, Any]]] = []

    def resume_repository(
        original: Path, backend: Any, runs: int = 1,
        resume_attempts: list[dict[str, Any]] | None = None, **kwargs: Any,
    ) -> dict[str, Any]:
        resume_attempts_seen = resume_attempts or []
        observed_resume_attempts.append(resume_attempts_seen)
        return {"repo": str(original), "baseline": None, "attempts": []}

    monkeypatch.setattr(m2_cli, "run_repository", resume_repository)
    assert m2_cli.main([
        "--resume", "--backends", "ollama:fake", str(repository),
    ]) == 0
    assert observed_resume_attempts == [[]]


@pytest.mark.skipif(
    sys.platform != "win32", reason="Windows console control events only",
)
def test_windows_ctrl_break_runs_python_cleanup(tmp_path: Path) -> None:
    ready = tmp_path / "ready"
    cleaned = tmp_path / "cleaned"
    script = (
        "import time\n"
        "from pathlib import Path\n"
        "from cobbs.m2_cli import _configure_console_interrupts\n"
        "_configure_console_interrupts()\n"
        f"ready = Path({str(ready)!r})\n"
        f"cleaned = Path({str(cleaned)!r})\n"
        "ready.write_text('ready', encoding='utf-8')\n"
        "try:\n"
        "    while True:\n"
        "        time.sleep(0.05)\n"
        "except KeyboardInterrupt:\n"
        "    pass\n"
        "finally:\n"
        "    cleaned.write_text('done', encoding='utf-8')\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        deadline = time.monotonic() + 10
        while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready.exists(), "child process did not become ready"

        process.send_signal(signal.CTRL_BREAK_EVENT)
        output, _ = process.communicate(timeout=10)

        assert process.returncode == 0, output
        assert cleaned.read_text(encoding="utf-8") == "done"
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
