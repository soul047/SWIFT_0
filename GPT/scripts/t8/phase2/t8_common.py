#!/usr/bin/env python3
"""T8 Phase 2 common helpers.

This module is intentionally read-only with respect to project data. It only
hashes and parses files supplied by the caller. No project path is hard-coded.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

RUN_ID_RE = re.compile(
    r"^swift0-(ic|settle|impact|analysis)-[0-9]{8}-[0-9]{2}"
    r"(_(target|impactor|combined))?$"
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
EXECUTION_STATUSES = {
    "planned",
    "running",
    "completed",
    "failed",
    "aborted",
    "unknown",
    "quarantined",
}


class ValidationResult:
    """A small, JSON-serializable result object used by both validators."""

    def __init__(self, validator: str) -> None:
        self.validator = validator
        self.decision = "REJECT"
        self.passed = False
        self.code = "NOT_RUN"
        self.message = ""
        self.checks: list[dict[str, Any]] = []
        self.details: dict[str, Any] = {}

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append({"check": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    def reject(self, code: str, message: str) -> "ValidationResult":
        self.decision = "REJECT"
        self.passed = False
        self.code = code
        self.message = message
        return self

    def accept(self, code: str = "PASS", message: str = "validation passed") -> "ValidationResult":
        self.decision = "PASS"
        self.passed = True
        self.code = code
        self.message = message
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "validator": self.validator,
            "decision": self.decision,
            "passed": self.passed,
            "code": self.code,
            "message": self.message,
            "checks": self.checks,
            "details": self.details,
        }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value.lower()))


def is_run_id(value: Any) -> bool:
    return isinstance(value, str) and bool(RUN_ID_RE.fullmatch(value))


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def resolve_path(value: str, base: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (base / path).resolve()


def load_json(path: Path) -> tuple[Any | None, str | None]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle), None
    except FileNotFoundError:
        return None, "file not found"
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON: {exc.msg} at line {exc.lineno} column {exc.colno}"
    except OSError as exc:
        return None, f"cannot read file: {exc}"


def parse_utc(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def get_path(data: Any, dotted: str) -> Any:
    current = data
    for part in dotted.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def require_fields(data: Any, fields: list[str], result: ValidationResult, prefix: str = "") -> bool:
    ok = True
    for field in fields:
        value = get_path(data, field)
        present = value is not None
        result.check(
            f"{prefix}{field}",
            present,
            "present" if present else "missing or null",
        )
        ok = ok and present
    return ok


def check_file_entry(
    entry: Any,
    base: Path,
    result: ValidationResult,
    label: str,
    *,
    allow_outside: bool = False,
    check_size: bool = True,
) -> bool:
    """Verify one manifest input/output entry with path + sha256 [+ size_bytes]."""

    if not isinstance(entry, dict):
        result.check(label, False, "entry is not an object")
        return False

    path_value = entry.get("path")
    expected = entry.get("sha256")
    if not isinstance(path_value, str) or not path_value.strip():
        result.check(f"{label}.path", False, "missing or empty")
        return False
    if not is_sha256(expected):
        result.check(f"{label}.sha256", False, "missing or not 64 lowercase hex characters")
        return False

    path = resolve_path(path_value, base)
    path_value_obj = Path(path_value)
    # An absolute binary path may intentionally live outside RUN_DIR. A
    # relative path with ".." is never accepted, even for the binary.
    outside_allowed = allow_outside and path_value_obj.is_absolute()
    if not outside_allowed and not is_within(path, base):
        result.check(f"{label}.path_within_run_dir", False, str(path))
        return False
    if not path.exists() or not path.is_file():
        result.check(f"{label}.exists", False, str(path))
        return False

    actual = sha256_file(path)
    hash_ok = actual == expected.lower()
    result.check(f"{label}.sha256", hash_ok, f"expected={expected.lower()} actual={actual}")
    if not hash_ok:
        return False

    if check_size and "size_bytes" in entry:
        expected_size = entry["size_bytes"]
        actual_size = path.stat().st_size
        size_ok = isinstance(expected_size, int) and expected_size == actual_size
        result.check(f"{label}.size_bytes", size_ok, f"expected={expected_size} actual={actual_size}")
        if not size_ok:
            return False
    return True


def verify_sha256sums(path: Path, run_dir: Path, result: ValidationResult, label: str = "SHA256SUMS") -> bool:
    """Read a sha256sum-style file and verify every listed file.

    Paths are required to stay inside run_dir. The SHA256SUMS file itself is
    not expected to list itself.
    """

    if not path.exists() or not path.is_file():
        result.check(label, False, f"missing: {path}")
        return False

    seen: set[str] = set()
    ok = True
    entries = 0
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        result.check(label, False, f"cannot read: {exc}")
        return False

    for line_no, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(maxsplit=1)
        if len(parts) != 2 or not is_sha256(parts[0]):
            result.check(f"{label}:line{line_no}", False, "malformed line")
            ok = False
            continue
        expected, name = parts
        name = name.lstrip("*").strip()
        if not name:
            result.check(f"{label}:line{line_no}", False, "empty path")
            ok = False
            continue
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            result.check(f"{label}:line{line_no}:path_safety", False, name)
            ok = False
            continue
        target = (run_dir / relative).resolve()
        if not is_within(target, run_dir):
            result.check(f"{label}:line{line_no}:path_within_run_dir", False, name)
            ok = False
            continue
        if str(relative) in seen:
            result.check(f"{label}:line{line_no}:duplicate", False, name)
            ok = False
            continue
        seen.add(str(relative))
        entries += 1
        if not target.exists() or not target.is_file():
            result.check(f"{label}:{name}:exists", False, str(target))
            ok = False
            continue
        actual = sha256_file(target)
        hash_ok = actual == expected.lower()
        result.check(f"{label}:{name}:sha256", hash_ok, f"expected={expected.lower()} actual={actual}")
        ok = ok and hash_ok

    if entries == 0:
        result.check(label, False, "no checksum entries")
        ok = False
    return ok
