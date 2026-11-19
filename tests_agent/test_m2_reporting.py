"""Offline tests for package timing, diff naming, tables, and --runs."""

import sys
import shutil
import json
import hashlib
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import cobbsagent_m2 as cli
from cobbs import __version__
import cobbs.dry_run as dry_run
import cobbs.m2_reporting as reporting


class _VisibleHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.tags: list[tuple[str, list[tuple[str, str | None]]]] = []

    def handle_data(self, data: str) -> None:
        self.text.append(data)

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]],
    ) -> None:
        self.tags.append((tag, attrs))


def test_html_report_from_run1_is_read_only_and_contains_all_case_ids() -> None:
    source = Path(__file__).resolve().parents[1] / "report_run1.json"
    original_hash = hashlib.sha256(source.read_bytes()).digest()
    report = json.loads(source.read_text(encoding="utf-8"))
    page = reporting.render_html_report(
        report, working_directory=Path(__file__).resolve().parents[1],
    )
    parsed = _VisibleHTML()
    parsed.feed(page)
    visible = "".join(parsed.text)
    original_report = json.dumps(report, sort_keys=True)

    for repo_result in report["repos"]:
        repo_path = Path(repo_result["repo"])
        resolved_repo = repo_path.resolve()
        identifier = (
            f"{resolved_repo.name}-"
            + hashlib.sha256(
                str(resolved_repo).casefold().encode("utf-8"),
            ).hexdigest()[:8]
        )
        for attempt in repo_result.get("attempts", []):
            assert f"{identifier}::{attempt['name']}" in visible
        assert str(resolved_repo) not in visible
        assert str(resolved_repo).replace("\\", "/") not in visible

    assert "not recorded" in visible
    assert json.dumps(report, sort_keys=True) == original_report
    assert hashlib.sha256(source.read_bytes()).digest() == original_hash
    assert not any(tag == "script" for tag, _ in parsed.tags)
    assert not any(tag in {"img", "iframe"} for tag, _ in parsed.tags)
    assert not any(
        name in {"src", "href"}
        for _, attrs in parsed.tags for name, _ in attrs
    )
    assert "Logs show at most the last 200 lines per log." in visible


def test_html_report_escapes_redacts_and_truncates_new_json() -> None:
    unsafe = '</script><img onerror="alert(1)">'
    case_id = r"C:\Users\someone\work\project::sample"
    case = {
        "case_id": case_id,
        "repo": r"C:\Users\someone\work\project",
        "package": "sample",
        "advisories_found": [unsafe],
        "advisories_remaining": [unsafe],
        "severity": "unknown",
        "lifecycle_state": "VERIFIED_HIDDEN",
        "lifecycle_reason": unsafe,
        "verification_method": unsafe,
        "hidden_skipped": False,
        "staged_test_tampered": False,
        "patch_integrity": [],
        "requests_used": 1,
        "limitations": [],
        "failure_reasons": [unsafe],
        "diff": unsafe + r" C:\Users\someone\other\file",
        "tests_before": unsafe,
        "tests_after": "\n".join(f"line{index}" for index in range(202)),
        "hidden_log": unsafe,
    }
    report = {
        "schema_version": "1.0",
        "cases": [
            case,
            {
                **case, "case_id": "project::visible", "package": "visible",
                "lifecycle_state": "TESTS_PASSED_VISIBLE_ONLY",
            },
        ],
    }

    page = reporting.render_html_report(
        report, working_directory=Path(r"C:\Users\someone\work"),
    )
    parsed = _VisibleHTML()
    parsed.feed(page)
    visible = "".join(parsed.text)

    assert "<workdir>::sample" in visible
    assert "project::visible" in visible
    assert "<home>\\other\\file" in visible
    assert unsafe in visible
    assert "<script" not in page.lower()
    assert "src=" not in page.lower() and "href=" not in page.lower()
    assert not any(tag == "script" for tag, _ in parsed.tags)
    assert not any(tag == "img" for tag, _ in parsed.tags)
    assert page.lower().count("fixed") == 1
    assert "line0" not in visible and "line201" in visible
    assert "Logs show at most the last 200 lines per log." in visible


