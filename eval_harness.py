#!/usr/bin/env python3
"""
Eval harness (no AI, free). Runs the deterministic pipeline from cobbsagent.py
over every repo in an evaluation directory and compares outcomes with
expected.json.

Run:  python eval_harness.py --help
"""
import argparse
from datetime import datetime, timezone
import json
import shutil
import time
from pathlib import Path

import cobbsagent as m1

def eval_repo(repo: Path) -> list:
    tmp, work, py = m1.make_sandbox(repo.resolve())
    try:
        ok, _ = m1.install(py, work)
        if not ok:
            return [{"name": "*", "result": "baseline_install_failed"}]
        ok, _ = m1.run_tests(py, work)
        if not ok:
            return [{"name": "*", "result": "baseline_tests_failed"}]
        findings, audit_succeeded = m1.audit_result(py, work)
        if not audit_succeeded:
            return [{"name": "*", "result": "audit_failed"}]
        req = work / "requirements.txt"
        original = req.read_text()
        results = []
        for f in findings:
            r = dict(f)
            if not f["fix_version"]:
                r["result"] = "no_fix_available"
            elif not m1.bump_requirement(work, f["name"], f["fix_version"]):
                r["result"] = "transitive_dependency_skipped"
            else:
                ok, _ = m1.install(py, work)
                if not ok:
                    r["result"] = "install_failed"
                else:
                    ok, _ = m1.run_tests(py, work)
                    r["result"] = "safe_upgrade" if ok else "tests_broke"
            req.write_text(original)  # reset for the next finding
            results.append(r)
        return results
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _write_output(path: Path, content: str, force: bool) -> None:
    if force:
        path.write_text(content, encoding="utf-8")
        return
    with path.open("x", encoding="utf-8", newline="\n") as output_file:
        output_file.write(content)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--eval-dir", type=Path, default=Path("eval"),
        help="directory containing case subdirectories and expected.json (default: eval)",
    )
    parser.add_argument(
        "--output", type=Path,
        help="Markdown output path (default: a new timestamped results file)",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="allow overwriting the selected output file",
    )
    args = parser.parse_args(argv)

    root = args.eval_dir.resolve()
    output = (
        args.output.resolve() if args.output else Path(
            f"results_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.md"
        ).resolve()
    )
    if output.exists() and not args.force:
        parser.error(f"refusing to overwrite {output}; pass --force to replace it")
    if not output.parent.is_dir():
        parser.error(f"output directory does not exist: {output.parent}")
    expected_path = root / "expected.json"
    if not root.is_dir():
        parser.error(f"evaluation directory does not exist: {root}")
    if not expected_path.is_file():
        parser.error(f"expected.json does not exist in evaluation directory: {root}")

    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    rows, matched = [], 0
    category_counts = {}
    for name, meta in expected.items():
        t0 = time.time()
        results = eval_repo(root / name)
        got = next((r["result"] for r in results if r["name"].lower() == meta["package"]),
                   results[0]["result"] if results and results[0]["name"] == "*" else "not_flagged")
        ok = got == meta["expected"]
        matched += ok
        category = meta.get("category", "uncategorized")
        category_counts[category] = category_counts.get(category, 0) + 1
        rows.append((
            name, meta["package"], category, meta["expected"], got,
            round(time.time() - t0, 1), ok,
        ))
        print(f"{name}: expected {meta['expected']}, got {got} {'OK' if ok else 'MISMATCH'}")

    lines = [
        "| case | package | category | expected | got | seconds | match |",
        "|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {name} | {package} | {category} | {wanted} | {got} | {seconds} | "
        f"{'yes' if ok else 'NO'} |"
        for name, package, category, wanted, got, seconds, ok in rows
    ]
    lines.append(f"\n{matched}/{len(rows)} cases behaved as expected.")
    content = "\n".join(lines)
    try:
        _write_output(output, content, args.force)
    except FileExistsError:
        parser.error(f"refusing to overwrite {output}; pass --force to replace it")
    print("\n".join(lines))
    print(f"\nResults written to {output}")
    for category, count in sorted(category_counts.items()):
        print(f"{category}: {count} case(s)")


if __name__ == "__main__":
    main()
