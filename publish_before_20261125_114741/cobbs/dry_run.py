"""Non-agent dependency planning for dry-run command-line modes."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from .audit_sources import (
    audit as audit_from_source, compare_source_records, findings_from_records,
)
from .audit import audit_result
from .m2_diff import _unified_text_diff
from .sandbox import install, make_sandbox
from .versions import bump_requirement


def plan_repository(
    repository: Path, audit_source: str = "current",
) -> dict[str, Any]:
    """Audit a temporary copy and return proposed direct requirement changes."""
    original = repository.resolve()
    if audit_source != "current":
        comparison = None
        if audit_source == "compare":
            records_by_source, comparison = compare_source_records(
                original / "requirements.txt",
            )
            findings = findings_from_records(records_by_source["current"])
        elif audit_source in {"pip-audit", "osv"}:
            findings = findings_from_records(audit_from_source(
                original / "requirements.txt", audit_source,
            ))
        else:
            raise ValueError(f"Unsupported audit source: {audit_source}")

        with tempfile.TemporaryDirectory(prefix="cobbsagent_dry_run_") as name:
            work = Path(name)
            shutil.copy2(original / "requirements.txt", work / "requirements.txt")
            planned = _plan_findings(findings, work)
            plan = {
                "repo": str(original),
                "audit_source": audit_source,
                "findings": findings,
                "planned": planned,
                "diff": _unified_text_diff(original, work, requirements_only=True),
            }
        if comparison is not None:
            plan["audit_comparison"] = comparison
        return plan

    tmp, work, py = make_sandbox(original)
    try:
        installed, install_log = install(py, work)
        if not installed:
            raise RuntimeError(f"Temporary dependency install failed: {install_log}")
        findings, audit_succeeded = audit_result(py, work)
        if not audit_succeeded:
            raise RuntimeError("Dependency audit failed or returned invalid JSON.")

        return {
            "repo": str(original),
            "audit_source": "current",
            "findings": findings,
            "planned": _plan_findings(findings, work),
            "diff": _unified_text_diff(original, work, requirements_only=True),
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _plan_findings(
    findings: list[dict[str, Any]], work: Path,
) -> list[dict[str, Any]]:
    planned: list[dict[str, Any]] = []
    for finding in findings:
        item = dict(finding)
        target = item.get("fix_version")
        item["requirement_changed"] = bool(
            target and bump_requirement(work, item["name"], target)
        )
        planned.append(item)
    return planned


def print_plan(plan: dict[str, Any]) -> None:
    """Print a deterministic plan and explicitly list actions not performed."""
    print("DRY RUN - nothing was changed")
    print(f"Repository: {plan['repo']}")
    print(f"Audit source: {plan.get('audit_source', 'current')}")
    print(f"Found {len(plan['findings'])} vulnerable package(s).")
    for item in plan["planned"]:
        target = item.get("fix_version") or "no fixed version reported"
        detail = (
            "requirements.txt can be updated"
            if item.get("requirement_changed")
            else "no direct requirements.txt update planned"
        )
        print(f"  {item['name']} {item['version']} -> {target}: {detail}")
    comparison = plan.get("audit_comparison")
    if isinstance(comparison, dict):
        print("Advisory IDs by source:")
        for source, ids in comparison.get("ids_by_source", {}).items():
            print(f"  {source}: {', '.join(ids) if ids else '(none)'}")
        print("Advisories found by only one source:")
        for source, groups in comparison.get("only_in_one_source", {}).items():
            formatted = [" + ".join(group) for group in groups]
            print(f"  {source}: {', '.join(formatted) if formatted else '(none)'}")
    print("Planned requirements.txt change:")
    print(plan["diff"] or "(no direct requirement changes)")
    print("Skipped actions:")
    print("  model/provider calls, patch generation/application, tests, git, push, PR creation")
    if plan.get("audit_source") == "current":
        print("Temporary dependency install and audit may use network; the project copy is temporary.")
    elif plan.get("audit_source") == "osv":
        print("OSV query uses the pinned requirements file; no project dependencies are installed.")
    else:
        print("Advisory lookup may use network; no project dependencies are installed.")