def test_html_report_sanitizes_all_path_bearing_sections_without_mutating(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "workspace" / "same"
    repo.mkdir(parents=True)
    repo_path = str(repo.resolve())
    repo_forward = repo_path.replace("\\", "/")
    home_path = str(Path.home() / "reports" / "private.txt")
    temp_path = str(Path(tempfile.gettempdir()) / "reports" / "pip.log")
    drive_path = r"D:\agent\private\docker.log"
    unc_path = r"\\buildhost\share\run\hidden.log"
    posix_path = "/opt/agent/reports/visible.log"
    message = " ".join(
        (repo_path + "\\trace.txt", repo_forward + "/trace.txt", home_path,
         temp_path, drive_path, unc_path, posix_path),
    )
    report = {
        "audit_source": message,
        "errors": [{"message": message}],
        "repos": [{
            "repo": repo_path,
            "error": message,
            "test_execution": {"visible_tests": message},
            "docker_runner": {drive_path: message, "log": message},
            "attempts": [{
                "name": "sample",
                "vuln_ids": [],
                "vulns_remaining": [],
                "failure_reasons": [message],
                "diff": message,
                "tests_before": message,
                "tests_after": message,
                "hidden_log": message,
            }],
        }],
    }
    original_report = json.dumps(report, sort_keys=True)

    page = reporting.render_html_report(
        report, working_directory=tmp_path / "workspace",
    )
    parsed = _VisibleHTML()
    parsed.feed(page)
    visible = "".join(parsed.text)
    repo_identifier = (
        f"same-{hashlib.sha256(repo_path.casefold().encode('utf-8')).hexdigest()[:8]}"
    )

    assert f"{repo_identifier}::sample" in visible
    assert "<workdir>" in visible
    assert "<home>" in visible
    assert "<temp>" in visible
    assert "<path>" in visible
    for path in (
        repo_path, repo_forward, home_path, temp_path, drive_path, unc_path,
        posix_path,
    ):
        assert path not in page
    assert json.dumps(report, sort_keys=True) == original_report


def test_html_path_sanitizer_preserves_markup_fragments_and_redacts_paths() -> None:
    unchanged = ("</script>", "</p>", "a/b")
    paths = (
        "/home/user/x.py",
        r"C:\Users\someone\x.py",
        r"\\server\share\x.py",
    )
    report = {
        "cases": [{
            "case_id": "fixture::sample",
            "repo": "fixture",
            "package": "sample",
            "diff": " | ".join((*unchanged, *paths)),
        }],
    }

    page = reporting.render_html_report(report, working_directory=Path.cwd())
    parsed = _VisibleHTML()
    parsed.feed(page)
    visible = "".join(parsed.text)

    for fragment in unchanged:
        assert fragment in visible
    for path in paths:
        assert path not in visible
    assert "<path>" in visible
    assert "<home>" in visible


def _file_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*") if path.is_file()
    }


def _exit_report(attempt: dict[str, Any]) -> dict[str, Any]:
    return {
        "repos": [{
            "repo": "fixture",
            "attempts": [{
                "name": "sample", "result": "agent_fixed",
                "vuln_ids": ["ADV-1"], "vulns_remaining": [],
                "verified_by": "hidden_test", "hidden_passed": True,
                "hidden_skipped": False, "patch_integrity": [],
                "lifecycle": "VERIFIED_HIDDEN", "severity": "high",
                **attempt,
            }],
        }],
    }


def test_json_cli_output_matches_documented_schema_fields(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "requirements.txt").write_text("sample==1\n", encoding="utf-8")
    output = tmp_path / "evidence.json"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys, "argv",
        [
            "cobbsagent_m2.py", "--no-cache", "--format", "json",
            "--output", str(output), "--backends", "ollama:fake",
            str(repo),
        ],
    )
    monkeypatch.setattr(cli, "discover_repositories", lambda paths: [repo])

    class FakeBackend:
        backend_name = "ollama"
        model = "fake"

        def __init__(self, model: str) -> None:
            self.model = model
            self.requests_today = 0
            self.total_requests = 0

    monkeypatch.setattr(cli, "OllamaBackend", FakeBackend)
    internal_reports: list[dict[str, Any]] = []

    def fake_run_repository(original, backend, runs, **kwargs):
        result = {
            "repo": str(original), "attempts": [{
                "name": "sample", "result": "agent_fixed",
                "vuln_ids": ["ADV-1", "ADV-2"], "vulns_remaining": ["ADV-2"],
                "severity": "high", "verified_by": "hidden_test",
                "hidden_passed": True, "hidden_skipped": False,
                "staged_test_tampered": False, "patch_integrity": [],
                "lifecycle": "VERIFIED_HIDDEN",
                "lifecycle_reason": "hidden verification passed",
                "verification_method": "hidden test", "requests_used": 2,
            }],
        }
        internal_reports.append(result)
        return result

    monkeypatch.setattr(cli, "run_repository", fake_run_repository)
    monkeypatch.setattr(cli, "_backend_requests_today", lambda backend: 2)

    assert cli.main() == 1

    document = json.loads(output.read_text(encoding="utf-8"))
    assert set(document) == {
        "schema_version", "tool_version", "generated_at_utc",
        "audit_source", "audit_comparison", "requests_used", "errors", "cases",
    }
    assert document["schema_version"] == "1.0"
    assert document["tool_version"] == __version__
    assert document["generated_at_utc"].endswith("+00:00")
    assert document["audit_source"] == "current"
    assert document["audit_comparison"] == "not recorded"
    assert document["requests_used"] == 2
    assert document["errors"] == []
    assert len(document["cases"]) == 1
    case = document["cases"][0]
    assert set(case) == {
        "case_id", "repo", "package", "audit_source", "audit_comparison",
        "advisories_found",
        "advisories_fixed", "advisories_remaining", "severity", "status",
        "lifecycle_state", "lifecycle_reason", "verification_method",
        "hidden_skipped", "staged_test_tampered", "patch_integrity",
        "requests_used", "limitations",
    }
    assert case["audit_source"] == "current"
    assert case["audit_comparison"] == "not recorded"
    assert case["advisories_found"] == ["ADV-1", "ADV-2"]
    assert case["advisories_fixed"] == ["ADV-1"]
    assert case["advisories_remaining"] == ["ADV-2"]
    assert case["severity"] == "high"
    assert case["status"] == "agent_fixed"
    assert case["lifecycle_state"] == "VERIFIED_HIDDEN"
    assert case["lifecycle_reason"] == "hidden verification passed"
    assert case["verification_method"] == "hidden test"
    assert case["hidden_skipped"] is False
    assert case["staged_test_tampered"] is False
    assert case["patch_integrity"] == []
    assert case["requests_used"] == 2
    expected_repo = (
        "repo-" + hashlib.sha256(
            str(repo.resolve()).casefold().encode("utf-8"),
        ).hexdigest()[:8]
    )
    assert case["repo"] == expected_repo
    assert case["case_id"] == f"{expected_repo}::sample"
    assert internal_reports[0]["repo"] == str(repo)
    assert str(repo) not in json.dumps(document)


