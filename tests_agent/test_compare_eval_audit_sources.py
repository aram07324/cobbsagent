from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from scripts import compare_eval_audit_sources as comparison


def test_compare_eval_uses_resolved_dependencies_for_osv_and_normalizes_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    eval_dir = tmp_path / "eval"
    case_dir = eval_dir / "transitive-case"
    case_dir.mkdir(parents=True)
    (case_dir / "requirements.txt").write_text(
        "TopLevel==1.0\n", encoding="utf-8",
    )
    dependencies = [("PyJWT", "1.7.1"), ("MarkupSafe", "2.0.1")]
    advisory = {
        "package": "PyJWT",
        "version": "1.7.1",
        "id": "PYSEC-2022-203",
        "aliases": ["CVE-2022-29217"],
        "fix_versions": ["2.4.0"],
        "severity": "unknown",
        "source": "pip-audit",
    }
    osv_advisory = {**advisory, "source": "osv"}
    calls: list[list[tuple[str, str]]] = []

    def fake_query_source(
        source: str, _requirements_path: Path,
    ) -> dict[str, Any]:
        assert _requirements_path.name == "requirements.txt"
        if source == "pip-audit":
            return {
                "status": "verified",
                "records": [advisory],
                "dependencies": dependencies,
            }
        return {
            "status": "verified",
            "records": [{**advisory, "source": "current"}],
        }

    def fake_osv_batch(
        pins: list[tuple[str, str]],
    ) -> dict[tuple[str, str], list[dict[str, Any]]]:
        calls.append(pins)
        return {
            ("pyjwt", "1.7.1"): [osv_advisory],
            ("markupsafe", "2.0.1"): [],
        }

    def fake_metadata_version(name: str) -> str:
        assert name == "pip-audit"
        return "2.10.1"

    monkeypatch.setattr(comparison, "_query_source", fake_query_source)
    monkeypatch.setattr(comparison, "_osv_batch", fake_osv_batch)
    monkeypatch.setattr(comparison, "_audit_tool_version", lambda: "pip-audit 2.10.1")
    monkeypatch.setattr(
        comparison.importlib.metadata, "version", fake_metadata_version,
    )

    report = comparison.compare_eval(eval_dir)

    case = report["cases"][0]
    assert calls == [dependencies]
    assert case["sources"]["osv"]["records"] == [osv_advisory]
    assert case["comparison_status"] == "verified"
    assert report["osv_resolution_source"] == "pip-audit resolved dependency inventory"
