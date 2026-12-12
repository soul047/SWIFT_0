#!/usr/bin/env python3
"""T8 Phase 3 per-RUN lock.

The lock is a JSON file created with O_CREAT|O_EXCL. Staleness is decided by
PID plus /proc/<pid>/stat starttime; a live PID with matching starttime is
never broken. Automatic break does not exist: only an explicit manual command
moves a stale lock into locks/quarantine/ and leaves a break record.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from t8_common3 import (
    atomic_write_json,
    hostname,
    load_json,
    parse_utc,
    process_start_ticks,
    utc_now,
    utc_stamp,
)


class LockError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _token() -> str:
    import uuid

    return str(uuid.uuid4())


class RunLock:
    def __init__(self, locks_dir: Path, run_id: str, *, operator: str = "t8-run-guard") -> None:
        self.locks_dir = Path(locks_dir)
        self.run_id = run_id
        self.operator = operator
        self.path = self.locks_dir / f"{run_id}.lock"
        self.quarantine_dir = self.locks_dir / "quarantine"
        self.token: str | None = None

    def read(self) -> dict | None:
        if not self.path.exists():
            return None
        info, error = load_json(self.path)
        if error or not isinstance(info, dict):
            return {"_malformed": True, "_error": error or "not an object"}
        return info

    @staticmethod
    def staleness(info: dict) -> tuple[bool, str]:
        """Return (is_stale, reason). A malformed lock is a stale candidate."""
        if info.get("_malformed"):
            return True, f"malformed lock file: {info.get('_error')}"
        pid = info.get("pid")
        recorded_ticks = info.get("process_start_ticks")
        if not isinstance(pid, int) or pid <= 0:
            return True, f"invalid pid: {pid!r}"
        current_ticks = process_start_ticks(pid)
        if current_ticks is None:
            return True, f"pid {pid} is not running"
        if isinstance(recorded_ticks, int) and recorded_ticks != current_ticks:
            return True, f"pid {pid} reused (starttime {recorded_ticks} != {current_ticks})"
        return False, f"pid {pid} alive with matching starttime {current_ticks}"

    def inspect(self) -> dict | None:
        info = self.read()
        if info is None:
            return None
        stale, reason = self.staleness(info)
        return {"path": str(self.path), "info": info, "stale": stale, "reason": reason}

    def acquire(self) -> dict:
        self.locks_dir.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            info = self.read() or {}
            stale, reason = self.staleness(info)
            if stale:
                raise LockError(
                    "LOCK_STALE",
                    f"stale lock exists at {self.path}: {reason}; manual --break-lock required",
                )
            raise LockError("LOCK_HELD", f"lock is held at {self.path}: {reason}")
        token = _token()
        info = {
            "run_id": self.run_id,
            "pid": os.getpid(),
            "host": hostname(),
            "token": token,
            "created_utc": utc_now(),
            "process_start_ticks": process_start_ticks(os.getpid()),
        }
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(info, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError:
            try:
                os.unlink(self.path)
            except OSError:
                pass
            raise
        self.token = token
        return info

    def release(self) -> None:
        if not self.path.exists():
            return
        info = self.read() or {}
        if self.token is not None and info.get("token") != self.token:
            raise LockError("LOCK_TOKEN_MISMATCH", "refusing to release a lock owned by another process")
        os.unlink(self.path)

    @classmethod
    def break_lock(
        cls,
        locks_dir: Path,
        *,
        run_id: str,
        confirm_run_id: str,
        reason: str,
        operator: str = "t8-run-guard",
        registry_path: Path | None = None,
    ) -> dict:
        if run_id != confirm_run_id:
            raise LockError("CONFIRMATION_MISMATCH", "run_id and confirm_run_id differ")
        if not isinstance(reason, str) or not reason.strip():
            raise LockError("REASON_REQUIRED", "a non-empty reason is required")
        lock = cls(locks_dir, run_id, operator=operator)
        info = lock.read()
        if info is None:
            raise LockError("LOCK_NOT_FOUND", f"no lock file at {lock.path}")
        stale, why = lock.staleness(info)
        if not stale:
            raise LockError("LOCK_ALIVE", f"refusing to break a live lock: {why}")
        lock.quarantine_dir.mkdir(parents=True, exist_ok=True)
        stamp = utc_stamp()
        quarantine_path = lock.quarantine_dir / f"{run_id}.{stamp}.lock"
        os.replace(lock.path, quarantine_path)
        registry_revision = None
        registry_manifest = None
        if registry_path is not None:
            registry, error = load_json(Path(registry_path))
            if error is None and isinstance(registry, dict):
                registry_revision = registry.get("revision")
                for record in registry.get("runs", []):
                    if record.get("run_id") == run_id:
                        registry_manifest = record.get("manifest_path")
                        break
        record = {
            "run_id": run_id,
            "broken_utc": utc_now(),
            "by": operator,
            "reason": reason,
            "lock_path": str(lock.path),
            "quarantine_path": str(quarantine_path),
            "lock_info": info,
            "staleness": why,
            "registry_revision": registry_revision,
            "registry_manifest_path": registry_manifest,
        }
        record_path = lock.quarantine_dir / f"{run_id}.{stamp}.break.json"
        atomic_write_json(record_path, record)
        return {"record": record, "record_path": str(record_path), "quarantine_path": str(quarantine_path)}


def inspect_lock(locks_dir: Path, run_id: str) -> dict | None:
    return RunLock(locks_dir, run_id).inspect()
