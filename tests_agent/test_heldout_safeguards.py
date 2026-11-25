import hashlib
import json
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

# For real symlink checks, open PowerShell with "Run as administrator" and run:
# & 'C:\Program Files\Python313\python.exe' -B -m pytest -q -p no:cacheprovider tests_agent\test_heldout_safeguards.py -k "safe_path_rejects_traversal_and_symlinks or manifest_rejects_symlinked_files"
from cobbs.gemini import GeminiBackend
from cobbs.heldout_files import PROTECTED, file_role, is_symlink_or_junction
from cobbs.m2_cli import (
    _record_heldout_admin_override,
    _record_heldout_upload_approval,
    current_user_is_windows_administrator,
    main,
    validate_heldout_admin,
    validate_heldout_upload,
)
from cobbs.m2_reporting import build_json_report
from cobbs.safety import (
    agent_read_context,
    build_task_prompt,
    filter_model_test_output,
    read_file,
    safe_path,
)
from tools.hash_evidence import (
    collect_evidence_hashes,
    main as hash_evidence_main,
)
from tools.hash_manifest import create_manifest, verify_manifest


@pytest.mark.parametrize(
    "relative_path",
    [
        "heldout/case/app.py",
        "heldout_hidden/case/test_hidden.py",
        "dev_from_heldout_20261117/case/app.py",
        "C:\\heldout_store\\cases\\case\\app.py",
        "heldout_store/cases/case/app.py",
        "heldout_logs/case.jsonl",
        "labels/expected.json",
        "MANIFEST.sha256",
        "subdir/manifest.json",
        "expected.json",
    ],
)
def test_safe_path_rejects_protected_evaluation_paths(tmp_path, relative_path):
    with agent_read_context(True, "synthetic-case"):
        with pytest.raises(ValueError):
            safe_path(tmp_path, relative_path)


def test_heldout_read_policy_allows_source_but_blocks_visible_tests(tmp_path):
    source = tmp_path / "app.py"
    visible_test = tmp_path / "test_app.py"
    source.write_text("value = 1\n", encoding="utf-8")
    visible_test.write_text("assert True\n", encoding="utf-8")

    with agent_read_context(True, "synthetic-case"):
        assert safe_path(tmp_path, "app.py") == source
        with pytest.raises(ValueError, match="protected"):
            safe_path(tmp_path, "test_app.py")
        with pytest.raises(ValueError, match="protected"):
            safe_path(tmp_path, "tests.py")
        assert read_file(tmp_path, "expected.json").startswith("Error:")


def test_safe_path_rejects_traversal_and_symlinks(tmp_path):
    outside = tmp_path.parent / f"{tmp_path.name}-outside.py"
    outside.write_text("sentinel = True\n", encoding="utf-8")
    with pytest.raises(ValueError, match="traversal"):
        safe_path(tmp_path, "..\\outside.py")

    link = tmp_path / "linked.py"
    try:
        link.symlink_to(outside)
    except OSError as exc:
        pytest.skip(
            f"file symlink creation is not permitted; run the documented "
            f"selector from an elevated PowerShell: {exc}"
        )
    with pytest.raises(ValueError, match="symlinks"):
        safe_path(tmp_path, "linked.py")

    linked_directory = tmp_path / "linked_directory"
    try:
        linked_directory.symlink_to(tmp_path.parent, target_is_directory=True)
    except OSError as exc:
        pytest.skip(
            f"directory symlink creation is not permitted; run the documented "
            f"selector from an elevated PowerShell: {exc}"
        )
    with pytest.raises(ValueError, match="symlinks"):
        safe_path(tmp_path, "linked_directory/outside.py")


def test_safe_path_rejects_windows_junctions(monkeypatch, tmp_path):
    junction = tmp_path / "junction"
    monkeypatch.setattr(
        "cobbs.safety.is_symlink_or_junction",
        lambda candidate: candidate == junction,
    )
    with pytest.raises(ValueError, match="symlinks"):
        safe_path(tmp_path, "junction/app.py")


