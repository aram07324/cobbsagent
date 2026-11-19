import json
import re
from pathlib import Path
from typing import Any

import pytest

import eval_harness


def _eval_dir(tmp_path: Path) -> Path:
    eval_dir = tmp_path / "heldout"
    eval_dir.mkdir()
    (eval_dir / "sample").mkdir()
    (eval_dir / "expected.json").write_text(
        json.dumps({
            "sample": {
                "package": "example",
                "expected": "safe_upgrade",
                "agent_expected": "safe_upgrade",
                "category": "safe",
            },
        }),
        encoding="utf-8",
    )
    return eval_dir


def _safe_result(repo: Path) -> list[dict[str, Any]]:
    return [{"name": "example", "result": "safe_upgrade"}]


def test_help_exits_without_running_or_writing_results(
    monkeypatch: Any, tmp_path: Path, capsys: Any,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        eval_harness, "eval_repo",
        lambda repo: pytest.fail("help must not start evaluation"),
    )

    with pytest.raises(SystemExit) as exc_info:
        eval_harness.main(["--help"])

    assert exc_info.value.code == 0
    assert "--eval-dir" in capsys.readouterr().out
    assert not list(tmp_path.glob("results*.md"))


def test_custom_directory_and_output_are_used(
    monkeypatch: Any, tmp_path: Path,
) -> None:
    eval_dir = _eval_dir(tmp_path)
    output = tmp_path / "custom.md"
    seen: list[Path] = []
    monkeypatch.setattr(
        eval_harness, "eval_repo",
        lambda repo: seen.append(repo) or _safe_result(repo),
    )

    eval_harness.main(["--eval-dir", str(eval_dir), "--output", str(output)])

    assert seen == [eval_dir / "sample"]
    assert "1/1 cases behaved as expected." in output.read_text(encoding="utf-8")


def test_existing_output_is_preserved_without_force(
    monkeypatch: Any, tmp_path: Path,
) -> None:
    eval_dir = _eval_dir(tmp_path)
    output = tmp_path / "custom.md"
    output.write_text("keep this", encoding="utf-8")
    monkeypatch.setattr(
        eval_harness, "eval_repo",
        lambda repo: pytest.fail("must reject output before evaluation"),
    )

    with pytest.raises(SystemExit) as exc_info:
        eval_harness.main([
            "--eval-dir", str(eval_dir), "--output", str(output),
        ])

    assert exc_info.value.code == 2
    assert output.read_text(encoding="utf-8") == "keep this"


def test_force_overwrites_existing_output(
    monkeypatch: Any, tmp_path: Path,
) -> None:
    eval_dir = _eval_dir(tmp_path)
    output = tmp_path / "custom.md"
    output.write_text("old", encoding="utf-8")
    monkeypatch.setattr(eval_harness, "eval_repo", _safe_result)

    eval_harness.main([
        "--eval-dir", str(eval_dir), "--output", str(output), "--force",
    ])

    assert "1/1 cases behaved as expected." in output.read_text(encoding="utf-8")


def test_default_output_is_timestamped_and_new(
    monkeypatch: Any, tmp_path: Path,
) -> None:
    eval_dir = _eval_dir(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(eval_harness, "eval_repo", _safe_result)

    eval_harness.main(["--eval-dir", str(eval_dir)])

    outputs = list(tmp_path.glob("results_*.md"))
    assert len(outputs) == 1
    assert re.fullmatch(r"results_\d{8}T\d{12}Z\.md", outputs[0].name)
