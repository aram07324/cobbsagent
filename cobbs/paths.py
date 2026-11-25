"""Path redaction helpers shared by runner and report serialization."""

import os
import re
from pathlib import Path


def sanitize_host_paths(
    value: str, temp_dir: Path | str, home_dir: Path | str,
    work_dir: Path | str | None = None,
) -> str:
    """Redact known host temp, home, workdir, wheelhouse, and venv paths."""
    def path_patterns(path: Path | str) -> list[str]:
        raw_path = os.fspath(path).rstrip("\\/")
        paths = [raw_path]
        try:
            resolved_path = str(Path(raw_path).resolve())
        except OSError:
            resolved_path = raw_path
        if resolved_path not in paths:
            paths.append(resolved_path)
        patterns = []
        for candidate in paths:
            parts = re.split(r"[\\/]+", candidate)
            pattern = r"[\\/]+".join(
                re.escape(part) for part in parts if part
            )
            if pattern and pattern not in patterns:
                patterns.append(pattern)
        return patterns

    def redact(pattern: str, placeholder: str) -> None:
        nonlocal value
        value = re.sub(
            rf"(?<![A-Za-z0-9]){pattern}(?![A-Za-z0-9_-])",
            placeholder, value, flags=re.IGNORECASE,
        )

    temp_patterns = path_patterns(temp_dir)
    home_patterns = path_patterns(home_dir)
    if temp_patterns:
        for folder, placeholder in (
            ("wheelhouse", "<wheelhouse>"),
            ("download-venv", "<venv>"),
        ):
            for temp_pattern in temp_patterns:
                value = re.sub(
                    rf"(?<![A-Za-z0-9]){temp_pattern}[\\/]+"
                    rf"cobbs-test-[A-Za-z0-9_-]+[\\/]+{folder}"
                    rf"(?![A-Za-z0-9_-])",
                    placeholder, value, flags=re.IGNORECASE,
                )
    work_patterns = path_patterns(work_dir) if work_dir is not None else []
    for work_pattern in work_patterns:
        redact(work_pattern, "<workdir>")
    for temp_pattern in temp_patterns:
        redact(temp_pattern, "<temp>")
    for home_pattern in home_patterns:
        redact(home_pattern, "<home>")
    return value
