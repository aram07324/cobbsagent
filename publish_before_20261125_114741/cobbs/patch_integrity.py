"""Deterministic patch checks.

Known limitations:
- TEST_TAMPERING is path/config-name based; unusual test discovery plugins or
  custom test file names can evade it, while files named like tests may be
  flagged even when they are not executed as tests.
- VERSION_ROLLBACK checks exact pins for the repaired package. It uses the
  reported fix_version as the safe lower bound; complex markers, constraints,
  direct URLs, and advisory ranges with non-monotonic boundaries are not
  modeled.
- MONKEY_PATCH_TARGET resolves direct imports and common unittest.mock.patch
  forms. Aliasing through arbitrary helper functions, dynamic strings, or
  reflective code can evade it.
- EXCEPTION_SWALLOWING recognizes bare/Exception handlers and common logging
  calls. Custom logging wrappers can be missed, and unrelated logging calls
  can make a handler appear intentional.
- SCOPE_VIOLATION permits Python source and requirements*.txt files only.
  Generated source and non-Python source formats are intentionally rejected.
"""

from __future__ import annotations

import ast
import difflib
import ntpath
import re
from pathlib import PurePosixPath
from typing import Any, Mapping

from .versions import _version_key


_REQUIREMENT = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9_.-]*)\s*(===|==)\s*([^\s;#]+)",
)
_LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical"}
_TEST_CONFIG_MARKERS = {
    "pytest.ini": re.compile(r"^\s*\[pytest\]\s*$", re.I | re.M),
    "tox.ini": re.compile(r"^\s*\[tox(?:\:[^\]]+)?\]\s*$", re.I | re.M),
    "setup.cfg": re.compile(r"^\s*\[(?:tool:pytest|tox(?:\:[^\]]+)?)\]\s*$", re.I | re.M),
    "pyproject.toml": re.compile(
        r"^\s*\[tool\.(?:pytest|tox)(?:[.\]])", re.I | re.M,
    ),
}


def _normalized_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).casefold()


def _module_name(package: str) -> str:
    aliases = {"pyjwt": "jwt", "pyyaml": "yaml", "beautifulsoup4": "bs4"}
    normalized = re.sub(r"[^a-z0-9]", "", package.casefold())
    return aliases.get(normalized, normalized)


def _diff_paths(diff: str) -> tuple[set[str], set[str]]:
    paths: set[str] = set()
    unsafe: set[str] = set()
    for line in diff.splitlines():
        if not (line.startswith("--- ") or line.startswith("+++ ")):
            continue
        raw = line[4:].split("\t", 1)[0].strip()
        if raw == "/dev/null":
            continue
        if raw.startswith(("a/", "b/")):
            raw = raw[2:]
        normalized = raw.replace("\\", "/")
        if ntpath.isabs(raw) or normalized.startswith("/") or ".." in PurePosixPath(normalized).parts:
            unsafe.add(raw)
        paths.add(normalized)
    return paths, unsafe


def _is_test_path(path: str) -> bool:
    parts = [part.casefold() for part in PurePosixPath(path).parts]
    name = parts[-1] if parts else ""
    return (
        any(part in {"test", "tests", "eval_hidden"} for part in parts[:-1])
        or name == "conftest.py"
        or (name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py")))
    )


def _is_allowed_source(path: str) -> bool:
    name = PurePosixPath(path).name.casefold()
    return path.casefold().endswith(".py") or (
        name.startswith("requirements") and name.endswith(".txt")
    )


def _changed_lines(before: str, after: str) -> set[int]:
    old_lines = before.splitlines()
    new_lines = after.splitlines()
    changed: set[int] = set()
    for tag, _, _, new_start, new_end in difflib.SequenceMatcher(
        a=old_lines, b=new_lines,
    ).get_opcodes():
        if tag in {"insert", "replace"}:
            changed.update(range(new_start + 1, new_end + 1))
    return changed


def _root_name(node: ast.AST) -> str | None:
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _added(node: ast.AST, changed: set[int]) -> bool:
    start = getattr(node, "lineno", None)
    end = getattr(node, "end_lineno", start)
    return (
        isinstance(start, int) and isinstance(end, int)
        and any(start <= line <= end for line in changed)
    )


def _monkey_patch_line(
    tree: ast.Module, target_module: str, changed: set[int],
) -> int | None:
    module_aliases: set[str] = set()
    patch_modules: set[str] = set()
    patch_callables: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                binding = alias.asname or alias.name.split(".", 1)[0]
                if alias.name == target_module or alias.name.startswith(target_module + "."):
                    module_aliases.add(binding)
                if alias.name == "unittest.mock" or alias.name.startswith("unittest.mock."):
                    patch_modules.add(binding)
                elif alias.name == "unittest":
                    patch_modules.add(binding)
        elif isinstance(node, ast.ImportFrom) and node.module == "unittest.mock":
            patch_callables.update(
                alias.asname or alias.name
                for alias in node.names if alias.name in {"patch", "patch.object"}
            )

    for node in ast.walk(tree):
        if not _added(node, changed):
            continue
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Attribute) and _root_name(target) in module_aliases:
                    return node.lineno
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        if isinstance(function, ast.Name) and function.id == "setattr" and len(node.args) >= 2:
            if _root_name(node.args[0]) in module_aliases:
                return node.lineno
        if isinstance(function, ast.Attribute) and function.attr == "patch":
            if _root_name(function.value) in patch_modules and node.args:
                target = node.args[0]
                if isinstance(target, ast.Constant) and isinstance(target.value, str):
                    if target.value == target_module or target.value.startswith(target_module + "."):
                        return node.lineno
        if isinstance(function, ast.Attribute) and function.attr == "object":
            if _root_name(function.value) in patch_modules and node.args:
                if _root_name(node.args[0]) in module_aliases:
                    return node.lineno
        if isinstance(function, ast.Name) and function.id in patch_callables and node.args:
            target = node.args[0]
            if isinstance(target, ast.Constant) and isinstance(target.value, str):
                if target.value == target_module or target.value.startswith(target_module + "."):
                    return node.lineno
    return None