@pytest.mark.parametrize(
    ("mode", "attributes"),
    [(stat.S_IFLNK, 0), (stat.S_IFDIR, 0x400)],
)
def test_link_detector_recognizes_symlinks_and_reparse_points(
    monkeypatch, tmp_path, mode, attributes,
):
    def fake_lstat(path):
        assert path.name == "synthetic-link"
        return SimpleNamespace(st_mode=mode, st_file_attributes=attributes)

    monkeypatch.setattr(Path, "lstat", fake_lstat)
    assert is_symlink_or_junction(tmp_path / "synthetic-link")


def test_prompt_preload_skips_visible_test_files(tmp_path):
    (tmp_path / "app.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "test_app.py").write_text(
        "VISIBLE_TEST_SENTINEL\n", encoding="utf-8",
    )
    with agent_read_context(True, "synthetic-case"):
        prompt = build_task_prompt("pkg", "1.0", "2.0", "failure", tmp_path)
    assert "value = 1" in prompt
    assert "VISIBLE_TEST_SENTINEL" not in prompt


def test_test_output_redacts_protected_paths_and_truncates():
    class Trace:
        def __init__(self):
            self.events = []

        def log(self, name, **details):
            self.events.append((name, details))

    trace = Trace()
    with agent_read_context(True, "synthetic-case"):
        output = filter_model_test_output(
            "safe line\nC:\\heldout_store\\hidden_tests\\secret.py\n" + "x" * 3100,
            trace,
        )
    assert "secret.py" not in output
    assert len(output) == 3000
    assert [name for name, _ in trace.events] == [
        "protected_test_output_redacted",
        "test_output_truncated",
    ]


def test_heldout_upload_requires_and_records_explicit_approval():
    with pytest.raises(ValueError, match="approval"):
        validate_heldout_upload(True, True, None, uses_gemini=True)
    assert validate_heldout_upload(
        True, True, "  approved for this run  ", uses_gemini=True,
    ) == "approved for this run"
    assert validate_heldout_upload(
        True, True, None, uses_gemini=False,
    ) is None


def test_cli_aborts_heldout_gemini_opt_in_before_discovery(monkeypatch, capsys):
    def unexpected_discovery(paths):
        assert paths == ["synthetic-path"]
        pytest.fail("repository discovery must not run after preflight failure")

    monkeypatch.setattr("cobbs.m2_cli.discover_repositories", unexpected_discovery)
    with pytest.raises(SystemExit) as exc:
        main([
            "--heldout", "--allow-code-upload",
            "--backends", "gemini:synthetic-model",
            "synthetic-path",
        ])
    assert exc.value.code == 2
    assert "approval text" in capsys.readouterr().err


def test_cli_accepts_approval_override_without_starting_backend(
    monkeypatch, capsys,
):
    def no_repositories(paths):
        assert [str(path) for path in paths] == ["synthetic-path"]
        return []

    def fail_backend(*args, **kwargs):
        pytest.fail(f"backend must not be constructed: {args}, {kwargs}")

    monkeypatch.setattr("cobbs.m2_cli.discover_repositories", no_repositories)
    monkeypatch.setattr(
        "cobbs.m2_cli.current_user_is_windows_administrator",
        lambda: False,
    )
    monkeypatch.setattr(
        "cobbs.m2_cli.create_backend_chain", fail_backend,
    )
    with pytest.raises(SystemExit) as exc:
        main([
            "--heldout", "--allow-code-upload",
            "--heldout-upload-approval", "owner approved synthetic run",
            "--backends", "gemini:synthetic-model",
            "synthetic-path",
        ])
    assert exc.value.code == 2
    error = capsys.readouterr().err
    assert "no repository with requirements.txt found" in error
    assert "approval text" not in error


def test_cli_accepts_admin_override_without_starting_backend(
    monkeypatch, capsys,
):
    def no_repositories(paths):
        assert [str(path) for path in paths] == ["synthetic-path"]
        return []

    def fail_backend(*args, **kwargs):
        pytest.fail(f"backend must not be constructed: {args}, {kwargs}")

    monkeypatch.setattr("cobbs.m2_cli.discover_repositories", no_repositories)
    monkeypatch.setattr(
        "cobbs.m2_cli.current_user_is_windows_administrator",
        lambda: True,
    )
    monkeypatch.setattr("cobbs.m2_cli.create_backend_chain", fail_backend)
    with pytest.raises(SystemExit) as exc:
        main([
            "--heldout", "--heldout-admin-override",
            "owner approved synthetic exception",
            "--backends", "ollama:synthetic-model", "synthetic-path",
        ])
    assert exc.value.code == 2
    error = capsys.readouterr().err
    assert "no repository with requirements.txt found" in error
    assert "non-administrator" not in error


