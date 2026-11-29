"""Small offline harness that records a markdown summary without calling Gemini."""

from __future__ import annotations

import json
from pathlib import Path

from cobbsagent_m2 import discover_repositories, run_repository

ROOT = Path(__file__).resolve().parent
EVAL = ROOT / "eval"


class FakeBackend:
    """Mock backend used when no Gemini key is available."""

    last_usage = {"input_tokens": 1000, "output_tokens": 500}

    def __call__(self, system: str, messages: list[dict[str, str]]) -> str:
        return json.dumps({
            "tool": "finish",
            "args": {"status": "gave_up", "summary": "mock harness run"},
        })


def main() -> None:
    if not EVAL.exists():
        raise FileNotFoundError("Run python make_eval_repos.py first.")
    repos = discover_repositories([EVAL])
    rows = []
    for repo in repos:
        report = run_repository(repo, FakeBackend())
        attempts = report.get("attempts", [])
        rows.append(
            {
                "repo": repo.name,
                "baseline": report.get("baseline", {}).get("tests_passed", False),
                "findings": len(attempts),
                "agent": "mock",
                "notes": report.get("error", "dry-run"),
            }
        )
    lines = [
        "| Repo | Baseline | Findings | Agent | Notes |",
        "|---|---:|---:|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['repo']} | {row['baseline']} | {row['findings']} | {row['agent']} | {row['notes']} |"
        )
    results = ROOT / "results.md"
    results.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(results.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