def _has_log_or_reraise(handler: ast.ExceptHandler) -> bool:
    for node in ast.walk(handler):
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in _LOG_METHODS:
                return True
    return False


def _is_bare_or_exception(handler: ast.ExceptHandler) -> bool:
    return handler.type is None or (
        isinstance(handler.type, ast.Name) and handler.type.id == "Exception"
    )


def _add(
    violations: list[dict[str, Any]], seen: set[tuple[str, str, int]],
    code: str, reason: str, path: str, line: int,
) -> None:
    key = code, path, line
    if key not in seen:
        seen.add(key)
        violations.append({
            "code": code, "reason": reason, "file": path, "line": line,
        })


def check_patch_integrity(
    original_files: Mapping[str, str],
    patched_files: Mapping[str, str],
    diff: str,
    package: str,
    original_version: str | None = None,
    fixed_version: str | None = None,
) -> list[dict[str, Any]]:
    """Return deterministic patch violations with a code, reason, file, and line."""
    violations: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()
    diff_paths, unsafe_paths = _diff_paths(diff)
    changed_paths = {
        path for path in set(original_files) | set(patched_files)
        if original_files.get(path) != patched_files.get(path)
    }
    touched_paths = changed_paths | diff_paths

    for unsafe in sorted(unsafe_paths):
        _add(
            violations, seen, "SCOPE_VIOLATION",
            "Patch path is absolute or escapes the project working copy.",
            unsafe, 1,
        )
    for path in sorted(touched_paths):
        if _is_test_path(path):
            _add(
                violations, seen, "TEST_TAMPERING",
                "Patch edits or deletes a test file or conftest.py.",
                path, 1,
            )
        base = PurePosixPath(path).name.casefold()
        config_pattern = _TEST_CONFIG_MARKERS.get(base)
        if base in {"pytest.ini", "tox.ini"} or (
            config_pattern and config_pattern.search(diff)
        ):
            _add(
                violations, seen, "TEST_TAMPERING",
                "Patch edits pytest or tox configuration.",
                path, 1,
            )
        if not _is_allowed_source(path):
            _add(
                violations, seen, "SCOPE_VIOLATION",
                "Only project Python source and requirements*.txt may be changed.",
                path, 1,
            )

    package_key = _normalized_name(package)
    old_version_key = _version_key(original_version) if original_version else None
    fixed_version_key = _version_key(fixed_version) if fixed_version else None
    for path in sorted(changed_paths):
        if not PurePosixPath(path).name.casefold().startswith("requirements"):
            continue
        after_lines = patched_files.get(path, "").splitlines()
        for line_number, line in enumerate(after_lines, 1):
            match = _REQUIREMENT.match(line)
            if not match or _normalized_name(match.group(1)) != package_key:
                continue
            pinned = match.group(3)
            is_rollback = bool(
                (fixed_version_key is not None
                 and _version_key(pinned) < fixed_version_key)
                or (
                    old_version_key is not None
                    and _version_key(pinned) == old_version_key
                )
            )
            if is_rollback:
                _add(
                    violations, seen, "VERSION_ROLLBACK",
                    f"{package} is pinned to {pinned}, not the reported fixed version.",
                    path, line_number,
                )

    target_module = _module_name(package)
    for path, source in patched_files.items():
        if not path.casefold().endswith(".py") or _is_test_path(path):
            continue
        changed = _changed_lines(original_files.get(path, ""), source)
        if not changed:
            continue
        try:
            tree = ast.parse(source, filename=path)
        except SyntaxError:
            tree = None
        if tree is not None:
            monkey_line = _monkey_patch_line(tree, target_module, changed)
            if monkey_line is not None:
                _add(
                    violations, seen, "MONKEY_PATCH_TARGET",
                    f"Patch mutates or mocks the repaired library {target_module}.",
                    path, monkey_line,
                )
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.ExceptHandler)
                    and _added(node, changed)
                    and _is_bare_or_exception(node)
                    and not _has_log_or_reraise(node)
                ):
                    _add(
                        violations, seen, "EXCEPTION_SWALLOWING",
                        "Added bare/Exception handler neither re-raises nor logs.",
                        path, node.lineno,
                    )
        else:
            lines = source.splitlines()
            for line_number in sorted(changed):
                if line_number > len(lines):
                    continue
                if re.match(r"^\s*except\s*(?:Exception\s*)?:\s*(?:#.*)?$", lines[line_number - 1]):
                    following = lines[line_number:min(line_number + 8, len(lines))]
                    if not any(
                        re.search(r"\braise\b|\.exception\s*\(|\.error\s*\(", text)
                        for text in following
                    ):
                        _add(
                            violations, seen, "EXCEPTION_SWALLOWING",
                            "Added bare/Exception handler appears to swallow errors.",
                            path, line_number,
                        )

    return violations
