"""Adapters for comparing dependency-advisory data sources."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .audit import audit as _legacy_audit
from .progress import log_phase
from .sandbox import ensure_audit_tools_python
from .versions import _version_key

OSV_QUERYBATCH_URL = "https://api.osv.dev/v1/querybatch"
OSV_TIMEOUT_SECONDS = 20
AUDIT_SUBPROCESS_TIMEOUT_SECONDS = 900
AUDIT_SOCKET_TIMEOUT_SECONDS = 20
_PINNED_REQUIREMENT = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9_.-]*)(?:\[[^\]]+\])?\s*==\s*([^\s;#]+)"
)
_SEVERITIES = {"low", "medium", "high", "critical"}


class AuditSourceError(RuntimeError):
    """Raised when an advisory source fails or returns invalid data."""


def _process(
    command: list[str | Path], cwd: Path, timeout: int, operation: str,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [str(part) for part in command], cwd=cwd, capture_output=True,
            text=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AuditSourceError(f"{operation} timed out after {timeout}s") from exc
    except OSError as exc:
        raise AuditSourceError(
            f"{operation} could not start: {type(exc).__name__}"
        ) from exc


def _ensure_audit_tools_python() -> Path:
    started = time.perf_counter()
    try:
        python, created = ensure_audit_tools_python(sys.executable)
    except RuntimeError as exc:
        raise AuditSourceError(f"Audit-tools setup failed: {exc}") from exc
    if not created:
        log_phase("audit-tools reused", started)
    return python


def _severity(value: Any) -> str:
    if isinstance(value, str) and value.casefold() in _SEVERITIES:
        return value.casefold()
    return "unknown"


def _strings(value: Any, field: str, *, optional: bool = False) -> list[str]:
    if value is None and optional:
        return []
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item for item in value
    ):
        raise AuditSourceError(f"Invalid {field} in advisory response")
    return value


def _record(
    package: str, version: str, advisory_id: str, aliases: list[str],
    fixes: list[str], severity: Any, source: str,
) -> dict[str, Any]:
    return {
        "package": package,
        "version": version,
        "id": advisory_id,
        "aliases": aliases,
        "fix_versions": fixes,
        "severity": _severity(severity),
        "source": source,
    }


def _current_findings(requirements_path: Path) -> list[dict[str, Any]]:
    try:
        findings = _legacy_audit(Path(sys.executable), requirements_path.parent)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        raise AuditSourceError(f"Current audit source failed: {exc}") from exc

    records: list[dict[str, Any]] = []
    for finding in findings:
        if not isinstance(finding, dict):
            raise AuditSourceError("Current audit source returned an invalid finding")
        package = finding.get("name")
        version = finding.get("version")
        if not isinstance(package, str) or not isinstance(version, str):
            raise AuditSourceError("Current audit source returned an incomplete finding")
        ids = _strings(finding.get("vuln_ids"), "vulnerability IDs")
        fix = finding.get("fix_version")
        fixes = [fix] if isinstance(fix, str) and fix else []
        records.extend(
            _record(package, version, advisory_id, [], fixes, None, "current")
            for advisory_id in ids
        )
    return records


def _pip_audit_document(requirements_path: Path) -> dict[str, Any]:
    python = _ensure_audit_tools_python()
    completed = _process(
        [
            python, "-m", "pip_audit", "--requirement", requirements_path,
            "--format", "json", "--desc", "off", "--aliases",
            "--progress-spinner", "off", "--timeout",
            str(AUDIT_SOCKET_TIMEOUT_SECONDS),
        ],
        requirements_path.parent, AUDIT_SUBPROCESS_TIMEOUT_SECONDS,
        "pip-audit",
    )
    if completed.returncode not in {0, 1}:
        raise AuditSourceError(
            f"pip-audit failed with exit code {completed.returncode}: "
            f"{completed.stderr[-2000:]}"
        )
    try:
        data = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise AuditSourceError("pip-audit returned invalid JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("dependencies"), list):
        raise AuditSourceError("pip-audit returned an invalid JSON document")
    return data


def pip_audit_inventory(
    requirements_path: Path,
) -> tuple[list[tuple[str, str]], list[dict[str, Any]]]:
    """Return all resolved package pins and their pip-audit advisories."""
    data = _pip_audit_document(requirements_path)
    dependencies: list[tuple[str, str]] = []
    records: list[dict[str, Any]] = []
    for dependency in data["dependencies"]:
        if not isinstance(dependency, dict):
            raise AuditSourceError("pip-audit returned an invalid dependency")
        package, version = dependency.get("name"), dependency.get("version")
        if not isinstance(package, str) or not isinstance(version, str):
            raise AuditSourceError("pip-audit returned an incomplete dependency")
        dependencies.append((package, version))
        vulnerabilities = dependency.get("vulns", [])
        if not isinstance(vulnerabilities, list):
            raise AuditSourceError("pip-audit returned invalid vulnerability data")
        if not vulnerabilities:
            continue
        for vulnerability in vulnerabilities:
            if not isinstance(vulnerability, dict):
                raise AuditSourceError("pip-audit returned an invalid vulnerability")
            advisory_id = vulnerability.get("id")
            if not isinstance(advisory_id, str) or not advisory_id:
                raise AuditSourceError("pip-audit vulnerability has no ID")
            aliases = _strings(
                vulnerability.get("aliases"), "aliases", optional=True,
            )
            fixes = _strings(
                vulnerability.get("fix_versions"), "fix versions", optional=True,
            )
            records.append(_record(
                package, version, advisory_id, aliases, fixes,
                vulnerability.get("severity"), "pip-audit",
            ))
    return dependencies, records


def _pip_audit_findings(requirements_path: Path) -> list[dict[str, Any]]:
    return pip_audit_inventory(requirements_path)[1]


def _pinned_requirements(requirements_path: Path) -> list[tuple[str, str]]:
    if not requirements_path.is_file():
        raise AuditSourceError(f"Requirements file not found: {requirements_path}")
    pins: list[tuple[str, str]] = []
    for line_number, raw_line in enumerate(
        requirements_path.read_text(encoding="utf-8").splitlines(), start=1,
    ):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        match = _PINNED_REQUIREMENT.match(raw_line)
        if match is None:
            raise AuditSourceError(
                f"OSV source requires exact package==version pins "
                f"(line {line_number})"
            )
        pins.append((match.group(1), match.group(2)))
    if not pins:
        raise AuditSourceError("OSV source found no exact package pins")
    return pins


def _osv_records(
    pins: list[tuple[str, str]], response_data: Any,
) -> list[dict[str, Any]]:
    if not isinstance(response_data, dict) or not isinstance(
        response_data.get("results"), list
    ):
        raise AuditSourceError("OSV returned an invalid querybatch response")
    results = response_data["results"]
    if len(results) != len(pins):
        raise AuditSourceError("OSV querybatch returned an unexpected result count")

    records: list[dict[str, Any]] = []
    for (package, version), result in zip(pins, results):
        if not isinstance(result, dict):
            raise AuditSourceError("OSV returned an invalid package result")
        vulnerabilities = result.get("vulns", [])
        if not isinstance(vulnerabilities, list):
            raise AuditSourceError("OSV returned invalid vulnerability data")
        for vulnerability in vulnerabilities:
            if not isinstance(vulnerability, dict):
                raise AuditSourceError("OSV returned an invalid vulnerability")
            advisory_id = vulnerability.get("id")
            if not isinstance(advisory_id, str) or not advisory_id:
                raise AuditSourceError("OSV vulnerability has no ID")
            aliases = _strings(
                vulnerability.get("aliases"), "OSV aliases", optional=True,
            )
            fixes: list[str] = []
            affected = vulnerability.get("affected", [])
            if not isinstance(affected, list):
                raise AuditSourceError("OSV returned invalid affected-package data")
            for item in affected:
                if not isinstance(item, dict):
                    raise AuditSourceError("OSV returned invalid affected-package data")
                package_data = item.get("package", {})
                if not isinstance(package_data, dict):
                    raise AuditSourceError("OSV returned invalid package identity")
                affected_name = package_data.get("name")
                ecosystem = package_data.get("ecosystem")
                if affected_name and affected_name.casefold() != package.casefold():
                    continue
                if ecosystem and ecosystem != "PyPI":
                    continue
                ranges = item.get("ranges", [])
                if not isinstance(ranges, list):
                    raise AuditSourceError("OSV returned invalid version ranges")
                for version_range in ranges:
                    if not isinstance(version_range, dict):
                        raise AuditSourceError("OSV returned an invalid version range")
                    events = version_range.get("events", [])
                    if not isinstance(events, list):
                        raise AuditSourceError("OSV returned invalid range events")
                    for event in events:
                        if not isinstance(event, dict):
                            raise AuditSourceError("OSV returned an invalid range event")
                        fixed = event.get("fixed")
                        if isinstance(fixed, str) and fixed and fixed not in fixes:
                            fixes.append(fixed)
            records.append(_record(
                package, version, advisory_id, aliases, fixes,
                vulnerability.get("severity"), "osv",
            ))
    return records


def _osv_findings_for_pins(
    dependencies: list[tuple[str, str]],
) -> list[dict[str, Any]]:
    pins = list(dict.fromkeys(dependencies))
    if not pins:
        raise AuditSourceError("OSV source resolved no dependencies")
    payload = {
        "queries": [
            {
                "package": {"name": package, "ecosystem": "PyPI"},
                "version": version,
            }
            for package, version in pins
        ],
    }
    request = urllib.request.Request(
        OSV_QUERYBATCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=OSV_TIMEOUT_SECONDS) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AuditSourceError(f"OSV request failed: {type(exc).__name__}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuditSourceError("OSV returned invalid JSON") from exc
    return _osv_records(pins, response_data)


def _osv_findings(requirements_path: Path) -> list[dict[str, Any]]:
    dependencies, _ = pip_audit_inventory(requirements_path)
    return _osv_findings_for_pins(dependencies)


def audit(requirements_path: Path, source: str) -> list[dict[str, Any]]:
    """Return normalized advisory records from one supported source."""
    requirements_path = Path(requirements_path)
    if requirements_path.name != "requirements.txt":
        raise AuditSourceError("The audit source requires a requirements.txt path")
    if source == "current":
        return _current_findings(requirements_path)
    if source == "pip-audit":
        return _pip_audit_findings(requirements_path)
    if source == "osv":
        return _osv_findings(requirements_path)
    raise ValueError(f"Unsupported audit source: {source}")


def findings_from_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert normalized advisories to the pipeline's package finding shape."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record in records:
        package, version = record.get("package"), record.get("version")
        advisory_id = record.get("id")
        if not all(isinstance(value, str) and value for value in (package, version, advisory_id)):
            raise AuditSourceError("Audit source returned an incomplete advisory record")
        grouped.setdefault((package.casefold(), version), []).append(record)

    findings: list[dict[str, Any]] = []
    for group in grouped.values():
        package = group[0]["package"]
        version = group[0]["version"]
        vuln_ids = list(dict.fromkeys(record["id"] for record in group))
        per_advisory_fixes = [
            min(fixes, key=_version_key)
            for record in group
            if (fixes := record.get("fix_versions"))
        ]
        finding: dict[str, Any] = {
            "name": package,
            "version": version,
            "fix_version": (
                max(per_advisory_fixes, key=_version_key)
                if per_advisory_fixes else None
            ),
            "vuln_ids": vuln_ids,
        }
        unfixable = [
            record["id"] for record in group if not record.get("fix_versions")
        ]
        if unfixable:
            finding["unfixable_vuln_ids"] = list(dict.fromkeys(unfixable))
        severities = {
            record["severity"] for record in group
            if isinstance(record.get("severity"), str)
            and record["severity"] in _SEVERITIES
        }
        if len(severities) == 1 and all(
            isinstance(record.get("severity"), str)
            and record["severity"] in _SEVERITIES
            for record in group
        ):
            finding["severity"] = next(iter(severities))
        findings.append(finding)
    return findings


def compare_records(
    records_by_source: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Group source results into connected components of overlapping aliases."""
    parents: dict[str, str] = {}
    identifiers: dict[str, str] = {}
    components_by_record: list[tuple[str, list[str]]] = []

    def find(identifier: str) -> str:
        parent = parents.setdefault(identifier, identifier)
        if parent != identifier:
            parents[identifier] = find(parent)
        return parents[identifier]

    def union(first: str, second: str) -> None:
        first_root, second_root = find(first), find(second)
        if first_root != second_root:
            parents[second_root] = first_root

    ids_by_source: dict[str, set[str]] = {
        source: set() for source in records_by_source
    }
    for source, records in records_by_source.items():
        for record in records:
            advisory_id = record.get("id")
            aliases = record.get("aliases", [])
            if not isinstance(advisory_id, str) or not advisory_id:
                raise AuditSourceError("Audit source returned an advisory without an ID")
            if not isinstance(aliases, list) or any(
                not isinstance(alias, str) or not alias for alias in aliases
            ):
                raise AuditSourceError("Audit source returned invalid aliases")
            names = list(dict.fromkeys([advisory_id, *aliases]))
            normalized = [name.casefold() for name in names]
            for name, key in zip(names, normalized):
                identifiers.setdefault(key, name)
                ids_by_source[source].add(name)
                find(key)
            for key in normalized[1:]:
                union(normalized[0], key)
            components_by_record.append((source, normalized))

    grouped: dict[str, dict[str, Any]] = {}
    for source, record_ids in components_by_record:
        root = find(record_ids[0])
        component = grouped.setdefault(root, {"ids": set(), "sources": set()})
        component["ids"].update(record_ids)
        component["sources"].add(source)
    only_in_one_source: dict[str, list[list[str]]] = {
        source: [] for source in records_by_source
    }
    groups: list[dict[str, Any]] = []
    for component in grouped.values():
        display_ids = sorted(
            (identifiers[key] for key in component["ids"]),
            key=str.casefold,
        )
        sources = sorted(component["sources"])
        groups.append({"ids": display_ids, "sources": sources})
        if len(sources) == 1:
            only_in_one_source[sources[0]].append(display_ids)
    groups.sort(key=lambda item: [value.casefold() for value in item["ids"]])
    for unique_groups in only_in_one_source.values():
        unique_groups.sort(key=lambda group: [value.casefold() for value in group])
    return {
        "ids_by_source": {
            source: sorted(ids, key=str.casefold)
            for source, ids in ids_by_source.items()
        },
        "only_in_one_source": only_in_one_source,
        "alias_groups": groups,
    }


def compare_source_records(
    requirements_path: Path,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Query supported sources and return their records plus their comparison."""
    current = _current_findings(requirements_path)
    dependencies, pip_audit_records = pip_audit_inventory(requirements_path)
    records = {
        "current": current,
        "pip-audit": pip_audit_records,
        "osv": _osv_findings_for_pins(dependencies),
    }
    return records, compare_records(records)


def compare_sources(requirements_path: Path) -> dict[str, Any]:
    """Query all supported sources and compare their alias-connected advisories."""
    _, comparison = compare_source_records(requirements_path)
    return comparison
