"""Compare audit sources for pinned eval requirements without running cases."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
import platform
import sys
import urllib.error
import urllib.request
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cobbs.audit_sources import (
    AUDIT_SOCKET_TIMEOUT_SECONDS,
    OSV_QUERYBATCH_URL,
    OSV_TIMEOUT_SECONDS,
    AuditSourceError,
    _osv_records,
    _pinned_requirements,
    _process,
    compare_records,
    audit,
    pip_audit_inventory,
)


def _requirements_key(path: Path) -> tuple[tuple[str, str], ...]:
    return tuple(
        (name.casefold(), version)
        for name, version in _pinned_requirements(path)
    )


def _osv_batch(
    pins: list[tuple[str, str]],
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    request = urllib.request.Request(
        OSV_QUERYBATCH_URL,
        data=json.dumps({
            "queries": [
                {
                    "package": {"name": package, "ecosystem": "PyPI"},
                    "version": version,
                }
                for package, version in pins
            ],
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=OSV_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AuditSourceError(f"OSV request failed: {type(exc).__name__}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuditSourceError("OSV returned invalid JSON") from exc
    records = _osv_records(pins, data)
    grouped = {(package.casefold(), version): [] for package, version in pins}
    for record in records:
        grouped[(record["package"].casefold(), record["version"])].append(record)
    return grouped


def _audit_tool_version() -> str:
    from cobbs.audit_sources import _ensure_audit_tools_python

    python = _ensure_audit_tools_python()
    result = _process(
        [python, "-m", "pip_audit", "--version"],
        python.parent, 30, "pip-audit version check",
    )
    if result.returncode != 0:
        raise AuditSourceError("Could not verify the isolated pip-audit version")
    return result.stdout.strip()


def _query_source(
    source: str, requirements_path: Path,
) -> dict[str, Any]:
    try:
        if source == "pip-audit":
            dependencies, records = pip_audit_inventory(requirements_path)
            return {
                "status": "verified",
                "records": records,
                "dependencies": dependencies,
            }
        return {"status": "verified", "records": audit(requirements_path, source)}
    except (AuditSourceError, OSError, ValueError) as exc:
        return {"status": "unverified", "error": f"{type(exc).__name__}: {exc}"}


def compare_eval(eval_dir: Path) -> dict[str, Any]:
    """Audit each distinct pin set, reusing identical requirements per case."""
    requirements_by_key: dict[tuple[tuple[str, str], ...], Path] = {}
    cases_by_key: dict[tuple[tuple[str, str], ...], list[str]] = {}
    case_requirements: dict[str, str] = {}
    for case_dir in sorted(path for path in eval_dir.iterdir() if path.is_dir()):
        requirements_path = case_dir / "requirements.txt"
        if not requirements_path.is_file():
            continue
        key = _requirements_key(requirements_path)
        requirements_by_key.setdefault(key, requirements_path)
        cases_by_key.setdefault(key, []).append(case_dir.name)
        case_requirements[case_dir.name] = requirements_path.read_text(
            encoding="utf-8",
        )

    source_by_key: dict[
        tuple[tuple[str, str], ...], dict[str, dict[str, Any]]
    ] = {key: {} for key in requirements_by_key}
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {
            executor.submit(_query_source, source, requirements_path): (key, source)
            for key, requirements_path in requirements_by_key.items()
            for source in ("current", "pip-audit")
        }
        for future in as_completed(futures):
            key, source = futures[future]
            result = future.result()
            source_by_key[key][source] = result
            labels = ", ".join(cases_by_key[key])
            if result["status"] == "verified":
                ids = sorted({
                    identifier
                    for record in result["records"]
                    for identifier in [record["id"], *record["aliases"]]
                })
                details = ", ".join(ids) if ids else "(none)"
                print(
                    f"Verified {source} for {labels}: {details}",
                    flush=True,
                )
            else:
                print(f"Unverified {source} for {labels}", flush=True)

    unique_pins: dict[tuple[str, str], tuple[str, str]] = {}
    for key in requirements_by_key:
        pip_result = source_by_key[key].get("pip-audit", {})
        for original_name, version in pip_result.get("dependencies", []):
            unique_pins.setdefault(
                (original_name.casefold(), version), (original_name, version),
            )
    pins = list(unique_pins.values())
    osv_results: dict[tuple[str, str], list[dict[str, Any]]] = {}
    osv_error: str | None = None
    print(
        "Querying OSV once for "
        f"{len(pins)} distinct pip-audit-resolved package/version pins",
        flush=True,
    )
    try:
        if any(
            source_by_key[key].get("pip-audit", {}).get("status") != "verified"
            for key in requirements_by_key
        ):
            raise AuditSourceError(
                "OSV dependency inventory is incomplete because pip-audit resolution failed"
            )
        osv_results = _osv_batch(pins)
    except (AuditSourceError, OSError, ValueError) as exc:
        osv_error = f"{type(exc).__name__}: {exc}"

    cases: list[dict[str, Any]] = []
    for key, case_names in cases_by_key.items():
        by_source = source_by_key[key]
        osv_records: list[dict[str, Any]] = []
        dependencies = by_source.get("pip-audit", {}).get("dependencies", [])
        for package, version in dependencies:
            osv_records.extend(osv_results.get((package.casefold(), version), []))
        by_source["osv"] = (
            {"status": "unverified", "error": osv_error}
            if osv_error else {"status": "verified", "records": osv_records}
        )
        comparison = (
            compare_records({
                source: result["records"]
                for source, result in by_source.items()
                if result["status"] == "verified"
            })
            if all(result["status"] == "verified" for result in by_source.values())
            else None
        )
        for case_name in case_names:
            cases.append({
                "case": case_name,
                "requirements": case_requirements[case_name].strip(),
                "sources": by_source,
                "comparison": comparison,
                "comparison_status": (
                    "verified" if comparison is not None else "unverified"
                ),
            })

    tool_version = importlib.metadata.version("pip-audit")
    isolated_version = _audit_tool_version()
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "pip_audit_current": tool_version,
        "pip_audit_isolated": isolated_version,
        "osv_timeout_seconds": OSV_TIMEOUT_SECONDS,
        "pip_audit_socket_timeout_seconds": AUDIT_SOCKET_TIMEOUT_SECONDS,
        "distinct_requirement_sets": len(requirements_by_key),
        "distinct_dependency_pins": len(pins),
        "osv_resolution_source": "pip-audit resolved dependency inventory",
        "cases": cases,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eval-dir", type=Path, default=Path("eval"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = compare_eval(args.eval_dir.resolve())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    except (AuditSourceError, OSError, ValueError) as exc:
        print(f"Comparison failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(f"Comparison data written to {args.output.resolve()}")
    print(
        f"Cases: {len(report['cases'])}; distinct pin sets: "
        f"{report['distinct_requirement_sets']}"
    )
    return 0 if all(
        case["comparison_status"] == "verified" for case in report["cases"]
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