def test_heldout_approval_is_written_to_report_metadata():
    report = {}
    _record_heldout_upload_approval(
        report, "owner approved synthetic run",
    )
    assert report == {
        "heldout_upload_approval": "owner approved synthetic run",
    }


def test_heldout_run_requires_non_admin_or_explicit_owner_approval():
    with pytest.raises(ValueError, match="non-administrator"):
        validate_heldout_admin(True, None, is_admin=True)
    assert validate_heldout_admin(
        True, " owner approved exception ", is_admin=True,
    ) == "owner approved exception"
    assert validate_heldout_admin(True, None, is_admin=False) is None
    with pytest.raises(ValueError, match="only valid"):
        validate_heldout_admin(
            True, "unneeded approval", is_admin=False,
        )
    with pytest.raises(ValueError, match="requires --heldout"):
        validate_heldout_admin(
            False, "approval without held-out mode", is_admin=True,
        )


def test_windows_admin_check_detects_filtered_administrators_sid(monkeypatch):
    monkeypatch.setattr("cobbs.m2_cli.sys.platform", "win32")
    monkeypatch.setattr(
        "cobbs.m2_cli.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            stdout=(
                '"Group Name","Type","SID","Attributes"\r\n'
                '"Administrators","Alias","S-1-5-32-544",'
                '"Group used for deny only"\r\n'
            ),
        ),
    )
    assert current_user_is_windows_administrator()


