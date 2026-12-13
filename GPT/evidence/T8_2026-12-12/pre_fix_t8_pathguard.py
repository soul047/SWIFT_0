#!/usr/bin/env python3
"""T8 Phase 3 path guard.

This module is deliberately conservative. It does not try to be a complete
YAML implementation; it scans path-like scalar values and path-related keys,
then rejects values that could make SWIFT write outside the new RUN_DIR or
reference an existing RUN_DIR.

The guard runs twice:
  1. against the source YAML before reservation/mkdir;
  2. against the copied YAML inside the new RUN_DIR before execution.

Stdlib only. No real RUN_DIR or Registry is touched.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable

from t8_common3 import is_within

_PATH_KEY_HINTS = {
    "path",
    "paths",
    "dir",
    "dirs",
    "directory",
    "directories",
    "file",
    "files",
    "filename",
    "folder",
    "location",
    "root",
    "workdir",
    "cwd",
    "output_dir",
    "output_path",
    "output_file",
    "input_dir",
    "input_path",
    "input_file",
    "snapshot_dir",
    "snapshot_path",
    "restart_dir",
    "restart_path",
    "statistics_path",
    "log_path",
    "data_dir",
    "data_path",
    "run_dir",
    "archive_dir",
    "prefix",
}
_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
_QUOTES = ("'", '"')


class PathGuardError(Exception):
    """A path policy violation with a stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _strip_comment(line: str) -> str:
    """Remove an unquoted YAML comment from one line."""
    quote: str | None = None
    escaped = False
    for index, char in enumerate(line):
        if escaped:
            escaped = False
            continue
        if char == "\\" and quote == '"':
            escaped = True
            continue
        if quote:
            if char == quote:
                quote = None
            continue
        if char in _QUOTES:
            quote = char
            continue
        if char == "#":
            return line[:index]
    return line


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in _QUOTES:
        return value[1:-1]
    return value


def _looks_like_path(value: str) -> bool:
    if not value or value.lower() in {"null", "none", "true", "false", "~"}:
        return False
    if "://" in value:
        return True
    if value.startswith(("/", "./", "../", "~")):
        return True
    if _DRIVE_RE.match(value):
        return True
    return "/" in value or "\\" in value


def _iter_scalars(value: str) -> Iterable[str]:
    value = value.strip()
    if not value:
        return
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1]
        for item in inner.split(","):
            item = _unquote(item)
            if item:
                yield item
        return
    if value.startswith("{") and value.endswith("}"):
        # Inline mappings are uncommon in SWIFT YAML path fields. Fail closed
        # rather than pretending to parse them.
        raise PathGuardError("YAML_INLINE_MAPPING_UNSUPPORTED", "inline YAML mappings are not supported in path fields")
    yield _unquote(value)


def iter_yaml_paths(text: str) -> Iterable[tuple[int, str, str]]:
    """Yield (line_number, key, value) for path-like YAML scalars."""
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw).rstrip()
        if not line.strip():
            continue
        stripped = line.lstrip()
        if stripped.startswith("- "):
            key = ""
            value = stripped[2:].strip()
        else:
            match = re.match(r"^\s*([^:]+):\s*(.*)$", line)
            if not match:
                continue
            key = _unquote(match.group(1).strip())
            value = match.group(2).strip()
        if not value or value in {"|", ">", "|-", ">-"}:
            continue
        key_lower = key.lower()
        key_is_path = key_lower in _PATH_KEY_HINTS or any(
            token in key_lower for token in ("path", "dir", "file", "folder", "workdir", "cwd")
        )
        for scalar in _iter_scalars(value):
            if key_is_path or _looks_like_path(scalar):
                yield line_no, key or "<list-item>", scalar


def _resolve_forbidden(path: Path, forbidden: Iterable[Path]) -> bool:
    real = os.path.realpath(str(path))
    for item in forbidden:
        if is_within(Path(real), Path(os.path.realpath(str(item)))):
            return True
    return False