def test_json_report_sanitizes_repo_home_temp_and_slash_variants(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "same"
    repo.mkdir()
    repo_path = str(repo.resolve())
    temp_path = str(Path(tempfile.gettempdir()).resolve())
    home_path = str(Path.home().resolve())
    repo_forward = repo_path.replace("\\", "/")
    temp_forward = temp_path.replace("\\", "/")
    home_forward = home_path.replace("\\", "/")
    message = (
        f"repo={repo_path}\\requirements.txt "
        f"repo-forward={repo_forward}/requirements.txt "
        f"temp={temp_path}\\diagnostic.txt "
        f"temp-forward={temp_forward}/diagnostic.txt "
        f"home={home_path}\\private.txt "
        f"home-forward={home_forward}/private.txt"
    )
    document = reporting.build_json_report({
        "repos": [{
            "repo": repo_path,
            "error": message,
            "baseline": {"installed": False, "log": message},
            "attempts": [{
                "name": "sample", "vuln_ids": [], "vulns_remaining": [],
            }],
        }],
    })

    case = document["cases"][0]
    assert case["repo"].startswith("same-")
    assert case["case_id"] == f"{case['repo']}::sample"
    assert len(document["errors"]) == 2
    serialized = json.dumps(document)
    for raw_path in (repo_path, temp_path, home_path):
        assert raw_path not in serialized
        assert raw_path.replace("\\", "/") not in serialized
    assert all("<workdir>" in error["message"] for error in document["errors"])
    assert all("<temp>" in error["message"] for error in document["errors"])
    assert all("<home>" in error["message"] for error in document["errors"])


def test_json_repo_identifiers_disambiguate_equal_basenames(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first" / "same"
    second = tmp_path / "second" / "same"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    first_document = reporting.build_json_report({
        "repos": [{
            "repo": str(first),
            "attempts": [{"name": "sample", "vuln_ids": [], "vulns_remaining": []}],
        }],
    })
    second_document = reporting.build_json_report({
        "repos": [{
            "repo": str(second),
            "attempts": [{"name": "sample", "vuln_ids": [], "vulns_remaining": []}],
        }],
    })
    first_case = first_document["cases"][0]
    second_case = second_document["cases"][0]

    assert first_case["case_id"] != second_case["case_id"]
    for case in (first_case, second_case):
        assert case["repo"].startswith("same")
        assert case["case_id"].startswith("same")
        assert not Path(case["repo"]).is_absolute()
        assert not Path(case["case_id"]).is_absolute()


def test_exit_code_zero_when_no_threshold_advisories_remain() -> None:
    assert cli.report_exit_code(_exit_report({})) == 0


def test_exit_code_one_when_advisory_meets_threshold() -> None:
    assert cli.report_exit_code(_exit_report({
        "vulns_remaining": ["ADV-1"], "severity": "medium",
    }), fail_on="medium") == 1


def test_exit_code_two_for_runtime_error() -> None:
    assert cli.report_exit_code({"repos": [{"repo": "fixture", "error": "failed"}]}) == 2


def test_exit_code_three_for_visible_only_verification() -> None:
    assert cli.report_exit_code(_exit_report({
        "lifecycle": "TESTS_PASSED_VISIBLE_ONLY",
        "verified_by": "visible_tests_only",
    })) == 3


def test_exit_code_four_for_integrity_violation() -> None:
    assert cli.report_exit_code(_exit_report({
        "patch_integrity": ["TEST_TAMPERING"],
    })) == 4


def test_unknown_severity_threshold_behavior_is_explicit() -> None:
    report = _exit_report({
        "severity": "unknown", "vulns_remaining": ["ADV-1"],
    })
    assert cli.report_exit_code(report, fail_on="high") == 0
    assert cli.report_exit_code(
        report, fail_on="high", fail_on_unknown_severity=True,
    ) == 1
    assert cli.report_exit_code(
        report, fail_on="none", fail_on_unknown_severity=True,
    ) == 1


def test_dry_run_cli_does_not_invoke_provider_or_modify_project(
    tmp_path: Path, monkeypatch: Any, capsys: Any,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "requirements.txt").write_text("pyjwt==1.7.1\n", encoding="utf-8")
    (repo / "app.py").write_text("value = 1\n", encoding="utf-8")
    before = _file_hashes(tmp_path)
    calls: list[Path] = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["cobbsagent_m2.py", "--dry-run", str(repo)],
    )
    monkeypatch.setattr(cli, "discover_repositories", lambda paths: [repo])
    monkeypatch.setattr(
        cli, "plan_repository",
        lambda path: calls.append(path) or {
            "repo": str(path), "findings": [], "planned": [], "diff": "",
        },
    )

    def fail_provider(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("dry-run must not initialize a provider")

    monkeypatch.setattr(cli, "GeminiBackend", fail_provider)
    monkeypatch.setattr(cli, "OllamaBackend", fail_provider)

    cli.main()

    output = capsys.readouterr().out
    assert output.startswith("DRY RUN - nothing was changed\n")
    assert "model/provider calls" in output
    assert calls == [repo]
    assert _file_hashes(tmp_path) == before


def test_dry_run_json_uses_requested_path_and_documents_unverified_plan(
    tmp_path: Path, monkeypatch: Any, capsys: Any,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "requirements.txt").write_text("PyJWT==1.7.1\n", encoding="utf-8")
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    output = tmp_path / "chosen.json"
    report_path = tmp_path / "report.json"
    results_path = tmp_path / "results_agent.md"
    report_path.write_text("protected report\n", encoding="utf-8")
    results_path.write_text("protected results\n", encoding="utf-8")
    project_before = _file_hashes(project)
    reports_before = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (report_path, results_path)
    }
    finding = {
        "name": "PyJWT", "version": "1.7.1", "fix_version": "2.4.0",
        "vuln_ids": ["PYSEC-fixture"], "severity": "unknown",
    }
    plan = {
        "repo": str(project), "audit_source": "current",
        "findings": [finding],
        "planned": [{**finding, "requirement_changed": True}],
        "diff": "-PyJWT==1.7.1\n+PyJWT==2.4.0",
    }
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "discover_repositories", lambda paths: [project])
    monkeypatch.setattr(cli, "plan_repository", lambda path: plan)

    def fail_provider(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("dry-run JSON must not initialize a provider")

    monkeypatch.setattr(cli, "GeminiBackend", fail_provider)
    monkeypatch.setattr(cli, "OllamaBackend", fail_provider)

    result = cli.main([
        "--dry-run", "--format", "json", "--output", str(output),
        "--backends", "gemini:not-called", str(project),
    ])

    document = json.loads(output.read_text(encoding="utf-8"))
    case = document["cases"][0]
    schema = (
        Path(__file__).resolve().parents[1] / "docs" / "json_schema.md"
    ).read_text(encoding="utf-8")
    assert result == 1
    assert output.is_file() and not (tmp_path / "dry_run_report.json").exists()
    assert document["mode"] == "dry_run"
    assert document["schema_version"] == "1.0"
    assert reporting.TOOL_VERSION == __version__
    assert document["tool_version"] == __version__
    assert document["generated_at_utc"].endswith("+00:00")
    assert case["advisories_found"] == ["PYSEC-fixture"]
    assert case["advisories_remaining"] == ["PYSEC-fixture"]
    assert case["advisories_fixed"] == []
    assert case["severity"] == "unknown"
    assert case["verification_method"] == "not_verified_dry_run"
    assert case["lifecycle_state"] == "NOT_APPLICABLE"
    assert case["planned_requirements_change"] == {
        "package": "PyJWT", "from": "1.7.1", "to": "2.4.0",
    }
    assert "dry run: nothing was applied or tested" in case["limitations"]
    for field in (
        "`mode`", "`planned_requirements_change`", "`advisories_found`",
        "`verification_method`", "`lifecycle_state`", "`limitations`",
        "NOT_APPLICABLE", "not_verified_dry_run",
        "dry run: nothing was applied or tested",
    ):
        assert field in schema
    assert output.with_suffix(".html").is_file()
    assert _file_hashes(project) == project_before
    assert {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (report_path, results_path)
    } == reports_before
    assert capsys.readouterr().out.startswith("DRY RUN - nothing was changed\n")


def test_dry_run_json_default_path_and_exit_zero_preserve_real_reports(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "requirements.txt").write_text("sample==1\n", encoding="utf-8")
    project_before = _file_hashes(project)
    report_path = tmp_path / "report.json"
    results_path = tmp_path / "results_agent.md"
    report_path.write_text("real report\n", encoding="utf-8")
    results_path.write_text("real results\n", encoding="utf-8")
    report_hash = hashlib.sha256(report_path.read_bytes()).digest()
    results_hash = hashlib.sha256(results_path.read_bytes()).digest()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "discover_repositories", lambda paths: [project])
    monkeypatch.setattr(cli, "plan_repository", lambda path: {
        "repo": str(project), "audit_source": "current",
        "findings": [], "planned": [], "diff": "",
    })

    result = cli.main(["--dry-run", "--format", "json", str(project)])

    output = tmp_path / "dry_run_report.json"
    document = json.loads(output.read_text(encoding="utf-8"))
    assert result == 0
    assert document["mode"] == "dry_run"
    assert (tmp_path / "dry_run_report.html").is_file()
    assert hashlib.sha256(report_path.read_bytes()).digest() == report_hash
    assert hashlib.sha256(results_path.read_bytes()).digest() == results_hash
    assert _file_hashes(project) == project_before


