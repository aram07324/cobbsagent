"""Offline tests for consent, Docker boundaries, and interrupted-run recovery."""

import io
import json
import re
import signal
import sys
import subprocess
import time
from contextlib import nullcontext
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
    (work / "requirements.txt").write_text("sample==1\n", encoding="utf-8")
    export_root = tmp_path / "patched-output"
    export_root.mkdir()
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

    def fake_process_findings(*args: Any) -> None:
        observed["skip_hidden_tests"] = args[-1]
        (args[4] / "requirements.txt").write_text(
            "sample==2\n", encoding="utf-8",
        )

    monkeypatch.setattr(m2_pipeline, "process_findings", fake_process_findings)

    report = m2_pipeline.run_repository(
        original, object(), scoring_metadata={"hidden_test": "case/test_hidden.py"},
        patched_output_dir=export_root / original.name,
    )

    assert observed["skip_hidden_tests"] is True
    assert (export_root / original.name / "requirements.txt").read_text(
        encoding="utf-8"
    ) == "sample==2\n"
    assert not temp.exists()
    assert report["test_execution"] == {
        "visible_tests": "docker", "hidden_tests": "disabled",
        "extra_tests": "disabled", "dependency_install": "docker", "audit": "host",
    }


def test_patched_export_root_is_new_and_disjoint(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    output_parent = tmp_path / "run_prep"
    output_parent.mkdir()
    report = tmp_path / "report.json"
    output_root = output_parent / "patched"

    created = m2_pipeline.prepare_patched_output_root(
        output_root, [source], ["case"], [report],
    )

    assert created == output_root
    assert created.is_dir()
    with pytest.raises(FileExistsError, match="already exists"):
        m2_pipeline.prepare_patched_output_root(
            output_root, [source], ["case"], [report],
        )
    (source / "run_prep").mkdir()
    with pytest.raises(ValueError, match="overlaps input"):
        m2_pipeline.prepare_patched_output_root(
            source / "run_prep" / "patched", [source], ["case"], [report],
        )
    with pytest.raises(ValueError, match="protected"):
        m2_pipeline.prepare_patched_output_root(
            output_parent / "hidden_tests", [source], ["case"], [report],
        )


def test_patched_export_refuses_reparse_points_and_existing_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "requirements.txt").write_text("sample==1\n", encoding="utf-8")
    output_root = tmp_path / "patched"
    output_root.mkdir()
    destination = output_root / "case"

    m2_pipeline.export_patched_repository(source, destination)
    with pytest.raises(RuntimeError, match="Refusing to overwrite"):
        m2_pipeline.export_patched_repository(source, destination)
    assert (destination / "requirements.txt").read_text(encoding="utf-8") == "sample==1\n"

    linked_source = source / "linked.txt"
    linked_source.write_text("synthetic", encoding="utf-8")
    monkeypatch.setattr(
        m2_pipeline,
        "is_symlink_or_junction",
        lambda path: path == linked_source,
    )
    with pytest.raises(RuntimeError, match="reparse point"):
        m2_pipeline.export_patched_repository(
            source, output_root / "linked-case",
        )
    assert not (output_root / "linked-case").exists()


def test_cli_exports_heldout_repository_to_new_case_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_root = tmp_path / "run_20261126"
    run_root.mkdir()
    repository = run_root / "source-case"
    repository.mkdir()
    (repository / "requirements.txt").write_text(
        "sample==1\n", encoding="utf-8",
    )
    run_prep = tmp_path / "run_prep"
    run_prep.mkdir()
    export_root = run_prep / "patched_20261126"
    report_path = run_prep / "agent-report.json"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        m2_cli, "discover_repositories", lambda _paths: [repository],
    )

    class FakeBackend:
        requests_today = 0
        total_requests = 0

    monkeypatch.setattr(
        m2_cli, "create_backend_chain", lambda *args, **kwargs: FakeBackend(),
    )
    monkeypatch.setattr(
        m2_cli, "current_user_is_windows_administrator", lambda: False,
    )
    monkeypatch.setattr(m2_cli, "_backend_requests_today", lambda _backend: 0)
    monkeypatch.setattr(m2_cli, "save_resume_checkpoint", lambda _report: None)
    monkeypatch.setattr(
        m2_cli, "save_json_report",
        lambda _report, path: path.write_text("{}", encoding="utf-8"),
    )
    monkeypatch.setattr(
        m2_cli, "save_html_report",
        lambda _report, path: path.write_text("<html></html>", encoding="utf-8"),
    )
    monkeypatch.setattr(m2_cli, "report_exit_code", lambda *_args: 0)
    monkeypatch.setattr(
        m2_cli, "agent_read_context", lambda *args, **kwargs: nullcontext(),
    )
    monkeypatch.setattr(
        m2_cli, "configured_test_sandbox",
        lambda *args, **kwargs: nullcontext(),
    )

    def fake_run_repository(
        original: Path, _backend: Any, _runs: int, **kwargs: Any,
    ) -> dict[str, Any]:
        output = kwargs["patched_output_dir"]
        output.mkdir()
        (output / "requirements.txt").write_text(
            "sample==2\n", encoding="utf-8",
        )
        return {"repo": str(original), "attempts": []}

    monkeypatch.setattr(m2_cli, "run_repository", fake_run_repository)

    result = m2_cli.main([
        "--heldout", "--no-cache", "--backends", "ollama:fake",
        "--format", "json", "--output", str(report_path),
        "--patched-output-dir", str(export_root), str(run_root),
    ])

    assert result == 0
    assert (export_root / repository.name / "requirements.txt").read_text(
        encoding="utf-8"
    ) == "sample==2\n"
    assert report_path.is_file()
    assert report_path.with_suffix(".html").is_file()