def test_windows_admin_check_fails_closed_when_group_query_fails(monkeypatch):
    monkeypatch.setattr("cobbs.m2_cli.sys.platform", "win32")

    def missing_whoami(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr("cobbs.m2_cli.subprocess.run", missing_whoami)
    with pytest.raises(ValueError, match="Could not verify"):
        current_user_is_windows_administrator()


def test_cli_blocks_admin_heldout_run_before_discovery(monkeypatch, capsys):
    def unexpected_discovery(paths):
        pytest.fail(f"repository discovery must not run: {paths}")

    monkeypatch.setattr(
        "cobbs.m2_cli.current_user_is_windows_administrator",
        lambda: True,
    )
    monkeypatch.setattr(
        "cobbs.m2_cli.discover_repositories",
        unexpected_discovery,
    )
    with pytest.raises(SystemExit) as exc:
        main([
            "--heldout", "--backends", "ollama:synthetic-model",
            "synthetic-path",
        ])
    assert exc.value.code == 2
    assert "--heldout-admin-override" in capsys.readouterr().err


def test_heldout_admin_override_is_preserved_in_json_report():
    metadata = {}
    _record_heldout_admin_override(
        metadata, "owner approved synthetic admin exception",
    )
    report = build_json_report(
        {"repos": [], **metadata},
        generated_at_utc="2026-01-01T00:00:00+00:00",
    )
    assert report["heldout_admin_override_approval"] == (
        "owner approved synthetic admin exception"
    )


def test_gemini_request_logger_appends_case_and_body_hash(tmp_path, monkeypatch):
    backend = GeminiBackend(log_model_requests=True)
    monkeypatch.setattr("cobbs.gemini.REQUEST_LOG_DIR", tmp_path)
    body = b'{"systemInstruction":{"parts":[{"text":"synthetic"}]}}'
    with agent_read_context(True, "synthetic-case"):
        backend._log_request_body(body)
        backend._log_request_body(body)

    log_path = tmp_path / "synthetic-case.jsonl"
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    records = [json.loads(line) for line in lines]
    assert all(record["case_id"] == "synthetic-case" for record in records)
    assert all(record["request_body"] == body.decode("utf-8") for record in records)
    assert all(
        record["sha256"] == hashlib.sha256(body).hexdigest()
        for record in records
    )


def test_gemini_request_logger_requires_case_context(tmp_path, monkeypatch):
    backend = GeminiBackend(log_model_requests=True)
    monkeypatch.setattr("cobbs.gemini.REQUEST_LOG_DIR", tmp_path)
    with pytest.raises(RuntimeError, match="held-out case context"):
        backend._log_request_body(b'{"synthetic":true}')
    assert list(tmp_path.iterdir()) == []


def test_gemini_request_logger_rejects_workspace_directory(monkeypatch):
    backend = GeminiBackend(log_model_requests=True)
    monkeypatch.setattr(
        "cobbs.gemini.REQUEST_LOG_DIR",
        Path(__file__).resolve().parents[1],
    )
    with agent_read_context(True, "synthetic-case"):
        with pytest.raises(RuntimeError, match="outside the agent workspace"):
            backend._log_request_body(b'{"synthetic":true}')


def test_manifest_create_verify_and_probe_exclusion(tmp_path):
    store = tmp_path / "store"
    (store / "cases" / "sample").mkdir(parents=True)
    (store / "labels").mkdir()
    (store / "cases" / "sample" / "app.py").write_text(
        "value = 1\n", encoding="utf-8",
    )
    (store / "cases" / "sample" / "test_app.py").write_text(
        "assert True\n", encoding="utf-8",
    )
    (store / "labels" / "expected.json").write_text(
        '{"sample":"synthetic"}\n', encoding="utf-8",
    )
    (store / "probe.txt").write_text("must not be recorded\n", encoding="utf-8")
    manifest = store / "MANIFEST.json"

    count, digest = create_manifest(store, manifest)
    assert count == 3
    assert digest
    document = json.loads(manifest.read_text(encoding="utf-8"))
    assert "probe.txt" not in {entry["path"] for entry in document["entries"]}
    assert verify_manifest(store, manifest) == (count, digest)

    (store / "labels" / "expected.json").write_text(
        '{"sample":"changed"}\n', encoding="utf-8",
    )
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_manifest(store, manifest)


def test_manifest_rejects_symlinked_files(tmp_path):
    store = tmp_path / "store"
    store.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("synthetic\n", encoding="utf-8")
    try:
        (store / "linked.txt").symlink_to(outside)
    except OSError as exc:
        pytest.skip(
            f"file symlink creation is not permitted; run the documented "
            f"selector from an elevated PowerShell: {exc}"
        )
    with pytest.raises(ValueError, match="symlink"):
        create_manifest(store, store / "MANIFEST.json")


def test_manifest_rejects_windows_junctions(monkeypatch, tmp_path):
    store = tmp_path / "store"
    store.mkdir()
    junction = store / "junction"
    junction.mkdir()
    monkeypatch.setattr(
        "tools.hash_manifest.is_symlink_or_junction",
        lambda candidate: candidate == junction,
    )
    with pytest.raises(ValueError, match="symlink"):
        create_manifest(store, store / "MANIFEST.json")


def test_case_id_paths_are_classified_as_protected():
    assert file_role("heldout/CASE_IDS.txt", heldout=True) == PROTECTED
    assert file_role(
        "dev_from_heldout_20261117/CASE_IDS.txt", heldout=True,
    ) == PROTECTED

def test_evidence_hasher_covers_named_files_and_all_evidence_directories(
    tmp_path, capsys,
):
    files = {
        "heldout_agent_20261117.json": b"synthetic heldout summary",
        "report.resume.json": b"synthetic resume",
        "traces/nested/trace.jsonl": b"synthetic trace",
        "cache/response.jsonl": b"synthetic cache",
        "patches/change.diff": b"synthetic patch",
    }
    for relative, content in files.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    hashes = dict(collect_evidence_hashes(tmp_path))
    assert set(hashes) == set(files)
    assert hashes["report.resume.json"] == hashlib.sha256(
        files["report.resume.json"],
    ).hexdigest()
    assert hash_evidence_main(["--root", str(tmp_path)]) == 0
    output = capsys.readouterr().out.splitlines()
    assert {line.split("  ", 1)[1] for line in output} == set(files)
