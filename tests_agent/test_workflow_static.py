from pathlib import Path


WORKFLOW = Path(__file__).parents[1] / ".github" / "workflows" / "ci.yml"


def test_ci_workflow_is_read_only_manual_or_push_triggered_and_non_agent() -> None:
    content = WORKFLOW.read_text(encoding="utf-8")

    assert "  push:\n" in content
    assert "  pull_request:\n" in content
    assert "  workflow_dispatch:\n" in content
    assert "permissions:\n  contents: read\n" in content
    assert "timeout-minutes: 15" in content
    assert "python -m pytest -q -p no:cacheprovider tests_agent" in content
    assert "python demo.py --dashboard-only" in content
    assert "run: python cobbsagent_m2.py" not in content
    assert "secrets." not in content