def _check_value(
    *,
    value: str,
    label: str,
    run_dir: Path,
    allowed_input_realpaths: set[str],
    forbidden_run_dirs: list[Path],
) -> None:
    if "\x00" in value:
        raise PathGuardError("PATH_NUL_BYTE", f"{label}: NUL byte is forbidden")
    if "://" in value:
        raise PathGuardError("PATH_URL_UNSUPPORTED", f"{label}: URL/pseudo-path is not allowed: {value}")
    if _DRIVE_RE.match(value):
        raise PathGuardError("PATH_WINDOWS_DRIVE_UNSUPPORTED", f"{label}: Windows drive path is not allowed: {value}")

    candidate = Path(value).expanduser()
    if candidate.is_absolute():
        real = os.path.realpath(str(candidate))
        if is_within(Path(real), run_dir):
            return
        if real in allowed_input_realpaths:
            return
        if _resolve_forbidden(Path(real), forbidden_run_dirs):
            raise PathGuardError("PATH_EXISTING_RUN_DIR", f"{label}: references an existing RUN_DIR: {value}")
        raise PathGuardError("PATH_OUTSIDE_RUN_DIR", f"{label}: absolute path is outside RUN_DIR: {value}")

    parts = candidate.parts
    if ".." in parts:
        raise PathGuardError("PATH_TRAVERSAL", f"{label}: '..' is forbidden: {value}")

    target = (run_dir / candidate)
    # lstat is intentional: a symlink inside RUN_DIR must not silently point
    # at an old RUN_DIR or an arbitrary host path.
    if target.is_symlink():
        real = os.path.realpath(str(target))
        if real in allowed_input_realpaths:
            return
        raise PathGuardError("PATH_SYMLINK_ESCAPE", f"{label}: symlink is not an allowed input: {value}")
    if not is_within(target, run_dir):
        raise PathGuardError("PATH_OUTSIDE_RUN_DIR", f"{label}: relative path escapes RUN_DIR: {value}")
    if _resolve_forbidden(target, forbidden_run_dirs):
        raise PathGuardError("PATH_EXISTING_RUN_DIR", f"{label}: references an existing RUN_DIR: {value}")


def existing_run_dirs(runs_root: Path, *, exclude: Path | None = None) -> list[Path]:
    """Return existing direct child directories that look like RUN_DIRs."""
    result: list[Path] = []
    if not runs_root.is_dir():
        return result
    exclude_real = os.path.realpath(str(exclude)) if exclude is not None else None
    for child in runs_root.iterdir():
        if not child.is_dir():
            continue
        if exclude_real is not None and os.path.realpath(str(child)) == exclude_real:
            continue
        result.append(child)
    return result


def validate_yaml_paths(
    yaml_path: Path,
    *,
    run_dir: Path,
    allowed_inputs: Iterable[Path],
    forbidden_run_dirs: Iterable[Path] = (),
) -> int:
    """Validate path-like YAML values; return the number checked."""
    allowed_real = {os.path.realpath(str(path)) for path in allowed_inputs}
    forbidden = list(forbidden_run_dirs)
    try:
        text = Path(yaml_path).read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeError) as exc:
        raise PathGuardError("YAML_READ_FAILED", f"cannot read YAML for path validation: {exc}") from exc
    checked = 0
    for line_no, key, value in iter_yaml_paths(text):
        checked += 1
        _check_value(
            value=value,
            label=f"YAML line {line_no} key={key!r}",
            run_dir=run_dir,
            allowed_input_realpaths=allowed_real,
            forbidden_run_dirs=forbidden,
        )
    return checked


def validate_command_paths(
    argv: Iterable[str],
    *,
    run_dir: Path,
    allowed_inputs: Iterable[Path],
    forbidden_run_dirs: Iterable[Path] = (),
) -> int:
    """Validate path-like command arguments; return the number checked."""
    allowed_real = {os.path.realpath(str(path)) for path in allowed_inputs}
    forbidden = list(forbidden_run_dirs)
    checked = 0
    for index, raw in enumerate(argv):
        value = raw
        if "=" in raw and raw.startswith("-"):
            value = raw.split("=", 1)[1]
        if not _looks_like_path(value):
            continue
        checked += 1
        _check_value(
            value=value,
            label=f"command argv[{index}]",
            run_dir=run_dir,
            allowed_input_realpaths=allowed_real,
            forbidden_run_dirs=forbidden,
        )
    return checked


def validate_run_paths(
    *,
    yaml_path: Path,
    command_args: str,
    run_dir: Path,
    allowed_inputs: Iterable[Path],
    runs_root: Path,
) -> dict[str, int]:
    """Run both source-YAML and command-argument checks before any RUN_DIR write."""
    import shlex

    forbidden = existing_run_dirs(runs_root, exclude=run_dir)
    yaml_checked = validate_yaml_paths(
        yaml_path,
        run_dir=run_dir,
        allowed_inputs=allowed_inputs,
        forbidden_run_dirs=forbidden,
    )
    argv = shlex.split(command_args) if command_args else []
    command_checked = validate_command_paths(
        argv,
        run_dir=run_dir,
        allowed_inputs=allowed_inputs,
        forbidden_run_dirs=forbidden,
    )
    return {"yaml_paths_checked": yaml_checked, "command_paths_checked": command_checked}