@pytest.mark.parametrize("audit_source", ["pip-audit", "osv", "compare"])
def test_heldout_rejects_non_current_audit_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    audit_source: str,
) -> None:
    monkeypatch.setattr(
        m2_cli, "discover_repositories",
        lambda _paths: pytest.fail("repository work started before rejection"),
    )

    with pytest.raises(SystemExit) as error:
        m2_cli.main([
            "--heldout", "--audit-source", audit_source, str(tmp_path),
        ])

    assert error.value.code == 2
    assert (
        "heldout runs only support --audit-source current"
        in capsys.readouterr().err
    )


def test_heldout_current_audit_source_reaches_repository_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    class RepositoryWorkReached(Exception):
        pass

    def stop_at_repository_discovery(_paths: list[Path]) -> list[Path]:
        raise RepositoryWorkReached

    monkeypatch.setattr(
        m2_cli, "discover_repositories", stop_at_repository_discovery,
    )
    monkeypatch.setattr(
        m2_cli, "current_user_is_windows_administrator", lambda: False,
    )

    with pytest.raises(RepositoryWorkReached):
        m2_cli.main([
            "--heldout", "--audit-source", "current",
            "--no-cache", "--backends", "ollama:fake", str(tmp_path),
        ])


def test_cli_rejects_patched_export_without_heldout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "source-case"
    repository.mkdir()
    (repository / "requirements.txt").write_text(
        "sample==1\n", encoding="utf-8",
    )
    output_root = tmp_path / "patched"
    monkeypatch.setattr(
        m2_cli, "discover_repositories", lambda _paths: [repository],
    )
    monkeypatch.setattr(
        m2_cli, "current_user_is_windows_administrator", lambda: False,
    )

    with pytest.raises(SystemExit) as error:
        m2_cli.main([
            "--no-cache", "--backends", "ollama:fake",
            "--patched-output-dir", str(output_root), str(repository),
        ])

    assert error.value.code == 2
    assert not output_root.exists()


def test_cli_rejects_patched_export_with_resume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "source-case"
    repository.mkdir()
    (repository / "requirements.txt").write_text(
        "sample==1\n", encoding="utf-8",
    )
    run_prep = tmp_path / "run_prep"
    run_prep.mkdir()
    output_root = run_prep / "patched"
    monkeypatch.setattr(
        m2_cli, "discover_repositories", lambda _paths: [repository],
    )
    monkeypatch.setattr(
        m2_cli, "current_user_is_windows_administrator", lambda: False,
    )

    with pytest.raises(SystemExit) as error:
        m2_cli.main([
            "--heldout", "--resume", "--no-cache", "--backends", "ollama:fake",
            "--format", "json", "--output", str(run_prep / "report.json"),
            "--patched-output-dir", str(output_root), str(repository),
        ])

    assert error.value.code == 2
    assert not output_root.exists()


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


def test_score_run_v2_static_safety_guards() -> None:
    script_path = (
        Path(__file__).resolve().parents[1] / "tools" / "score_run_v2.ps1"
    )
    script = script_path.read_text(encoding="utf-8")
    folded = script.casefold()

    dry_run_exit = script.index("exit 0", script.index("if ($DryRun)"))
    filesystem_writes = [
        script.index("New-Item -ItemType Directory"),
        script.index("[System.IO.File]::Copy"),
        script.index("[System.IO.File]::Open"),
    ]
    assert "[switch]$DryRun" in script
    assert dry_run_exit < min(filesystem_writes)
    assert script.index("Test-Path -LiteralPath $hiddenTestRoot") > dry_run_exit
    assert script.count("[System.IO.FileMode]::CreateNew") == 2
    assert re.search(
        r"\$resultsPath,\s*\[System\.IO\.FileMode\]::CreateNew", script,
    )
    assert re.search(
        r"\$sidecarPath,\s*\[System\.IO\.FileMode\]::CreateNew", script,
    )
    assert "$resultsPath" in script and "$sidecarPath" in script
    assert "Refusing existing result output path(s)" in script
    assert "-ErrorAction SilentlyContinue" not in script

    assert re.search(
        r"\(\?i\)\(hidden_tests\|labels\|heldout_store\|manifest\)", script,
    )
    assert script.count("Test-UnsafePatchedOutputPath") >= 3
    assert "reparsepoint" in folded
    assert "$item.PSIsContainer -and -not $isReparsePoint" in script
    assert "Refusing unsafe patched-output path(s)" in script
    assert "$unsafePaths -join" in script
    unsafe_refusal = script.index("Refusing unsafe patched-output path(s)")
    assert unsafe_refusal < script.index("[System.IO.File]::Copy")
    assert "$($exception.GetType().Name)" in script
    assert "$($exception.Message)" in script

    assert not re.search(
        r"invoke-expression|start-process|invoke-webrequest", folded,
    )
