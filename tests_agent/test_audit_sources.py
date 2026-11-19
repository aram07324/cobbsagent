"""Offline tests for audit-source adapters."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import cobbs.audit_sources as audit_sources
import cobbs.m2_cli as m2_cli
import cobbs.m2_reporting as reporting
import cobbsagent_m2


def _requirements(tmp_path: Path, text: str = "PyJWT==1.7.1\n") -> Path:
    path = tmp_path / "requirements.txt"
    path.write_text(text, encoding="utf-8")
    return path


def test_current_source_wraps_existing_audit_function(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    requirements = _requirements(tmp_path)
    monkeypatch.setattr(
        audit_sources, "_legacy_audit",
        lambda py, work: [{
            "name": "PyJWT", "version": "1.7.1", "fix_version": "2.4.0",
            "vuln_ids": ["PYSEC-2022-203"],
        }],
    )

    records = audit_sources.audit(requirements, "current")

    assert records == [{
        "package": "PyJWT", "version": "1.7.1", "id": "PYSEC-2022-203",
        "aliases": [], "fix_versions": ["2.4.0"], "severity": "unknown",
        "source": "current",
    }]


def test_pip_audit_source_parses_aliases_and_fixes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    requirements = _requirements(tmp_path)
    payload = {
        "dependencies": [{
            "name": "PyJWT", "version": "1.7.1", "vulns": [{
                "id": "PYSEC-2022-203", "aliases": ["CVE-2022-29217"],
                "fix_versions": ["2.4.0"],
            }],
        }],
    }
    calls: list[tuple[list[str | Path], Path, int, str]] = []
    monkeypatch.setattr(audit_sources, "_ensure_audit_tools_python", lambda: Path("audit-python"))

    def fake_process(
        command: list[str | Path], cwd: Path, timeout: int, operation: str,
    ) -> subprocess.CompletedProcess[str]:
        calls.append((command, cwd, timeout, operation))
        return subprocess.CompletedProcess(command, 1, json.dumps(payload), "")

    monkeypatch.setattr(audit_sources, "_process", fake_process)

    records = audit_sources.audit(requirements, "pip-audit")

    assert records[0]["id"] == "PYSEC-2022-203"
    assert records[0]["aliases"] == ["CVE-2022-29217"]
    assert records[0]["fix_versions"] == ["2.4.0"]
    assert records[0]["severity"] == "unknown"
    assert "--aliases" in calls[0][0]
    assert "--timeout" in calls[0][0]
    assert calls[0][2] == audit_sources.AUDIT_SUBPROCESS_TIMEOUT_SECONDS


def test_pip_audit_inventory_includes_unaffected_resolved_dependencies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    requirements = _requirements(tmp_path)
    payload = {
        "dependencies": [
            {
                "name": "PyJWT", "version": "1.7.1", "vulns": [{
                    "id": "PYSEC-2022-203", "fix_versions": ["2.4.0"],
                }],
            },
            {"name": "MarkupSafe", "version": "2.0.1", "vulns": []},
        ],
    }
    monkeypatch.setattr(
        audit_sources, "_ensure_audit_tools_python", lambda: Path("audit-python"),
    )
    monkeypatch.setattr(
        audit_sources, "_process",
        lambda command, cwd, timeout, operation: subprocess.CompletedProcess(
            command, 1, json.dumps(payload), "",
        ),
    )

    dependencies, records = audit_sources.pip_audit_inventory(requirements)

    assert dependencies == [("PyJWT", "1.7.1"), ("MarkupSafe", "2.0.1")]
    assert [record["id"] for record in records] == ["PYSEC-2022-203"]


def test_osv_source_posts_querybatch_and_extracts_fixed_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    requirements = _requirements(tmp_path)
    response_data: dict[str, Any] = {
        "results": [
            {
                "vulns": [{
                    "id": "GHSA-3545-7c5x-4rhq",
                    "aliases": ["CVE-2022-29217"],
                    "affected": [{
                        "package": {"name": "PyJWT", "ecosystem": "PyPI"},
                        "ranges": [{
                            "type": "ECOSYSTEM",
                            "events": [{"introduced": "0"}, {"fixed": "2.4.0"}],
                        }],
                    }],
                }],
            },
            {"vulns": []},
        ],
    }
    captured: dict[str, Any] = {}
    monkeypatch.setattr(
        audit_sources, "pip_audit_inventory",
        lambda path: ([("PyJWT", "1.7.1"), ("MarkupSafe", "2.0.1")], []),
    )

    class FakeResponse:
        def __enter__(self) -> "FakeResponse":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps(response_data).encode("utf-8")

    def fake_urlopen(request: Any, timeout: int) -> FakeResponse:
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(audit_sources.urllib.request, "urlopen", fake_urlopen)

    records = audit_sources.audit(requirements, "osv")

    payload = json.loads(captured["request"].data.decode("utf-8"))
    assert payload["queries"] == [
        {"package": {"name": "PyJWT", "ecosystem": "PyPI"}, "version": "1.7.1"},
        {"package": {"name": "MarkupSafe", "ecosystem": "PyPI"}, "version": "2.0.1"},
    ]
    assert captured["timeout"] == 20
    assert records[0]["aliases"] == ["CVE-2022-29217"]
    assert records[0]["fix_versions"] == ["2.4.0"]
    assert records[0]["severity"] == "unknown"


def test_invalid_source_responses_raise_instead_of_returning_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    requirements = _requirements(tmp_path)
    monkeypatch.setattr(audit_sources, "_ensure_audit_tools_python", lambda: Path("audit-python"))
    monkeypatch.setattr(
        audit_sources, "_process",
        lambda command, cwd, timeout, operation: subprocess.CompletedProcess(
            command, 0, "not json", "",
        ),
    )

    with pytest.raises(audit_sources.AuditSourceError, match="invalid JSON"):
        audit_sources.audit(requirements, "pip-audit")

    with pytest.raises(ValueError, match="Unsupported audit source"):
        audit_sources.audit(requirements, "compare")


def test_osv_uses_resolved_dependencies_and_rejects_incomplete_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    requirements = _requirements(tmp_path, "PyJWT>=1.7.1\n")
    dependencies = [("PyJWT", "1.7.1"), ("MarkupSafe", "2.0.1")]
    monkeypatch.setattr(
        audit_sources, "pip_audit_inventory",
        lambda path: (dependencies, []),
    )

    class FakeResponse:
        def __enter__(self) -> "FakeResponse":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps({"results": [{"vulns": []}, {"vulns": []}]}).encode()

    captured: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: int) -> FakeResponse:
        captured["request"] = request
        return FakeResponse()

    monkeypatch.setattr(audit_sources.urllib.request, "urlopen", fake_urlopen)

    assert audit_sources.audit(requirements, "osv") == []
    assert [
        (query["package"]["name"], query["version"])
        for query in json.loads(captured["request"].data)["queries"]
    ] == dependencies

    with pytest.raises(audit_sources.AuditSourceError, match="unexpected result count"):
        audit_sources._osv_records([("PyJWT", "1.7.1")], {"results": []})


def test_alias_comparison_uses_connected_components_and_lists_unique_sources() -> None:
    compared = audit_sources.compare_records({
        "current": [{
            "id": "PYSEC-2022-203", "aliases": ["GHSA-3545-7c5x-4rhq"],
        }],
        "pip-audit": [{
            "id": "GHSA-3545-7c5x-4rhq", "aliases": ["CVE-2022-29217"],
        }],
        "osv": [
            {"id": "CVE-2022-29217", "aliases": []},
            {"id": "OSV-ONLY", "aliases": []},
        ],
    })

    assert compared["ids_by_source"] == {
        "current": ["GHSA-3545-7c5x-4rhq", "PYSEC-2022-203"],
        "pip-audit": ["CVE-2022-29217", "GHSA-3545-7c5x-4rhq"],
        "osv": ["CVE-2022-29217", "OSV-ONLY"],
    }
    assert compared["only_in_one_source"] == {
        "current": [],
        "pip-audit": [],
        "osv": [["OSV-ONLY"]],
    }
    assert {
        tuple(group["sources"]) for group in compared["alias_groups"]
    } == {("current", "osv", "pip-audit"), ("osv",)}


def test_normalized_records_preserve_pipeline_fix_selection() -> None:
    findings = audit_sources.findings_from_records([
        {
            "package": "PyJWT", "version": "1.7.1", "id": "VULN-A",
            "fix_versions": ["2.0", "1.9"], "severity": "unknown",
        },
        {
            "package": "PyJWT", "version": "1.7.1", "id": "VULN-B",
            "fix_versions": ["2.2", "2.1"], "severity": "unknown",
        },
        {
            "package": "PyJWT", "version": "1.7.1", "id": "VULN-C",
            "fix_versions": [], "severity": "unknown",
        },
    ])

    assert findings == [{
        "name": "PyJWT",
        "version": "1.7.1",
        "fix_version": "2.1",
        "vuln_ids": ["VULN-A", "VULN-B", "VULN-C"],
        "unfixable_vuln_ids": ["VULN-C"],
    }]


def test_pipeline_can_select_an_alternate_audit_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    requirements = _requirements(tmp_path)
    records = [{
        "package": "PyJWT", "version": "1.7.1", "id": "OSV-ID",
        "aliases": [], "fix_versions": ["2.4.0"], "severity": "unknown",
        "source": "osv",
    }]
    monkeypatch.setattr(audit_sources, "audit", lambda path, source: records)
    monkeypatch.setattr(
        cobbsagent_m2._pipeline,
        "run_repository",
        lambda *args: cobbsagent_m2._pipeline.audit_result(
            Path("fake-python"), requirements.parent,
        ),
    )

    findings, succeeded = cobbsagent_m2.run_repository(
        tmp_path, backend=object(), audit_source="osv",
    )

    assert succeeded
    assert findings == [{
        "name": "PyJWT", "version": "1.7.1", "fix_version": "2.4.0",
        "vuln_ids": ["OSV-ID"],
    }]


def test_dry_run_compare_supports_json_and_keeps_source_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    requirements = _requirements(repo)
    comparison = {
        "ids_by_source": {
            "current": ["PYSEC-2022-203"],
            "pip-audit": ["CVE-2022-29217"],
            "osv": ["GHSA-3545-7c5x-4rhq"],
        },
        "only_in_one_source": {
            "current": [["PYSEC-2022-203"]],
            "pip-audit": [["CVE-2022-29217"]],
            "osv": [["GHSA-3545-7c5x-4rhq"]],
        },
        "alias_groups": [],
    }
    plan = {
        "repo": str(repo), "audit_source": "compare",
        "findings": [{
            "name": "PyJWT", "version": "1.7.1", "fix_version": "2.4.0",
            "vuln_ids": ["PYSEC-2022-203"],
        }],
        "planned": [], "diff": "", "audit_comparison": comparison,
    }
    monkeypatch.setattr(m2_cli, "discover_repositories", lambda paths: [repo])
    monkeypatch.setattr(
        m2_cli, "plan_repository",
        lambda path, source: plan if source == "compare" else None,
    )
    output = tmp_path / "report.json"

    result = m2_cli.main([
        "--dry-run", "--audit-source", "compare", "--format", "json",
        "--output", str(output), str(repo),
    ])

    document = json.loads(output.read_text(encoding="utf-8"))
    page = output.with_suffix(".html").read_text(encoding="utf-8")
    stdout = capsys.readouterr().out
    assert result == 1
    assert document["audit_source"] == "compare"
    assert document["audit_comparison"][0]["ids_by_source"] == comparison["ids_by_source"]
    assert document["cases"][0]["audit_source"] == "compare"
    assert document["cases"][0]["audit_comparison"] == comparison
    assert "current: PYSEC-2022-203" in stdout
    assert "Advisories found by only one source:" in stdout
    assert "Audit-source comparison" in page
    assert requirements.read_text(encoding="utf-8") == "PyJWT==1.7.1\n"


def test_old_reports_mark_audit_source_fields_not_recorded() -> None:
    document = reporting.build_json_report({
        "repos": [{
            "repo": "old-repo",
            "attempts": [{"name": "PyJWT", "result": "agent_failed"}],
        }],
    })

    assert document["audit_source"] == "not recorded"
    assert document["audit_comparison"] == "not recorded"
    assert document["cases"][0]["audit_source"] == "not recorded"
    assert document["cases"][0]["audit_comparison"] == "not recorded"
    page = reporting.render_html_report(document)
    assert page.count("not recorded") >= 2
