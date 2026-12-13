#!/usr/bin/env python3
"""T8 Phase 3 path guard.

This module is deliberately conservative. It does not try to be a complete
YAML implementation; it scans path-like scalar values and path-related keys,
then rejects values that could make SWIFT write outside the new RUN_DIR or
reference an existing RUN_DIR.

Input and output roles are separated:
  * input paths may be verified source inputs (including read-only EoS tables)
    or files copied into the new RUN_DIR;
  * output paths must stay inside the new RUN_DIR and must never alias an
    allowed input;
  * unknown path-like values keep the conservative neutral policy.

The guard runs twice:
  1. against the source YAML before reservation/mkdir;
  2. against the copied YAML inside the new RUN_DIR before execution.
The second pass also revalidates the command arguments, so a copied YAML
cannot hide a command/YAML mismatch.

Stdlib only. No real RUN_DIR or Registry is touched.
"""

from __future__ import annotations

import os
import re
import shlex
from pathlib import Path
from typing import Iterable

from t8_common3 import is_within

# Keys that describe a path regardless of their YAML section.
_INPUT_KEYS = {
    "input_dir",
    "input_path",
    "input_file",
    "initial_conditions",
    "initial_conditions_file",
    "restart_file",
    "restart_input",
    "eos_file",
    "eos_path",
    "select_output",
    "output_list",
    "config_file_name",
    "map_names_file",
    "radius_file",
}
_OUTPUT_KEYS = {
    "basename",
    "subdir",
    "output_dir",
    "output_path",
    "output_file",
    "snapshot_dir",
    "snapshot_path",
    "restart_dir",
    "restart_path",
    "statistics_path",
    "log_path",
    "energy_file_name",
    "timestep_file_name",
    "rt_subcycles_file_name",
    "archive_dir",
    "dump_dir",
    "dump_path",
}
# SWIFT sections whose file/path settings are outputs. Keys such as
# output_list/select_output/config_file_name are classified as inputs first.
_OUTPUT_SECTIONS = {
    "snapshots",
    "restarts",
    "statistics",
    "structurefinding",
    "lineofsight",
    "lightconecommon",
    "powerspectrum",
    "csds",
    "fof",
    "friends of friends",
    "velociraptor",
}
_INPUT_KEY_SUFFIXES = ("_table_file", "_param_file", "_config_file")
_OUTPUT_KEY_SUFFIXES = ("_file_name", "_dir", "_path")
_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
_QUOTES = ("'", '"')
_YAML_SUFFIXES = (".yml", ".yaml")
_PATH_SUFFIXES = _YAML_SUFFIXES + (".hdf5", ".rst", ".txt", ".log", ".json", ".sh", ".py")
# SWIFT's parameter file is a positional argument. These options take a
# filesystem value and are the only command options this guard treats as paths.
_COMMAND_PATH_OPTIONS = {
    "-o": "output",
    "--output-params": "output",
}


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
    if value.lower().endswith(_PATH_SUFFIXES):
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


def _classify_role(section: str, key: str) -> str:
    """Return input, output, or neutral for one YAML scalar."""
    section_key = section.lower().replace("_", "").replace(" ", "")
    key_lower = key.lower()

    # Read-only inputs must win over output-looking names such as
    # Snapshots.output_list and StructureFinding.config_file_name.
    if key_lower in _INPUT_KEYS or key_lower.endswith(_INPUT_KEY_SUFFIXES):
        return "input"
    if section_key == "initialconditions" and key_lower == "file_name":
        return "input"
    if section_key == "eos" and (key_lower.endswith("_file") or key_lower.endswith("_table_file")):
        return "input"
    if section_key in _OUTPUT_SECTIONS and (
        key_lower in _OUTPUT_KEYS or key_lower.endswith(_OUTPUT_KEY_SUFFIXES)
    ):
        return "output"
    if key_lower in _OUTPUT_KEYS:
        return "output"
    if key_lower in _INPUT_KEYS:
        return "input"
    return "neutral"


