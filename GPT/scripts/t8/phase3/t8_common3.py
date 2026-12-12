#!/usr/bin/env python3
"""T8 Phase 3 common helpers.

Stdlib only. All writes are explicit and atomic; nothing here touches a path
outside the caller-provided sandbox or project root.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RUN_ID_RE = re.compile(
    r"^swift0-(ic|settle|impact|analysis)-[0-9]{8}-[0-9]{2}"
    r"(_(target|impactor|combined))?$"
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
STAGES = {"ic", "settle", "impact", "analysis"}
BODIES = {None, "target", "impactor", "combined"}
EXECUTION_STATUSES = {
    "planned",
    "running",
    "completed",
    "failed",
    "aborted",
    "quarantined",
    "unknown",
}
MANIFEST_STATUSES = {"planned", "running", "completed", "failed"}
DATA_STATUSES = {"intact", "intact_unverified", "partial", "lost", "unknown", "quarantined"}
SCIENTIFIC_VERDICTS = {
    "engineering_pass_scientific_fail",
    "engineering_pass_scientific_conditional_pass",
    "pass",
    "unverified",
    "not_applicable",
}
MANIFEST_SCOPES = {"planned_reservation", "run_dir", "early_failure", "legacy", None}
FAILURE_KINDS = {
    "aborted",
    "crash",
    "sha_mismatch",
    "registry_error",
    "disk_full",
    "restart_error",
    "other",
}


class ValidationResult:
    """JSON-serializable validation result used by every Phase 3 checker."""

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


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


def parse_utc(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def realpath_str(path: Path) -> str:
    return os.path.realpath(str(path))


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


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError:
        return
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _fault_should_fire(fault_key: str | None) -> bool:
    if not fault_key:
        return False
    wanted = os.environ.get("T8_FAULT_INJECT", "")
    return bool(wanted) and wanted == fault_key


def atomic_write_bytes(
    path: Path,
    data: bytes,
    *,
    mode: int = 0o600,
    fault_key: str | None = None,
) -> None:
    """Write data to a fresh tmp file, fsync, then os.replace onto path."""
    if _fault_should_fire(fault_key):
        raise OSError(errno.ENOSPC, f"injected ENOSPC while writing {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}.{uuid.uuid4().hex}")
    fd = os.open(str(tmp), os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        _fsync_dir(path.parent)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def atomic_write_json(
    path: Path,
    data: Any,
    *,
    mode: int = 0o600,
    fault_key: str | None = None,
) -> str:
    payload = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    atomic_write_bytes(path, payload, mode=mode, fault_key=fault_key)
    return sha256_bytes(payload)


def atomic_write_json_exclusive(path: Path, data: Any, *, mode: int = 0o600) -> str:
    """Create a brand-new JSON file with O_CREAT|O_EXCL; never overwrite."""
    payload = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        _fsync_dir(path.parent)
    finally:
        pass
    return sha256_bytes(payload)


def process_start_ticks(pid: int) -> int | None:
    """Return field 22 (starttime) of /proc/<pid>/stat, or None if absent."""
    if not isinstance(pid, int) or pid <= 0:
        return None
    try:
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return None
    # comm may contain spaces and parentheses; split on the final ')'.
    close = raw.rfind(")")
    if close < 0:
        return None
    fields = raw[close + 2 :].split()
    if len(fields) < 20:
        return None
    try:
        return int(fields[19])
    except ValueError:
        return None


def pid_alive(pid: int) -> bool:
    return process_start_ticks(pid) is not None


def hostname() -> str:
    return socket.gethostname()


def sanitize_relative_path(value: Any, *, label: str = "path") -> Path:
    """Reject absolute paths, '..', empty and '.'-only values."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}: empty path")
    if "\x00" in value:
        raise ValueError(f"{label}: NUL byte in path")
    path = Path(value)
    if path.is_absolute():
        raise ValueError(f"{label}: absolute path not allowed")
    parts = path.parts
    if not parts or all(part in {"", "."} for part in parts):
        raise ValueError(f"{label}: path resolves to the RUN_DIR itself")
    if ".." in parts:
        raise ValueError(f"{label}: '..' not allowed")
    return path


def resolve_under(base: Path, relative: Path) -> Path:
    target = (base / relative).resolve()
    if not is_within(target, base):
        raise ValueError(f"path escapes RUN_DIR: {relative}")
    return target


def count_hdf5(directory: Path) -> int:
    if not directory.is_dir():
        return 0
    return len(list(directory.glob("*.hdf5")))


def disk_free_bytes(path: Path) -> int:
    usage = os.statvfs(str(path))
    return usage.f_bavail * usage.f_frsize


def min_free_bytes_from_env(default: int = 5 * 1024**3) -> int:
    raw = os.environ.get("T8_MIN_FREE_BYTES")
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError("T8_MIN_FREE_BYTES must be an integer") from exc
    if value <= 0:
        raise ValueError("T8_MIN_FREE_BYTES must be > 0 (zero is forbidden)")
    return value


def write_json_stdout(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
