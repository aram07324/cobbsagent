from __future__ import annotations

from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

import cobbs.audit_sources as audit_sources
import cobbs.m2_cli as m2_cli


FIXTURE_PATH = (
    Path(__file__).parent
    / "fixtures"
    / "audit_sources"
    / "normalized_e4_certifi_safe.json"
)


def _e4_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_normalized_e4_fixture_parses_and_preserves_alias_comparison() -> None:
    fixture = _e4_fixture()
    records_by_source = {
        source: result["records"]
        for source, result in fixture["sources"].items()
    }

    assert fixture["provenance"]["raw_vendor_response_bodies_included"] is False
    assert fixture["requirements"] == "certifi==2022.12.7"
    assert set(records_by_source) == {"current", "pip-audit", "osv"}
    assert all(
        result["status"] == "verified"
        for result in fixture["sources"].values()
    )
    for source_records in records_by_source.values():
        findings = audit_sources.findings_from_records(source_records)
        assert len(findings) == 1
        assert findings[0]["name"] == "certifi"
        assert findings[0]["version"] == "2022.12.7"

    assert audit_sources.compare_records(records_by_source) == fixture["comparison"]


def test_process_timeout_is_reported_as_an_audit_source_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def timeout(*args: Any, **kwargs: Any) -> None:
        raise subprocess.TimeoutExpired("pip-audit", 1)

    monkeypatch.setattr(audit_sources.subprocess, "run", timeout)

    with pytest.raises(audit_sources.AuditSourceError, match="timed out after 1s"):
        audit_sources._process(["pip-audit"], tmp_path, 1, "pip-audit")


def test_osv_timeout_is_reported_instead_of_returning_empty_findings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        audit_sources, "pip_audit_inventory",
        lambda path: ([("certifi", "2022.12.7")], []),
    )

    def timeout(request: Any, timeout: int) -> None:
        raise TimeoutError()

    monkeypatch.setattr(audit_sources.urllib.request, "urlopen", timeout)

    with pytest.raises(
        audit_sources.AuditSourceError,
        match="OSV request failed: TimeoutError",
    ):
        audit_sources._osv_findings(Path("requirements.txt"))


def test_cli_defaults_to_text_and_current_audit_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    (repository / "requirements.txt").write_text(
        "certifi==2022.12.7\n", encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        m2_cli, "discover_repositories", lambda paths: [repository],
    )
    monkeypatch.setattr(
        m2_cli, "parse_backends", lambda backends: [("ollama", "fake")],
    )
    monkeypatch.setattr(
        m2_cli, "create_backend_chain",
        lambda *args, **kwargs: object(),
    )
    monkeypatch.setattr(
        m2_cli, "configured_test_sandbox",
        lambda *args, **kwargs: nullcontext(),
    )
    monkeypatch.setattr(m2_cli, "_backend_requests_today", lambda backend: 0)
    captured: dict[str, Any] = {}

    def run_repository(*args: Any, **kwargs: Any) -> dict[str, Any]:
        captured["run_kwargs"] = kwargs
        return {"repo": str(repository), "baseline": None, "attempts": []}

    monkeypatch.setattr(m2_cli, "run_repository", run_repository)
    monkeypatch.setattr(
        m2_cli, "save_report",
        lambda report: captured.update(report=report, text_report=True),
    )
    monkeypatch.setattr(
        m2_cli, "save_results_markdown",
        lambda *args: captured.update(markdown_report=True),
    )
    monkeypatch.setattr(
        m2_cli, "save_html_report",
        lambda report, path: captured.update(html_path=path),
    )
    monkeypatch.setattr(m2_cli, "report_exit_code", lambda *args: 0)

    assert m2_cli.main([str(repository)]) == 0
    assert "audit_source" not in captured["run_kwargs"]
    assert captured["report"]["audit_source"] == "current"
    assert captured["text_report"] is True
    assert captured["markdown_report"] is True
    assert captured["html_path"] == Path("report.html")


def test_real_pip_audit_certifi_fixture_parses_without_personal_paths() -> None:
    path = Path(__file__).parent / "fixtures" / "audit_sources" / (
        "real_pip_audit_certifi.json"
    )
    text = path.read_text(encoding="utf-8")
    assert "C:\\Users\\" not in text
    assert "/home/" not in text

    data = json.loads(text)
    dependencies = data["dependencies"]
    assert len(dependencies) == 1
    dependency = dependencies[0]
    assert (dependency["name"], dependency["version"]) == ("certifi", "2022.12.7")
    assert {
        vulnerability["id"] for vulnerability in dependency["vulns"]
    } == {"PYSEC-2023-135", "PYSEC-2024-230", "PYSEC-2026-4320"}


def test_real_osv_querybatch_certifi_fixture_parses_offline() -> None:
    path = Path(__file__).parent / "fixtures" / "audit_sources" / (
        "real_osv_querybatch_certifi.json"
    )
    text = path.read_text(encoding="utf-8")
    assert "C:\\Users\\" not in text
    assert "/home/" not in text

    records = audit_sources._osv_records(
        [("certifi", "2022.12.7")], json.loads(text),
    )
    assert {
        record["id"] for record in records
    } == {
        "GHSA-248v-346w-9cwc",
        "GHSA-6q48-6c7w-9gw2",
        "GHSA-xqr8-7jwr-rhp7",
        "PYSEC-2023-135",
        "PYSEC-2024-230",
        "PYSEC-2026-4320",
    }


def test_real_osv_record_page_fixture_parses_offline() -> None:
    path = Path(__file__).parent / "fixtures" / "audit_sources" / (
        "real_osv_records_certifi.json"
    )
    text = path.read_text(encoding="utf-8")
    assert "C:\\Users\\" not in text
    assert "/home/" not in text

    responses = json.loads(text)["responses"]
    assert len(responses) == 6
    assert all(
        response["http_status"] == 200
        and response["requested_id"] == response["record"]["id"]
        for response in responses
    )