def iter_yaml_paths(text: str) -> Iterable[tuple[int, str, str, str, str]]:
    """Yield (line_number, section, key, value, role) for path-like YAML scalars."""
    section = ""
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw).rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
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
            if indent == 0 and not value:
                # Top-level SWIFT section header, e.g. "Snapshots:".
                section = key
                continue
            if indent == 0:
                section = ""
        if not value or value in {"|", ">", "|-", ">-"}:
            continue
        key_lower = key.lower()
        key_is_path = key_lower in _INPUT_KEYS or key_lower in _OUTPUT_KEYS or any(
            token in key_lower for token in ("path", "dir", "file", "folder", "workdir", "cwd")
        )
        for scalar in _iter_scalars(value):
            if key_is_path or _looks_like_path(scalar):
                yield line_no, section, key or "<list-item>", scalar, _classify_role(section, key)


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
    role: str = "neutral",
) -> None:
    if role not in {"input", "output", "neutral"}:
        raise ValueError(f"unknown path role: {role}")
    if "\x00" in value:
        raise PathGuardError("PATH_NUL_BYTE", f"{label}: NUL byte is forbidden")
    if "://" in value:
        raise PathGuardError("PATH_URL_UNSUPPORTED", f"{label}: URL/pseudo-path is not allowed: {value}")
    if _DRIVE_RE.match(value):
        raise PathGuardError("PATH_WINDOWS_DRIVE_UNSUPPORTED", f"{label}: Windows drive path is not allowed: {value}")

    candidate = Path(value).expanduser()
    if candidate.is_absolute():
        real = os.path.realpath(str(candidate))
        if role == "output":
            if real in allowed_input_realpaths:
                raise PathGuardError(
                    "PATH_OUTPUT_OVERLAPS_INPUT",
                    f"{label}: output path aliases an allowed input: {value}",
                )
            if is_within(Path(real), run_dir):
                return
            if _resolve_forbidden(Path(real), forbidden_run_dirs):
                raise PathGuardError("PATH_EXISTING_RUN_DIR", f"{label}: references an existing RUN_DIR: {value}")
            raise PathGuardError("PATH_OUTSIDE_RUN_DIR", f"{label}: absolute output path is outside RUN_DIR: {value}")
        if role == "input":
            if real in allowed_input_realpaths or is_within(Path(real), run_dir):
                return
            if _resolve_forbidden(Path(real), forbidden_run_dirs):
                raise PathGuardError("PATH_EXISTING_RUN_DIR", f"{label}: references an existing RUN_DIR: {value}")
            raise PathGuardError("PATH_INPUT_NOT_ALLOWED", f"{label}: input path is not an allowed input: {value}")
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

    target = run_dir / candidate
    # lstat is intentional: a symlink inside RUN_DIR must not silently point
    # at an old RUN_DIR or an arbitrary host path.
    if target.is_symlink():
        real = os.path.realpath(str(target))
        if role == "output" and real in allowed_input_realpaths:
            raise PathGuardError(
                "PATH_OUTPUT_OVERLAPS_INPUT",
                f"{label}: output symlink aliases an allowed input: {value}",
            )
        if role == "input" and (real in allowed_input_realpaths or is_within(Path(real), run_dir)):
            return
        if role == "neutral" and real in allowed_input_realpaths:
            return
        raise PathGuardError("PATH_SYMLINK_ESCAPE", f"{label}: symlink is not an allowed input: {value}")
    if not is_within(target, run_dir):
        raise PathGuardError("PATH_OUTSIDE_RUN_DIR", f"{label}: relative path escapes RUN_DIR: {value}")
    if _resolve_forbidden(target, forbidden_run_dirs):
        raise PathGuardError("PATH_EXISTING_RUN_DIR", f"{label}: references an existing RUN_DIR: {value}")
    if role == "output":
        real = os.path.realpath(str(target))
        if real in allowed_input_realpaths:
            raise PathGuardError(
                "PATH_OUTPUT_OVERLAPS_INPUT",
                f"{label}: output path aliases an allowed input: {value}",
            )
    elif role == "input":
        real = os.path.realpath(str(target))
        if real not in allowed_input_realpaths and not is_within(Path(real), run_dir):
            raise PathGuardError("PATH_INPUT_NOT_ALLOWED", f"{label}: input path is not an allowed input: {value}")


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
    for line_no, section, key, value, role in iter_yaml_paths(text):
        checked += 1
        _check_value(
            value=value,
            label=f"YAML line {line_no} section={section!r} key={key!r} role={role}",
            run_dir=run_dir,
            allowed_input_realpaths=allowed_real,
            forbidden_run_dirs=forbidden,
            role=role,
        )
    return checked


