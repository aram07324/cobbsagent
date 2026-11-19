"""Static safety checks for the scheduled dependency-scan workflow."""

import re
from pathlib import Path


WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github"
    / "workflows"
    / "cobbsagent-scan.yml"
)


def test_scan_workflow_has_narrow_triggers_and_read_only_permissions() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")

    assert re.search(r"(?m)^on:\s*$", text)
    assert re.search(r"(?m)^  workflow_dispatch:\s*$", text)
    assert re.search(r"(?m)^  schedule:\s*$", text)
    assert not re.search(
        r"(?m)^  (?:push|pull_request|pull_request_target):", text,
    )
    assert re.search(r"(?ms)^permissions:\s*\n  contents: read\s*$", text)
    assert re.search(r"(?ms)^concurrency:\s*\n.*?cancel-in-progress: true", text)
    assert re.search(r"(?m)^    timeout-minutes: 30$", text)


def test_scan_workflow_uses_environment_for_inputs_and_never_uses_secrets() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")

    assert re.search(r"(?ms)^      path:\s*\n.*?default: \"\.\".*?type: string", text)
    assert re.search(r"(?ms)^      fail_on:\s*\n.*?default: any", text)
    assert re.search(r"(?ms)^      compare:\s*\n.*?default: false.*?type: boolean", text)
    assert "SCAN_PATH: ${{" in text and "inputs.path" in text
    assert "FAIL_ON: ${{" in text and "inputs.fail_on" in text
    assert "COMPARE: ${{" in text and "inputs.compare" in text
    assert not re.search(r"\bsecrets\.", text, re.IGNORECASE)

    run_blocks = re.findall(
        r"(?m)^ {8}run:[ \t]*\|[ \t]*\n((?: {10,}[^\n]*(?:\n|$))*)",
        text,
    )
    assert len(run_blocks) >= 3
    assert all(
        "${{ github.event." not in block and "${{ inputs." not in block
        for block in run_blocks
    )


def test_scan_workflow_runs_dry_scan_reports_html_and_uploads_always() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")

    assert "actions/setup-python@v5" in text
    assert 'python-version: "3.12"' in text
    assert "python cobbsagent_m2.py --dry-run --format json --output scan.json --fail-on \"$FAIL_ON\"" in text
    assert '--audit-source compare -- "$SCAN_PATH"' in text
    assert 'html.escape(text, quote=False)' in text
    assert "python cobbsagent_dashboard.py --report scan.json --output scan.html" in text
    assert "GITHUB_STEP_SUMMARY" in text and 'Path("scan.json")' in text
    assert '.replace("|", "\\\\|")' in text
    assert "name: Upload scan reports\n        if: always()" in text
    assert "actions/upload-artifact@v4" in text
    assert "scan.json" in text and "scan.html" in text
    assert re.search(r"(?m)^\s+1\|2\|4\)", text)
    assert re.search(r"(?m)^\s+3\)", text)


def test_each_action_is_pinned_or_explicitly_listed_as_not_pinned() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    not_pinned = next(
        line for line in text.splitlines() if "NOT PINNED:" in line
    )
    actions = re.findall(r"(?m)^\s+uses:\s+([^\s]+)", text)

    assert actions
    for action in actions:
        assert re.fullmatch(r".+@[0-9a-f]{40}", action) or action in not_pinned