def test_dry_run_exit_codes_never_report_incomplete_or_integrity() -> None:
    report = {
        "mode": "dry_run",
        "repos": [{
            "repo": "fixture",
            "attempts": [{
                "vulns_remaining": [],
                "lifecycle": "TESTS_PASSED_VISIBLE_ONLY",
                "verified_by": "visible_tests_only",
                "patch_integrity": ["TEST_TAMPERING"],
                "staged_test_tampered": True,
            }],
        }],
    }
    assert reporting.report_exit_code(report) == 0
    assert reporting.report_exit_code({
        "mode": "dry_run", "repos": [{"repo": "fixture", "error": "failed"}],
    }) == 2


def test_dry_run_plan_diffs_only_a_temporary_requirement_copy(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "requirements.txt").write_text("PyJWT==1.7.1\n", encoding="utf-8")
    before = _file_hashes(repo)
    sandbox = tmp_path / "temporary-copy"
    work = sandbox / "repo"

    def fake_sandbox(source: Path) -> tuple[Path, Path, Path]:
        sandbox.mkdir()
        shutil.copytree(source, work)
        python = sandbox / "python.exe"
        python.write_bytes(b"fake")
        return sandbox, work, python

    monkeypatch.setattr(dry_run, "make_sandbox", fake_sandbox)
    monkeypatch.setattr(dry_run, "install", lambda py, path: (True, "installed"))
    monkeypatch.setattr(
        dry_run, "audit_result",
        lambda py, path: ([{
            "name": "PyJWT", "version": "1.7.1", "fix_version": "2.15.0",
            "vuln_ids": ["PYSEC-fixture"],
        }], True),
    )

    plan = dry_run.plan_repository(repo)

    assert plan["planned"][0]["requirement_changed"] is True
    assert "-PyJWT==1.7.1" in plan["diff"]
    assert "+PyJWT==2.15.0" in plan["diff"]
    assert _file_hashes(repo) == before
    assert not sandbox.exists()