def _command_yaml_matches(value: str, validated_yaml: Path, run_dir: Path) -> bool:
    candidate = Path(value).expanduser()
    expected = os.path.realpath(str(validated_yaml))
    if candidate.is_absolute():
        return os.path.realpath(str(candidate)) == expected
    if candidate.parent == Path("."):
        return candidate.name == Path(validated_yaml).name
    return os.path.realpath(str(run_dir / candidate)) == expected


def validate_command_paths(
    argv: Iterable[str],
    *,
    run_dir: Path,
    allowed_inputs: Iterable[Path],
    forbidden_run_dirs: Iterable[Path] = (),
    validated_yaml: Path | None = None,
) -> int:
    """Validate command arguments and bind the positional YAML to the verified input.

    SWIFT takes its parameter file as a positional argument. Exactly one
    positional .yml/.yaml is required when validated_yaml is supplied. A bare
    basename such as wrong.yml is therefore no longer skipped.
    """
    allowed_real = {os.path.realpath(str(path)) for path in allowed_inputs}
    forbidden = list(forbidden_run_dirs)
    checked = 0
    yaml_args: list[str] = []
    args = list(argv)
    index = 0
    while index < len(args):
        raw = args[index]
        if raw.startswith("-"):
            option, separator, option_value = raw.partition("=")
            role = _COMMAND_PATH_OPTIONS.get(option)
            if role is not None and not separator:
                if index + 1 >= len(args):
                    raise PathGuardError(
                        "PATH_COMMAND_OPTION_MISSING_VALUE",
                        f"command option {option} requires a path value",
                    )
                option_value = args[index + 1]
                index += 1
            if role is not None:
                checked += 1
                _check_value(
                    value=option_value,
                    label=f"command argv[{index}] option={option} role={role}",
                    run_dir=run_dir,
                    allowed_input_realpaths=allowed_real,
                    forbidden_run_dirs=forbidden,
                    role=role,
                )
            elif separator and _looks_like_path(option_value):
                raise PathGuardError(
                    "PATH_COMMAND_OPTION_UNSUPPORTED",
                    f"command option {option} carries an unvalidated path value: {option_value}",
                )
            index += 1
            continue
        if raw.lower().endswith(_YAML_SUFFIXES):
            yaml_args.append(raw)
        elif _looks_like_path(raw):
            raise PathGuardError(
                "PATH_COMMAND_UNEXPECTED_PATH",
                f"command argv[{index}] is a path but not the positional YAML: {raw}",
            )
        index += 1

    if validated_yaml is not None:
        if not yaml_args:
            raise PathGuardError(
                "PATH_COMMAND_YAML_REQUIRED",
                "command must contain exactly one positional SWIFT parameter YAML",
            )
        if len(yaml_args) > 1:
            raise PathGuardError(
                "PATH_COMMAND_YAML_AMBIGUOUS",
                f"command contains multiple YAML arguments: {yaml_args}",
            )
        value = yaml_args[0]
        if not _command_yaml_matches(value, validated_yaml, run_dir):
            raise PathGuardError(
                "PATH_COMMAND_YAML_MISMATCH",
                f"command YAML {value!r} does not match verified input {Path(validated_yaml).name!r}",
            )
        checked += 1
        _check_value(
            value=value,
            label="command positional YAML",
            run_dir=run_dir,
            allowed_input_realpaths=allowed_real,
            forbidden_run_dirs=forbidden,
            role="input",
        )
    else:
        for value in yaml_args:
            checked += 1
            _check_value(
                value=value,
                label="command positional YAML",
                run_dir=run_dir,
                allowed_input_realpaths=allowed_real,
                forbidden_run_dirs=forbidden,
                role="input",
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
        validated_yaml=yaml_path,
    )
    return {"yaml_paths_checked": yaml_checked, "command_paths_checked": command_checked}
