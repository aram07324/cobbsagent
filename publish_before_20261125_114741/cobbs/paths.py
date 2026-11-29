"""Path redaction helpers shared by runner and report serialization."""

import os
import re
from pathlib import Path


def sanitize_host_paths(
    value: str, temp_dir: Path | str, home_dir: Path | str,
    work_dir: Path | str | None = None,
) -> str:
    """Redact known host temp, home, workdir, wheelhouse, and venv paths."""
    def path_pattern(path: Path | str) -> str:
        parts = re.split(r"[\\/]+", os.fspath(path).rstrip("\\/"))
        return r"[\\/]+".join(re.escape(part) for part in parts if part)

    temp_pattern = path_pattern(temp_dir)
    home_pattern = path_pattern(home_dir)
    if temp_pattern:
        for folder, placeholder in (
            ("wheelhouse", "<wheelhouse>"),
            ("download-venv", "<venv>"),
        ):
            value = re.sub(
                rf"(?<![A-Za-z0-9]){temp_pattern}[\\/]+"
                rf"cobbs-test-[A-Za-z0-9_-]+[\\/]+{folder}"
                rf"(?![A-Za-z0-9_-])",
                placeholder, value, flags=re.IGNORECASE,
            )
    work_pattern = path_pattern(work_dir) if work_dir is not None else ""
    if work_pattern:
        value = re.sub(
            rf"(?<![A-Za-z0-9]){work_pattern}(?![A-Za-z0-9_-])",
            "<workdir>", value, flags=re.IGNORECASE,
        )
    if temp_pattern:
        value = re.sub(
            rf"(?<![A-Za-z0-9]){temp_pattern}(?![A-Za-z0-9_-])",
            "<temp>", value, flags=re.IGNORECASE,
        )
    if home_pattern:
        value = re.sub(
            rf"(?<![A-Za-z0-9]){home_pattern}(?![A-Za-z0-9_-])",
            "<home>", value, flags=re.IGNORECASE,
        )
    return value