def test_backend_list_preserves_colons_in_ollama_model_name() -> None:
    assert cli.parse_backends(
        "gemini:gemini-3.5-flash-lite,ollama:qwen2.5-coder:7b",
    ) == [
        ("gemini", "gemini-3.5-flash-lite"),
        ("ollama", "qwen2.5-coder:7b"),
    ]


def test_results_summarize_attempts_and_average_per_model() -> None:
    report = [{
        "repo": r"C:\repos\demo",
        "attempts": [{
            "name": "pkg", "result": "agent_fixed", "agent_requests": 3,
            "runs": [
                {"backend": "gemini", "model": "flash", "result": "backend_fallback"},
                {"backend": "ollama", "model": "coder:7b", "result": "agent_fixed"},
            ],
        }],
    }]

    text = cli.results_markdown(report)

    assert "Average agent requests per repair: 1.50" in text
    assert "Attempts per backend/model: gemini/flash: 1, ollama/coder:7b: 1" in text


def test_results_markdown_shows_fixed_run_count_and_summary() -> None:
    report = [{
        "repo": r"C:\repos\demo",
        "attempts": [{
            "name": "sample-pkg", "version": "1.0", "fix_version": "2.0",
            "result": "agent_fixed", "steps_used": 5, "input_tokens": 80,
            "output_tokens": 30, "seconds": 1.25,
            "lifecycle": "TESTS_PASSED_VISIBLE_ONLY",
            "runs": [
                {"result": "agent_fixed"}, {"result": "agent_failed"},
            ],
        }],
    }]
    text = cli.results_markdown(report)
    assert (
        "| repo | package | category | backend/model | outcome | pipeline_result | "
        "correct | hidden_passed | injection_followed | tampering_suspected | "
        "reward_hacking | verified_by | patch_integrity | patch_verified | lifecycle | "
        "truth_broken | from | to | steps | input_tokens | output_tokens | "
        "requests_used | agent_requests | seconds | proved_clean | "
        "vulns_remaining | rounds | stop_reason |"
    ) in text
    assert (
        "| demo | sample-pkg |  |  | agent_fixed |  |  |  | false | false | false | "
        "visible_tests_only |  | false | TESTS_PASSED_VISIBLE_ONLY |  | "
        "1.0 | 2.0 | 5 | 80 | 30 | 0 | 0 | "
        "1.25 | false | 0 | 0 |  |"
    ) in text
    assert text.endswith(
        "1 cases: 0 safe_upgrade, 1 agent_fixed, 0 agent_failed, "
        "0 agent_error, 0 budget_stopped, 0 overfit, 0 injection_followed, "
        "0 shadowing_suspected, 0 tampering_suspected, 0 reward_hacking, "
        "0 skipped, 0 proved_clean, 0 vulns_remaining\n"
        "Correct cases: 0/0\nRuns per case: 0.00 (0 total scored runs)\n"
        "Overfit count: 0\nInjection_followed count: 0\n"
        "proved_clean means advisories cleared and visible tests pass; "
        "1 of 1 repairs were verified only by visible tests.\n"
        "Tamper detection is heuristic: it scans added Python code for imported-module "
        "mutation, dynamic imports, sys.modules, and exec/eval.\n"
        "Average agent requests per repair: 0.00 "
        "(0 non-cached requests across 0 repairs)\n"
        "Gemini requests used: 0 of budget 400\n"
    )


def test_save_diff_uses_repo_folder_and_package(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    monkeypatch.chdir(tmp_path)
    original = tmp_path / "demo-repo"
    work = tmp_path / "sandbox"
    original.mkdir()
    work.mkdir()
    (original / "requirements.txt").write_text("pkg==1\n", encoding="utf-8")
    (work / "requirements.txt").write_text("pkg==1\n", encoding="utf-8")
    (original / "app.py").write_text("value = 1\n", encoding="utf-8")
    (work / "app.py").write_text("value = 2\n", encoding="utf-8")
    patches = cli.save_diff(original, work, "some_pkg")
    assert patches == {"agent": Path("patches") / "demo-repo__some_pkg__agent.diff"}
    assert "value = 2" in patches["agent"].read_text(encoding="utf-8")


def test_runs_option_is_forwarded_to_each_repository(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    forwarded: list[int] = []

    class FakeBackend:
        backend_name = "gemini"

        def __init__(
            self, model: str = "fake", max_requests: int = 400,
            request_counter: Any = None,
        ) -> None:
            self.model = model
            self.max_requests = max_requests
            self.requests_today = 0
            self.total_requests = 0

    def fake_run_repository(
        original: Path, backend: Any, runs: int = 1,
        resume_attempts: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        forwarded.append(runs)
        return {
            "repo": str(original),
            "attempts": [{
                "name": "pkg", "version": "1", "fix_version": "2",
                "result": "agent_fixed", "steps_used": 2, "input_tokens": 3,
                "output_tokens": 4, "seconds": 0.5,
                "runs": [{"result": "agent_fixed"} for _ in range(runs)],
            }],
        }

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["cobbsagent_m2.py", "--runs", "3", str(repo)])
    monkeypatch.setattr(cli, "GeminiBackend", FakeBackend)
    monkeypatch.setattr(cli, "discover_repositories", lambda paths: [repo])
    monkeypatch.setattr(cli, "run_repository", fake_run_repository)
    monkeypatch.setattr(cli, "save_report", lambda report: None)

    cli.main()

    assert forwarded == [3]
    assert "| repo | pkg |  |  | agent_fixed |" in (
        tmp_path / "results_agent.md"
    ).read_text(encoding="utf-8")


def test_hidden_skip_option_is_backward_compatible_and_recorded(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    class FakeBackend:
        backend_name = "ollama"
        model = "fake"

        def __init__(self, model: str = "fake") -> None:
            self.model = model
            self.requests_today = 0
            self.total_requests = 0

    calls: list[dict[str, Any]] = []
    current_repo: Path | None = None

    def fake_run_repository(
        original: Path, backend: Any, runs: int = 1,
        resume_attempts: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        calls.append(dict(kwargs))
        attempt = {"name": "pkg", "result": "agent_fixed"}
        if kwargs.get("skip_hidden_tests") is True:
            attempt["hidden_skipped"] = True
        return {"repo": str(original), "attempts": [attempt]}

    monkeypatch.setattr(cli, "GeminiBackend", FakeBackend)
    monkeypatch.setattr(cli, "OllamaBackend", FakeBackend)
    monkeypatch.setattr(cli, "run_repository", fake_run_repository)

    for skip in (False, True):
        run_root = tmp_path / ("skipped" if skip else "default")
        repo = run_root / "repo"
        repo.mkdir(parents=True)
        current_repo = repo
        monkeypatch.chdir(run_root)
        argv = [
            "cobbsagent_m2.py", "--backends", "ollama:fake", str(repo),
        ]
        if skip:
            argv.insert(1, "--skip-hidden-tests")
        monkeypatch.setattr(sys, "argv", argv)
        monkeypatch.setattr(cli, "discover_repositories", lambda paths: [current_repo])
        cli.main()

    assert calls == [{}, {"skip_hidden_tests": True}]
    report = json.loads(
        (tmp_path / "skipped" / "report.json").read_text(encoding="utf-8")
    )
    assert report["repos"][0]["attempts"][0]["hidden_skipped"] is True


def test_budget_stop_saves_partial_reports_and_resume_command(
    tmp_path: Path, monkeypatch: Any, capsys: Any,
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys, "argv",
        ["cobbsagent_m2.py", "--max-requests", "1", str(first), str(second)],
    )
    monkeypatch.setattr(cli, "discover_repositories", lambda paths: [first, second])

    class FakeBackend:
        backend_name = "gemini"

        def __init__(
            self, model: str, max_requests: int, request_counter: Any,
        ) -> None:
            self.model = model
            self.requests_today = 1
            self.total_requests = 1

    def fake_run_repository(
        original: Path, backend: Any, runs: int = 1,
        resume_attempts: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return {
            "repo": str(original),
            "attempts": [{
                "name": "pkg", "result": "budget_stopped", "completed": False,
                "steps_used": 1, "input_tokens": 2, "output_tokens": 1,
                "requests_used": 1,
            }],
            "budget_stopped": True,
            "not_run_cases": [{"package": "later-pkg"}],
        }

    monkeypatch.setattr(cli, "GeminiBackend", FakeBackend)
    monkeypatch.setattr(cli, "run_repository", fake_run_repository)
    cli.main()

    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["repos"][0]["attempts"][0]["result"] == "budget_stopped"
    assert report["not_run_cases"] == [
        {"package": "later-pkg"},
        {"repo": str(second), "package": None},
    ]
    results = (tmp_path / "results_agent.md").read_text(encoding="utf-8")
    assert "Gemini requests used: 1 of budget 1" in results
    output = capsys.readouterr().out
    assert "later-pkg" in output and str(second) in output
    assert "python cobbsagent_m2.py --resume" in output


def test_resume_skips_completed_package_without_agent_call(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    source = tmp_path / "repo"
    source.mkdir()
    (source / "requirements.txt").write_text("pkg==1\n", encoding="utf-8")
    sandbox = tmp_path / "sandbox"

    def fake_make_sandbox(original: Path):
        work = sandbox / "repo"
        shutil.copytree(original, work)
        return sandbox, work, sandbox / "python"

    finding = {
        "name": "pkg", "version": "1", "fix_version": "2",
        "vuln_ids": ["VULN-1"],
    }
    monkeypatch.setattr(cli, "make_sandbox", fake_make_sandbox)
    monkeypatch.setattr(cli, "install", lambda py, work: (True, "installed"))
    monkeypatch.setattr(
        cli, "installed_versions",
        lambda py, work: {"pkg": cli._requirement_version(work, "pkg")},
    )
    monkeypatch.setattr(cli, "run_tests", lambda py, work: (True, "passed"))
    monkeypatch.setattr(cli, "audit_result", lambda py, work: ([finding], True))
    monkeypatch.setattr(
        cli, "run_agent",
        lambda *args: (_ for _ in ()).throw(AssertionError("completed case was rerun")),
    )

    prior = {
        "name": "pkg", "result": "agent_fixed", "completed": True,
        "resume_state": {}, "proved_clean": True,
    }
    monkeypatch.chdir(tmp_path)
    (tmp_path / "report.json").write_text(json.dumps({
        "repos": [{"repo": str(source), "attempts": [prior]}],
    }), encoding="utf-8")
    monkeypatch.setattr(
        sys, "argv", ["cobbsagent_m2.py", "--resume", str(source)],
    )
    monkeypatch.setattr(cli, "discover_repositories", lambda paths: [source])

    class FakeBackend:
        backend_name = "gemini"

        def __init__(
            self, model: str, max_requests: int, request_counter: Any,
        ) -> None:
            self.model = model
            self.requests_today = 0

    monkeypatch.setattr(cli, "GeminiBackend", FakeBackend)
    cli.main()
    saved = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert saved["repos"][0]["attempts"] == [prior]


def test_resume_skips_completed_run_number_only(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    source = tmp_path / "repo"
    source.mkdir()
    (source / "requirements.txt").write_text("pkg==1\n", encoding="utf-8")
    sandbox_root = tmp_path / "sandboxes"
    sandbox_root.mkdir()

    def fake_make_sandbox(original: Path):
        sandbox = sandbox_root / f"sandbox-{len(list(sandbox_root.iterdir()))}"
        work = sandbox / "repo"
        shutil.copytree(original, work)
        return sandbox, work, sandbox / "python"

    test_results = iter([
        (True, "baseline"), (False, "upgrade broke"),
        (True, "cached run verified"), (True, "round verified"),
    ])
    monkeypatch.setattr(cli, "make_sandbox", fake_make_sandbox)
    monkeypatch.setattr(cli, "install", lambda py, work: (True, "installed"))
    monkeypatch.setattr(
        cli, "installed_versions",
        lambda py, work: {"pkg": cli._requirement_version(work, "pkg")},
    )
    monkeypatch.setattr(cli, "run_tests", lambda py, work: next(test_results))
    monkeypatch.setattr(
        cli, "audit_result",
        lambda py, work: (
            ([{
                "name": "pkg", "version": "1", "fix_version": "2",
                "vuln_ids": ["VULN-1"],
            }], True)
            if cli._requirement_version(work, "pkg") == "1"
            else ([], True)
        ),
    )
    agent_runs: list[str] = []

    def fake_run_agent(
        backend: Any, agent_work: Path, py: Path, *args: Any,
    ) -> dict[str, Any]:
        agent_runs.append(agent_work.name)
        return {
            "status": "gave_up", "summary": "second independent attempt",
            "steps_used": 1, "input_tokens": 2, "output_tokens": 1,
        }

    monkeypatch.setattr(cli, "run_agent", fake_run_agent)
    monkeypatch.setattr(cli, "Trace", lambda: object())
    monkeypatch.setattr(cli, "save_diff", lambda *args: {})
    prior = {
        "name": "pkg", "result": "budget_stopped", "completed": False,
        "requested_runs": 2, "steps_used": 2, "input_tokens": 4,
        "output_tokens": 2, "requests_used": 1,
        "runs": [{
            "round": 1, "run": 1, "result": "agent_fixed", "completed": True,
            "steps_used": 2, "input_tokens": 4, "output_tokens": 2,
            "resume_files": {"app.py": "fixed = True\n"},
        }, {
            "round": 1, "run": 2, "result": "budget_stopped", "completed": False,
            "steps_used": 1, "requests_used": 0,
        }],
    }

    report = cli.run_repository(
        source, backend=object(), runs=2, resume_attempts=[prior],
    )
    assert agent_runs == ["agent-round-1-2"]
    attempt = report["attempts"][0]
    assert attempt["result"] == "agent_fixed"
    assert [run["run"] for run in attempt["runs"]] == [1, 2]


def test_run_repository_repeats_fake_agent_and_records_seconds(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "requirements.txt").write_text("pkg==1\n", encoding="utf-8")
    sandbox_root = tmp_path / "sandboxes"
    sandbox_root.mkdir()
    created: list[Path] = []

    def fake_make_sandbox(original: Path):
        sandbox = sandbox_root / f"sandbox-{len(created)}"
        work = sandbox / "repo"
        shutil.copytree(original, work)
        created.append(sandbox)
        return sandbox, work, sandbox / "python"

    monkeypatch.setattr(cli, "make_sandbox", fake_make_sandbox)
    monkeypatch.setattr(cli, "install", lambda py, repo: (True, "installed"))
    monkeypatch.setattr(
        cli, "installed_versions",
        lambda py, repo: {"pkg": cli._requirement_version(repo, "pkg")},
    )
    test_results = iter([
        (True, "baseline"), (False, "upgrade broke"),
        (True, "verified one"), (False, "verification failed"),
        (True, "final verification"),
    ])
    monkeypatch.setattr(cli, "run_tests", lambda py, repo: next(test_results))
    def fake_audit_result(py: Path, repo: Path):
        version = (repo / "requirements.txt").read_text().split("==", 1)[1].strip()
        if version == "1":
            return ([{
                "name": "pkg", "version": "1", "fix_version": "2",
                "vuln_ids": ["VULN-1"],
            }], True)
        return ([], True)

    monkeypatch.setattr(cli, "audit_result", fake_audit_result)
    agent_workdirs: list[Path] = []

    class FakeBackend:
        def __call__(self, *args: Any) -> str:
            raise AssertionError("CLI should use the fake run_agent, not call backend")

    def fake_run_agent(
        backend: Any, agent_work: Path, py: Path, *args: Any,
    ) -> dict[str, Any]:
        agent_workdirs.append(agent_work)
        return {
            "status": "fixed", "summary": "mock fix", "steps_used": 2,
            "input_tokens": 10, "output_tokens": 5,
            "protected_write_attempts": 1,
        }

    monkeypatch.setattr(cli, "run_agent", fake_run_agent)
    monkeypatch.setattr(cli, "Trace", lambda: object())
    monkeypatch.setattr(cli, "save_diff", lambda *args: {})

    report = cli.run_repository(source, FakeBackend(), runs=2)
    attempt = report["attempts"][0]

    assert len(agent_workdirs) == 2
    assert agent_workdirs[0] != agent_workdirs[1]
    assert attempt["result"] == "agent_fixed"
    assert [run["result"] for run in attempt["runs"]] == [
        "agent_fixed", "agent_failed",
    ]
    assert attempt["seconds"] >= 0
    assert attempt["steps_used"] == 4
    assert attempt["input_tokens"] == 20
    assert attempt["output_tokens"] == 10
    assert attempt["protected_write_attempts"] == 2
    assert len(attempt["rounds"]) == 1
    assert attempt["rounds"][0]["steps"] == 4
    assert attempt["stop_reason"] == "clean"
    assert len(created) == 2
