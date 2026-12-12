#!/usr/bin/env python3
"""T8 Phase 3 run manifest builders and status-specific validator.

schema_version stays 1.0. Phase 2 code is not imported or modified here.
planned manifests live in registry/planned/ and have no RUN_DIR; run_dir
manifests are running, completed, or failed. completed/failed are immutable.
"""

from __future__ import annotations

import getpass
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from t8_common3 import (
    FAILURE_KINDS,
    MANIFEST_STATUSES,
    ValidationResult,
    atomic_write_json,
    atomic_write_json_exclusive,
    count_hdf5,
    is_run_id,
    is_sha256,
    is_within,
    load_json,
    parse_utc,
    sanitize_relative_path,
    sha256_file,
    utc_now,
)

ALLOWED_TOP = {
    "schema_version",
    "manifest_scope",
    "run_id",
    "aliases",
    "stage",
    "body",
    "legacy_dir",
    "run_dir",
    "created_utc",
    "git",
    "environment",
    "inputs",
    "execution",
    "outputs",
    "verification",
    "backup",
    "reservation",
    "failure",
    "status_history",
    "notes",
}
REQUIRED_TOP = (
    "schema_version",
    "manifest_scope",
    "run_id",
    "stage",
    "body",
    "created_utc",
    "git",
    "environment",
    "inputs",
    "execution",
    "outputs",
    "verification",
    "backup",
    "status_history",
)
ALLOWED_INPUTS = {"yaml", "combined_hdf5", "binary", "target_hdf5", "impactor_hdf5"}
ALLOWED_EXECUTION = {
    "command",
    "cwd",
    "status",
    "restart_enabled",
    "start_utc",
    "end_utc",
    "pid",
    "exit_code",
    "wall_seconds",
    "signal",
    "monitor",
}
ALLOWED_MONITOR = {
    "heartbeat_utc",
    "last_progress_utc",
    "last_progress_source",
    "log_size_bytes",
    "log_freshness_seconds",
    "snapshot_count",
    "cpu_time_seconds",
    "io_read_bytes",
    "io_write_bytes",
    "suspected_stall",
    "stall_since_utc",
    "timeout_seconds",
    "timeout_reached",
    "kill_on_timeout",
    "kill_requested",
    "kill_reason",
    "monitor_interval_seconds",
    "stall_warning_seconds",
    "heartbeat_seconds",
    "diagnostics_path",
}
ALLOWED_OUTPUTS = {"snapshots", "statistics", "restart", "run_log", "xmf"}
ALLOWED_SNAPSHOTS = {"count", "first", "last", "sha256sums"}
ALLOWED_VERIFICATION = {"preflight", "postflight", "json", "notes"}
ALLOWED_BACKUP = {"archive_path", "sha256sums", "restore_tested", "status"}
ALLOWED_RESERVATION = {"owner_pid", "host", "lock_path", "token", "created_utc"}
ALLOWED_FAILURE = {"kind", "code", "message", "at_utc"}
ALLOWED_STATUS_EVENT = {"utc", "status", "by", "reason"}


class ManifestError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# --------------------------------------------------------------- environment
def collect_git_info(project_root: Path | None) -> dict:
    if project_root is None or not (Path(project_root) / ".git").exists():
        return {
            "head": "unknown",
            "branch": "unknown",
            "modified": 0,
            "untracked": 0,
            "status_porcelain": "",
        }
    root = str(project_root)
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, text=True, capture_output=True).stdout.strip()
        branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root, text=True, capture_output=True).stdout.strip()
        status = subprocess.run(["git", "status", "--porcelain=v1"], cwd=root, text=True, capture_output=True).stdout
    except OSError:
        head, branch, status = "unknown", "unknown", ""
    lines = [line for line in status.splitlines() if line.strip()]
    return {
        "head": head or "unknown",
        "branch": branch or "unknown",
        "modified": sum(1 for line in lines if not line.startswith("??")),
        "untracked": sum(1 for line in lines if line.startswith("??")),
        "status_porcelain": status,
    }


def collect_environment(swift_version: str = "unknown") -> dict:
    return {
        "host": os.uname().nodename if hasattr(os, "uname") else "unknown",
        "user": getpass.getuser(),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "swift_version": swift_version,
    }


def _file_entry(entry: dict, *, planned: bool) -> dict:
    path = entry.get("source_path") if planned else entry.get("path")
    result = {"path": str(path), "sha256": entry["sha256"]}
    if isinstance(entry.get("size_bytes"), int):
        result["size_bytes"] = entry["size_bytes"]
    return result


def _status_event(status: str, reason: str, by: str, utc: str | None = None) -> dict:
    return {"utc": utc or utc_now(), "status": status, "by": by, "reason": reason}


def _default_monitor() -> dict:
    return {
        "heartbeat_utc": None,
        "last_progress_utc": None,
        "last_progress_source": "not_started",
        "log_size_bytes": 0,
        "log_freshness_seconds": 0.0,
        "snapshot_count": 0,
        "cpu_time_seconds": 0.0,
        "io_read_bytes": 0,
        "io_write_bytes": 0,
        "suspected_stall": False,
        "stall_since_utc": None,
        "timeout_seconds": None,
        "timeout_reached": False,
        "kill_on_timeout": False,
        "kill_requested": False,
        "kill_reason": None,
        "monitor_interval_seconds": None,
        "stall_warning_seconds": None,
        "heartbeat_seconds": None,
        "diagnostics_path": None,
    }


# ------------------------------------------------------------------ builders
def build_planned(
    *,
    run_id: str,
    stage: str,
    body: str | None,
    aliases: list[str],
    inputs: dict,
    command: str,
    cwd: str,
    restart_enabled: bool,
    reservation: dict,
    operator: str,
    git: dict | None = None,
    environment: dict | None = None,
    notes: str | None = None,
) -> dict:
    created = utc_now()
    manifest = {
        "schema_version": "1.0",
        "manifest_scope": "planned_reservation",
        "run_id": run_id,
        "aliases": list(aliases),
        "stage": stage,
        "body": body,
        "legacy_dir": None,
        "run_dir": None,
        "created_utc": created,
        "git": git or collect_git_info(None),
        "environment": environment or collect_environment(),
        "inputs": {key: _file_entry(value, planned=True) for key, value in inputs.items() if key in ALLOWED_INPUTS},
        "execution": {
            "command": command,
            "cwd": cwd,
            "status": "planned",
            "restart_enabled": bool(restart_enabled),
            "start_utc": None,
            "end_utc": None,
            "pid": None,
            "exit_code": None,
            "wall_seconds": None,
            "signal": None,
        },
        "outputs": {
            "snapshots": {"count": 0, "first": None, "last": None, "sha256sums": None},
        },
        "verification": {
            "preflight": "PENDING",
            "postflight": "NOT_RUN",
            "json": None,
            "notes": "planned reservation; preflight result recorded in registry",
        },
        "backup": {
            "archive_path": None,
            "sha256sums": None,
            "restore_tested": False,
            "status": "pending",
        },
        "reservation": reservation,
        "status_history": [_status_event("planned", "planned reservation created", operator, created)],
    }
    if notes:
        manifest["notes"] = notes
    return manifest


def build_running(
    *,
    run_id: str,
    stage: str,
    body: str | None,
    aliases: list[str],
    inputs: dict,
    command: str,
    cwd: str,
    run_dir: Path,
    restart_enabled: bool,
    pid: int,
    start_utc: str,
    planned_event: dict,
    operator: str,
    git: dict | None = None,
    environment: dict | None = None,
    monitor: dict | None = None,
    notes: str | None = None,
) -> dict:
    snapshots = run_dir / "snapshots"
    count = count_hdf5(snapshots)
    first = last = None
    if count:
        files = sorted(snapshots.glob("*.hdf5"))
        first = files[0].relative_to(run_dir).as_posix()
        last = files[-1].relative_to(run_dir).as_posix()
    manifest = {
        "schema_version": "1.0",
        "manifest_scope": "run_dir",
        "run_id": run_id,
        "aliases": list(aliases),
        "stage": stage,
        "body": body,
        "legacy_dir": None,
        "run_dir": str(run_dir),
        "created_utc": utc_now(),
        "git": git or collect_git_info(None),
        "environment": environment or collect_environment(),
        "inputs": {key: _file_entry(value, planned=False) for key, value in inputs.items() if key in ALLOWED_INPUTS},
        "execution": {
            "command": command,
            "cwd": str(run_dir),
            "status": "running",
            "restart_enabled": bool(restart_enabled),
            "start_utc": start_utc,
            "end_utc": None,
            "pid": pid,
            "exit_code": None,
            "wall_seconds": 0,
            "signal": None,
            "monitor": monitor or _default_monitor(),
        },
        "outputs": {
            "snapshots": {"count": count, "first": first, "last": last, "sha256sums": None},
            "run_log": {"path": "run.log", "sha256": None, "size_bytes": None},
        },
        "verification": {
            "preflight": "PASS",
            "postflight": "PENDING",
            "json": None,
            "notes": "running manifest; statistics/restart not yet required",
        },
        "backup": {
            "archive_path": None,
            "sha256sums": None,
            "restore_tested": False,
            "status": "pending",
        },
        "status_history": [planned_event, _status_event("running", "running manifest written", operator)],
    }
    if notes:
        manifest["notes"] = notes
    return manifest


def build_completed(
    *,
    run_id: str,
    stage: str,
    body: str | None,
    aliases: list[str],
    inputs: dict,
    command: str,
    run_dir: Path,
    restart_enabled: bool,
    pid: int,
    start_utc: str,
    end_utc: str,
    wall_seconds: int,
    planned_event: dict,
    running_event: dict,
    operator: str,
    git: dict | None = None,
    environment: dict | None = None,
    monitor: dict | None = None,
    notes: str | None = None,
) -> dict:
    snapshots = run_dir / "snapshots"
    files = sorted(snapshots.glob("*.hdf5")) if snapshots.is_dir() else []
    count = len(files)
    first = files[0].relative_to(run_dir).as_posix() if files else None
    last = files[-1].relative_to(run_dir).as_posix() if files else None
    outputs: dict[str, Any] = {
        "snapshots": {
            "count": count,
            "first": first,
            "last": last,
            "sha256sums": "SHA256SUMS",
        },
    }
    statistics = run_dir / "statistics.txt"
    if statistics.is_file():
        outputs["statistics"] = {
            "path": "statistics.txt",
            "sha256": sha256_file(statistics),
            "size_bytes": statistics.stat().st_size,
        }
    restart_dir = run_dir / "restart"
    restart_files = sorted(p for p in restart_dir.glob("*") if p.is_file()) if restart_dir.is_dir() else []
    if restart_files or restart_enabled:
        outputs["restart"] = {
            "count": len(restart_files),
            "files": [
                {
                    "path": path.relative_to(run_dir).as_posix(),
                    "sha256": sha256_file(path),
                    "size_bytes": path.stat().st_size,
                }
                for path in restart_files
            ],
        }
    run_log = run_dir / "run.log"
    if run_log.is_file():
        outputs["run_log"] = {
            "path": "run.log",
            "sha256": sha256_file(run_log),
            "size_bytes": run_log.stat().st_size,
        }
    xmf = snapshots / "t4_impact_r99.xmf"
    if xmf.is_file():
        outputs["xmf"] = {
            "path": xmf.relative_to(run_dir).as_posix(),
            "sha256": sha256_file(xmf),
            "size_bytes": xmf.stat().st_size,
        }
    manifest = {
        "schema_version": "1.0",
        "manifest_scope": "run_dir",
        "run_id": run_id,
        "aliases": list(aliases),
        "stage": stage,
        "body": body,
        "legacy_dir": None,
        "run_dir": str(run_dir),
        "created_utc": utc_now(),
        "git": git or collect_git_info(None),
        "environment": environment or collect_environment(),
        "inputs": {key: _file_entry(value, planned=False) for key, value in inputs.items() if key in ALLOWED_INPUTS},
        "execution": {
            "command": command,
            "cwd": str(run_dir),
            "status": "completed",
            "restart_enabled": bool(restart_enabled),
            "start_utc": start_utc,
            "end_utc": end_utc,
            "pid": pid,
            "exit_code": 0,
            "wall_seconds": int(wall_seconds),
            "signal": None,
            "monitor": monitor or _default_monitor(),
        },
        "outputs": outputs,
        "verification": {
            "preflight": "PASS",
            "postflight": "PASS",
            "json": "SHA256SUMS verified",
            "notes": "completed manifest; scientific verdict is not implied",
        },
        "backup": {
            "archive_path": None,
            "sha256sums": None,
            "restore_tested": False,
            "status": "pending",
        },
        "status_history": [
            planned_event,
            running_event,
            _status_event("completed", "exit 0 and SHA256SUMS verified", operator),
        ],
    }
    if notes:
        manifest["notes"] = notes
    return manifest


def build_failed(
    *,
    run_id: str,
    stage: str,
    body: str | None,
    aliases: list[str],
    inputs: dict,
    command: str,
    run_dir: Path,
    restart_enabled: bool,
    pid: int | None,
    start_utc: str | None,
    end_utc: str | None,
    wall_seconds: int | None,
    exit_code: int | None,
    signal_name: str | None,
    failure_kind: str,
    failure_code: str,
    failure_message: str,
    planned_event: dict,
    running_event: dict | None,
    operator: str,
    manifest_scope: str = "run_dir",
    git: dict | None = None,
    environment: dict | None = None,
    monitor: dict | None = None,
    notes: str | None = None,
) -> dict:
    if failure_kind not in FAILURE_KINDS:
        failure_kind = "other"
    snapshots = run_dir / "snapshots"
    files = sorted(snapshots.glob("*.hdf5")) if snapshots.is_dir() else []
    count = len(files)
    first = files[0].relative_to(run_dir).as_posix() if files else None
    last = files[-1].relative_to(run_dir).as_posix() if files else None
    outputs: dict[str, Any] = {
        "snapshots": {"count": count, "first": first, "last": last, "sha256sums": None},
    }
    statistics = run_dir / "statistics.txt"
    if statistics.is_file():
        outputs["statistics"] = {
            "path": "statistics.txt",
            "sha256": sha256_file(statistics),
            "size_bytes": statistics.stat().st_size,
        }
    restart_dir = run_dir / "restart"
    restart_files = sorted(p for p in restart_dir.glob("*") if p.is_file()) if restart_dir.is_dir() else []
    if restart_files:
        outputs["restart"] = {
            "count": len(restart_files),
            "files": [
                {
                    "path": path.relative_to(run_dir).as_posix(),
                    "sha256": sha256_file(path),
                    "size_bytes": path.stat().st_size,
                }
                for path in restart_files
            ],
        }
    run_log = run_dir / "run.log"
    if run_log.is_file():
        outputs["run_log"] = {
            "path": "run.log",
            "sha256": sha256_file(run_log),
            "size_bytes": run_log.stat().st_size,
        }
    xmf = snapshots / "t4_impact_r99.xmf"
    if xmf.is_file():
        outputs["xmf"] = {
            "path": xmf.relative_to(run_dir).as_posix(),
            "sha256": sha256_file(xmf),
            "size_bytes": xmf.stat().st_size,
        }
    history = [planned_event]
    if running_event is not None:
        history.append(running_event)
    history.append(_status_event("failed", f"{failure_kind}: {failure_code}", operator))
    manifest = {
        "schema_version": "1.0",
        "manifest_scope": manifest_scope,
        "run_id": run_id,
        "aliases": list(aliases),
        "stage": stage,
        "body": body,
        "legacy_dir": None,
        "run_dir": str(run_dir),
        "created_utc": utc_now(),
        "git": git or collect_git_info(None),
        "environment": environment or collect_environment(),
        "inputs": {key: _file_entry(value, planned=False) for key, value in inputs.items() if key in ALLOWED_INPUTS},
        "execution": {
            "command": command,
            "cwd": str(run_dir),
            "status": "failed",
            "restart_enabled": bool(restart_enabled),
            "start_utc": start_utc,
            "end_utc": end_utc,
            "pid": pid,
            "exit_code": exit_code,
            "wall_seconds": wall_seconds,
            "signal": signal_name,
            "monitor": monitor or _default_monitor(),
        },
        "outputs": outputs,
        "verification": {
            "preflight": "PASS",
            "postflight": "FAIL",
            "json": None,
            "notes": "failed manifest; partial outputs preserved",
        },
        "backup": {
            "archive_path": None,
            "sha256sums": None,
            "restore_tested": False,
            "status": "pending",
        },
        "failure": {
            "kind": failure_kind,
            "code": failure_code,
            "message": failure_message,
            "at_utc": end_utc or utc_now(),
        },
        "status_history": history,
    }
    if notes:
        manifest["notes"] = notes
    return manifest


# --------------------------------------------------------------- checksums
def collect_checksum_files(run_dir: Path, inputs: dict, *, include_run_log: bool = True) -> list[Path]:
    files: list[Path] = []
    for key in ("yaml", "combined_hdf5"):
        entry = inputs.get(key, {})
        rel = entry.get("path")
        if isinstance(rel, str):
            # Keep the RUN_DIR-relative spelling. Resolving here would turn a
            # symlinked RUNS_ROOT path into the target path and make
            # relative_to(run_dir) fail in write_sha256sums().
            candidate = run_dir / rel
            if candidate.is_file() and is_within(candidate, run_dir):
                files.append(candidate)
    snapshots = run_dir / "snapshots"
    if snapshots.is_dir():
        files.extend(sorted(snapshots.glob("*.hdf5")))
        files.extend(sorted(snapshots.glob("*.xmf")))
    statistics = run_dir / "statistics.txt"
    if statistics.is_file():
        files.append(statistics)
    restart = run_dir / "restart"
    if restart.is_dir():
        files.extend(sorted(p for p in restart.glob("*") if p.is_file()))
    run_log = run_dir / "run.log"
    if include_run_log and run_log.is_file():
        files.append(run_log)
    unique: list[Path] = []
    seen: set[str] = set()
    for path in files:
        key = path.relative_to(run_dir).as_posix()
        if key in seen:
            continue
        seen.add(key)
        unique.append(path)
    return unique


def write_sha256sums(run_dir: Path, inputs: dict, *, include_run_log: bool = True) -> tuple[Path, dict[str, str]]:
    sums_path = run_dir / "SHA256SUMS"
    if sums_path.exists():
        raise ManifestError("SHA256SUMS_EXISTS", f"SHA256SUMS already exists: {sums_path}")
    files = collect_checksum_files(run_dir, inputs, include_run_log=include_run_log)
    entries: dict[str, str] = {}
    lines: list[str] = []
    for path in files:
        relative = path.relative_to(run_dir).as_posix()
        digest = sha256_file(path)
        entries[relative] = digest
        lines.append(f"{digest}  {relative}")
    from t8_common3 import atomic_write_bytes

    atomic_write_bytes(sums_path, ("\n".join(lines) + "\n").encode("utf-8"))
    return sums_path, entries


def verify_sha256sums(path: Path, run_dir: Path) -> tuple[bool, dict[str, str], list[str]]:
    errors: list[str] = []
    entries: dict[str, str] = {}
    if not path.is_file():
        return False, entries, [f"missing SHA256SUMS: {path}"]
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return False, entries, [f"cannot read SHA256SUMS: {exc}"]
    for line_no, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(maxsplit=1)
        if len(parts) != 2 or not is_sha256(parts[0]):
            errors.append(f"line {line_no}: malformed")
            continue
        expected, name = parts
        name = name.lstrip("*").strip()
        try:
            relative = sanitize_relative_path(name, label=f"SHA256SUMS line {line_no}")
            target = (run_dir / relative).resolve()
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if not is_within(target, run_dir):
            errors.append(f"line {line_no}: path escapes RUN_DIR: {name}")
            continue
        key = relative.as_posix()
        if key in entries:
            errors.append(f"line {line_no}: duplicate entry: {name}")
            continue
        entries[key] = expected
        if not target.is_file():
            errors.append(f"line {line_no}: missing file: {name}")
            continue
        actual = sha256_file(target)
        if actual != expected.lower():
            errors.append(f"line {line_no}: sha mismatch: {name}")
    if not entries:
        errors.append("no checksum entries")
    return not errors, entries, errors


# ---------------------------------------------------------------- validator
class ManifestValidator3:
    def __init__(
        self,
        *,
        manifest_path: Path,
        run_dir: Path | None = None,
        expected_run_id: str | None = None,
    ) -> None:
        self.manifest_path = Path(manifest_path)
        self.run_dir = Path(run_dir) if run_dir is not None else None
        self.expected_run_id = expected_run_id

    def validate(self) -> ValidationResult:
        result = ValidationResult("manifest-v3")
        manifest, error = load_json(self.manifest_path)
        if error:
            result.check("manifest_json", False, error)
            return result.reject("INVALID_JSON", f"manifest JSON is invalid: {error}")
        if not isinstance(manifest, dict):
            return result.reject("MANIFEST_SCHEMA_INVALID", "manifest must be a JSON object")
        result.check("manifest_json", True, "valid JSON object")

        extra = set(manifest) - ALLOWED_TOP
        if extra:
            result.check("manifest_keys", False, f"unexpected keys: {sorted(extra)}")
            return result.reject("MANIFEST_SCHEMA_INVALID", f"unexpected top-level keys: {sorted(extra)}")
        for field in REQUIRED_TOP:
            if field not in manifest:
                result.check(f"manifest.{field}", False, "missing")
                return result.reject("MANIFEST_FIELD_MISSING", f"manifest.{field} is missing")
        result.check("manifest_required", True, "all top-level fields present")

        if manifest.get("schema_version") != "1.0":
            return result.reject("MANIFEST_SCHEMA_INVALID", "schema_version must be 1.0")
        run_id = manifest.get("run_id")
        if not is_run_id(run_id):
            return result.reject("INVALID_RUN_ID", f"manifest.run_id is not canonical: {run_id!r}")
        if self.expected_run_id is not None and run_id != self.expected_run_id:
            return result.reject("RUN_ID_MISMATCH", "manifest.run_id does not match expected RUN_ID")
        result.check("manifest.run_id", True, run_id)
        if manifest.get("stage") not in {"ic", "settle", "impact", "analysis"}:
            return result.reject("MANIFEST_SCHEMA_INVALID", "stage is not recognized")
        if manifest.get("body") not in {None, "target", "impactor", "combined"}:
            return result.reject("MANIFEST_SCHEMA_INVALID", "body is not recognized")
        if parse_utc(manifest.get("created_utc")) is None:
            return result.reject("MANIFEST_SCHEMA_INVALID", "created_utc is not ISO-8601")
        for field in ("git", "environment"):
            if not isinstance(manifest.get(field), dict):
                return result.reject("MANIFEST_SCHEMA_INVALID", f"{field} must be an object")

        scope = manifest.get("manifest_scope")
        execution = manifest.get("execution")
        if not isinstance(execution, dict):
            return result.reject("MANIFEST_SCHEMA_INVALID", "execution must be an object")
        status = execution.get("status")
        if status not in MANIFEST_STATUSES:
            return result.reject("MANIFEST_SCHEMA_INVALID", f"execution.status is not recognized: {status!r}")
        result.check("execution.status", True, status)
        extra = set(execution) - ALLOWED_EXECUTION
        if extra:
            return result.reject("MANIFEST_SCHEMA_INVALID", f"unexpected execution keys: {sorted(extra)}")
        monitor = execution.get("monitor")
        if monitor is not None:
            if not isinstance(monitor, dict):
                return result.reject("MANIFEST_SCHEMA_INVALID", "execution.monitor must be an object")
            monitor_extra = set(monitor) - ALLOWED_MONITOR
            if monitor_extra:
                return result.reject("MANIFEST_SCHEMA_INVALID", f"unexpected monitor keys: {sorted(monitor_extra)}")
            for field in ("suspected_stall", "timeout_reached", "kill_on_timeout", "kill_requested"):
                if field in monitor and not isinstance(monitor[field], bool):
                    return result.reject("MANIFEST_SCHEMA_INVALID", f"monitor.{field} must be boolean")
            for field in ("log_size_bytes", "snapshot_count", "io_read_bytes", "io_write_bytes"):
                if field in monitor and (not isinstance(monitor[field], int) or monitor[field] < 0):
                    return result.reject("MANIFEST_SCHEMA_INVALID", f"monitor.{field} must be a non-negative integer")

        history = manifest.get("status_history")
        if not isinstance(history, list) or not history:
            return result.reject("STATUS_HISTORY_MISSING", "status_history must be a non-empty array")
        for event in history:
            if not isinstance(event, dict) or set(event) != ALLOWED_STATUS_EVENT:
                return result.reject("STATUS_HISTORY_INVALID", "status_history entries must have exactly utc/status/by/reason")
            if parse_utc(event.get("utc")) is None or event.get("status") not in MANIFEST_STATUSES:
                return result.reject("STATUS_HISTORY_INVALID", "status_history entry has invalid utc/status")
            if not isinstance(event.get("by"), str) or not event["by"] or not isinstance(event.get("reason"), str) or not event["reason"]:
                return result.reject("STATUS_HISTORY_INVALID", "status_history by/reason must be non-empty")
        history_statuses = [event["status"] for event in history]
        allowed_histories = {
            "planned": [["planned"]],
            "running": [["planned", "running"]],
            "completed": [["planned", "running", "completed"]],
            # planned -> failed is the early-failure path (input copy or
            # running manifest failure); planned -> running -> failed is the
            # post-execution path.
            "failed": [["planned", "failed"], ["planned", "running", "failed"]],
        }[status]
        if history_statuses not in allowed_histories:
            result.check("status_history_sequence", False, f"allowed={allowed_histories} actual={history_statuses}")
            return result.reject("STATUS_HISTORY_INVALID", "status_history does not match the allowed transition sequence")
        result.check("status_history_sequence", True, str(history_statuses))

        try:
            if status == "planned":
                self._validate_planned(manifest, result)
            else:
                if self.run_dir is None:
                    return result.reject("RUN_DIR_MISSING", "run_dir is required for a run_dir manifest")
                run_dir = self.run_dir.expanduser()
                if not run_dir.exists() or not run_dir.is_dir():
                    return result.reject("RUN_DIR_MISSING", f"RUN_DIR does not exist: {run_dir}")
                if run_dir.is_symlink():
                    return result.reject("RUN_DIR_IS_SYMLINK", f"RUN_DIR is a symlink: {run_dir}")
                resolved_run_dir = run_dir.resolve()
                if scope not in {"run_dir", "early_failure"}:
                    return result.reject("MANIFEST_SCHEMA_INVALID", "manifest_scope must be run_dir or early_failure")
                if scope == "early_failure" and status != "failed":
                    return result.reject("MANIFEST_SCHEMA_INVALID", "early_failure scope requires failed status")
                if manifest.get("run_dir") is None or Path(manifest["run_dir"]).resolve() != resolved_run_dir:
                    return result.reject("RUN_DIR_MISMATCH", "manifest.run_dir does not match the actual RUN_DIR")
                expected_manifest = (resolved_run_dir / "run_manifest.json").resolve()
                if self.manifest_path.resolve() != expected_manifest:
                    return result.reject("MANIFEST_OUTSIDE_RUN_DIR", "manifest must be RUN_DIR/run_manifest.json")
                result.check("manifest_scope", True, scope)
                if scope == "run_dir" and not self._check_inputs(manifest, resolved_run_dir, result):
                    return result.reject("INPUT_SHA_MISMATCH", "input path/SHA verification failed")
                if status == "running":
                    self._validate_running(manifest, result, resolved_run_dir)
                elif status == "completed":
                    self._validate_completed(manifest, result, resolved_run_dir)
                else:
                    self._validate_failed(manifest, result, resolved_run_dir)
        except ManifestError as exc:
            return result.reject(exc.code, exc.message)
        return result

    # ------------------------------------------------------------- planned
    def _validate_planned(self, manifest: dict, result: ValidationResult) -> None:
        if manifest.get("manifest_scope") != "planned_reservation":
            raise_manifest("MANIFEST_SCHEMA_INVALID", "planned manifest must have manifest_scope=planned_reservation")
        if manifest.get("run_dir") is not None:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "planned manifest must have run_dir=null")
        reservation = manifest.get("reservation")
        if not isinstance(reservation, dict):
            raise_manifest("MANIFEST_FIELD_MISSING", "planned manifest needs reservation")
        if set(reservation) != ALLOWED_RESERVATION:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "reservation fields are invalid")
        for field in ("owner_pid", "host", "lock_path", "token", "created_utc"):
            if field not in reservation:
                raise_manifest("MANIFEST_FIELD_MISSING", f"reservation.{field} is missing")
        execution = manifest["execution"]
        for field in ("start_utc", "end_utc", "pid", "exit_code", "wall_seconds"):
            if execution.get(field) is not None:
                raise_manifest("MANIFEST_SCHEMA_INVALID", f"planned execution.{field} must be null")
        if execution.get("restart_enabled") not in {True, False}:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "execution.restart_enabled must be boolean")
        outputs = manifest.get("outputs")
        if not isinstance(outputs, dict) or not isinstance(outputs.get("snapshots"), dict):
            raise_manifest("MANIFEST_SCHEMA_INVALID", "outputs.snapshots is required")
        if outputs["snapshots"].get("count") != 0:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "planned snapshots.count must be 0")
        verification = manifest.get("verification")
        if verification.get("preflight") != "PENDING" or verification.get("postflight") != "NOT_RUN":
            raise_manifest("MANIFEST_SCHEMA_INVALID", "planned verification must be PENDING/NOT_RUN")
        backup = manifest.get("backup")
        if backup.get("status") != "pending":
            raise_manifest("MANIFEST_SCHEMA_INVALID", "planned backup.status must be pending")
        result.check("planned_reservation", True, "planned manifest is valid")
        result.accept("PASS", "planned reservation manifest passed")

    # ------------------------------------------------------------- running
    def _validate_running(self, manifest: dict, result: ValidationResult, run_dir: Path) -> None:
        execution = manifest["execution"]
        start = parse_utc(execution.get("start_utc"))
        if start is None:
            raise_manifest("MANIFEST_FIELD_MISSING", "running start_utc is required")
        if not isinstance(execution.get("pid"), int) or execution["pid"] < 1:
            raise_manifest("MANIFEST_FIELD_MISSING", "running pid is required")
        if execution.get("end_utc") is not None or execution.get("exit_code") is not None:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "running end_utc/exit_code must be null")
        wall = execution.get("wall_seconds")
        if not isinstance(wall, int) or wall < 0:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "running wall_seconds must be a non-negative integer")
        if execution.get("restart_enabled") not in {True, False}:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "restart_enabled must be boolean")
        outputs = manifest.get("outputs")
        snapshots = outputs.get("snapshots") if isinstance(outputs, dict) else None
        if not isinstance(snapshots, dict):
            raise_manifest("MANIFEST_SCHEMA_INVALID", "outputs.snapshots is required")
        if snapshots.get("sha256sums") is not None:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "running sha256sums must be null")
        count = snapshots.get("count")
        if not isinstance(count, int) or count < 0:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "running count must be a non-negative integer")
        actual = count_hdf5(run_dir / "snapshots")
        if actual != count:
            raise_manifest("OUTPUT_COUNT_MISMATCH", f"running count={count} actual={actual}")
        run_log = outputs.get("run_log")
        if run_log is not None:
            if not isinstance(run_log, dict) or run_log.get("path") != "run.log":
                raise_manifest("MANIFEST_SCHEMA_INVALID", "run_log must point to run.log")
            if run_log.get("sha256") is not None:
                raise_manifest("MANIFEST_SCHEMA_INVALID", "running run_log.sha256 must be null")
        for key in ("statistics", "restart", "xmf"):
            entry = outputs.get(key)
            if entry is not None:
                self._check_output_entry(entry, run_dir, result, f"outputs.{key}")
        verification = manifest.get("verification")
        if verification.get("preflight") != "PASS" or verification.get("postflight") != "PENDING":
            raise_manifest("MANIFEST_SCHEMA_INVALID", "running verification must be PASS/PENDING")
        if manifest.get("backup", {}).get("status") != "pending":
            raise_manifest("MANIFEST_SCHEMA_INVALID", "running backup.status must be pending")
        result.check("running_manifest", True, f"snapshots={count}")
        result.accept("PASS", "running manifest passed (uncreated outputs are optional)")

    # ----------------------------------------------------------- completed
    def _validate_completed(self, manifest: dict, result: ValidationResult, run_dir: Path) -> None:
        execution = manifest["execution"]
        if parse_utc(execution.get("start_utc")) is None or parse_utc(execution.get("end_utc")) is None:
            raise_manifest("MANIFEST_FIELD_MISSING", "completed needs start_utc and end_utc")
        if execution.get("exit_code") != 0:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "completed exit_code must be 0")
        if not isinstance(execution.get("wall_seconds"), int) or execution["wall_seconds"] < 0:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "completed wall_seconds must be >= 0")
        outputs = manifest.get("outputs")
        snapshots = outputs.get("snapshots") if isinstance(outputs, dict) else None
        if not isinstance(snapshots, dict):
            raise_manifest("MANIFEST_SCHEMA_INVALID", "outputs.snapshots is required")
        count = snapshots.get("count")
        actual = count_hdf5(run_dir / "snapshots")
        if not isinstance(count, int) or count != actual:
            raise_manifest("OUTPUT_COUNT_MISMATCH", f"completed count={count} actual={actual}")
        if count > 0:
            for label in ("first", "last"):
                value = snapshots.get(label)
                if not isinstance(value, str):
                    raise_manifest("MANIFEST_FIELD_MISSING", f"completed snapshots.{label} is required")
                try:
                    relative = sanitize_relative_path(value, label=f"snapshots.{label}")
                except ValueError as exc:
                    raise_manifest("OUTPUT_OUTSIDE_RUN_DIR", str(exc))
                target = (run_dir / relative).resolve()
                if not is_within(target, run_dir):
                    raise_manifest("OUTPUT_OUTSIDE_RUN_DIR", f"snapshots.{label} escapes RUN_DIR")
                if not target.is_file():
                    raise_manifest("OUTPUT_PATH_UNSAFE", f"snapshots.{label} missing: {value}")
        sums_value = snapshots.get("sha256sums")
        if not isinstance(sums_value, str) or not sums_value:
            raise_manifest("MANIFEST_FIELD_MISSING", "completed snapshots.sha256sums is required")
        try:
            sums_relative = sanitize_relative_path(sums_value, label="snapshots.sha256sums")
        except ValueError as exc:
            raise_manifest("OUTPUT_OUTSIDE_RUN_DIR", str(exc))
        sums_path = (run_dir / sums_relative).resolve()
        if not is_within(sums_path, run_dir):
            raise_manifest("OUTPUT_OUTSIDE_RUN_DIR", "SHA256SUMS escapes RUN_DIR")
        ok, entries, errors = verify_sha256sums(sums_path, run_dir)
        if not ok:
            result.check("SHA256SUMS", False, "; ".join(errors[:5]))
            raise_manifest("OUTPUT_SHA_MISMATCH", "SHA256SUMS verification failed")
        result.check("SHA256SUMS", True, f"entries={len(entries)}")
        # Every .hdf5 snapshot and every required input/output must be listed.
        snapshots_dir = run_dir / "snapshots"
        actual_hdf5 = {p.relative_to(run_dir).as_posix() for p in snapshots_dir.glob("*.hdf5")} if snapshots_dir.is_dir() else set()
        missing = sorted(actual_hdf5 - set(entries))
        if missing:
            raise_manifest("OUTPUT_SHA_MISMATCH", f"SHA256SUMS does not list snapshots: {missing[:5]}")
        result.check("snapshots_in_sums", True, f"listed={len(actual_hdf5)}")
        expected_listed: set[str] = set(actual_hdf5)
        for key in ("yaml", "combined_hdf5"):
            entry = manifest.get("inputs", {}).get(key)
            if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                expected_listed.add(Path(entry["path"]).as_posix())
        expected_listed.add("statistics.txt")
        expected_listed.add("run.log")
        if snapshots_dir.is_dir():
            expected_listed.update(p.relative_to(run_dir).as_posix() for p in snapshots_dir.glob("*.xmf"))
        restart_dir = run_dir / "restart"
        if restart_dir.is_dir():
            expected_listed.update(p.relative_to(run_dir).as_posix() for p in restart_dir.glob("*") if p.is_file())
        missing_required = sorted(expected_listed - set(entries))
        if missing_required:
            raise_manifest("OUTPUT_SHA_MISMATCH", f"SHA256SUMS missing required entries: {missing_required[:5]}")
        result.check("required_in_sums", True, f"required={len(expected_listed)}")
        statistics = outputs.get("statistics")
        if not isinstance(statistics, dict):
            raise_manifest("MANIFEST_FIELD_MISSING", "completed outputs.statistics is required")
        if not self._check_output_entry(statistics, run_dir, result, "outputs.statistics"):
            raise_manifest("OUTPUT_SHA_MISMATCH", "statistics verification failed")
        restart = outputs.get("restart")
        if execution.get("restart_enabled") is True:
            if not isinstance(restart, dict):
                raise_manifest("MANIFEST_FIELD_MISSING", "restart_enabled=true needs outputs.restart")
        if restart is not None:
            self._check_restart(restart, run_dir, result)
        run_log = outputs.get("run_log")
        if run_log is not None:
            if not isinstance(run_log, dict) or not isinstance(run_log.get("sha256"), str):
                raise_manifest("MANIFEST_FIELD_MISSING", "completed run_log needs a sha256")
            if not self._check_output_entry(run_log, run_dir, result, "outputs.run_log"):
                raise_manifest("OUTPUT_SHA_MISMATCH", "run.log verification failed")
            if "run.log" not in entries:
                raise_manifest("OUTPUT_SHA_MISMATCH", "run.log is not listed in SHA256SUMS")
        xmf = outputs.get("xmf")
        if xmf is not None:
            if not self._check_output_entry(xmf, run_dir, result, "outputs.xmf"):
                raise_manifest("OUTPUT_SHA_MISMATCH", "xmf verification failed")
        verification = manifest.get("verification")
        if verification.get("preflight") != "PASS" or verification.get("postflight") != "PASS":
            raise_manifest("MANIFEST_SCHEMA_INVALID", "completed verification must be PASS/PASS")
        result.check("completed_manifest", True, "exit=0, SHA256SUMS, statistics verified")
        result.accept("PASS", "completed manifest passed")

    # -------------------------------------------------------------- failed
    def _validate_failed(self, manifest: dict, result: ValidationResult, run_dir: Path) -> None:
        execution = manifest["execution"]
        if execution.get("start_utc") is not None and parse_utc(execution.get("start_utc")) is None:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "failed start_utc is not ISO-8601")
        if execution.get("end_utc") is not None and parse_utc(execution.get("end_utc")) is None:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "failed end_utc is not ISO-8601")
        failure = manifest.get("failure")
        if not isinstance(failure, dict):
            raise_manifest("MANIFEST_FIELD_MISSING", "failed manifest needs failure")
        if set(failure) != ALLOWED_FAILURE:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "failure fields are invalid")
        if failure.get("kind") not in FAILURE_KINDS:
            raise_manifest("MANIFEST_SCHEMA_INVALID", f"failure.kind invalid: {failure.get('kind')!r}")
        for field in ("code", "message"):
            if not isinstance(failure.get(field), str) or not failure[field]:
                raise_manifest("MANIFEST_SCHEMA_INVALID", f"failure.{field} must be non-empty")
        if parse_utc(failure.get("at_utc")) is None:
            raise_manifest("MANIFEST_SCHEMA_INVALID", "failure.at_utc is not ISO-8601")
        outputs = manifest.get("outputs")
        snapshots = outputs.get("snapshots") if isinstance(outputs, dict) else None
        if not isinstance(snapshots, dict):
            raise_manifest("MANIFEST_SCHEMA_INVALID", "outputs.snapshots is required")
        count = snapshots.get("count")
        actual = count_hdf5(run_dir / "snapshots")
        if not isinstance(count, int) or count != actual:
            raise_manifest("OUTPUT_COUNT_MISMATCH", f"failed count={count} actual={actual}")
        for key in ("statistics", "run_log", "xmf"):
            entry = outputs.get(key)
            if entry is not None:
                if not self._check_output_entry(entry, run_dir, result, f"outputs.{key}"):
                    raise_manifest("OUTPUT_SHA_MISMATCH", f"{key} verification failed")
        restart = outputs.get("restart")
        if restart is not None:
            self._check_restart(restart, run_dir, result)
        verification = manifest.get("verification")
        if verification.get("preflight") != "PASS" or verification.get("postflight") != "FAIL":
            raise_manifest("MANIFEST_SCHEMA_INVALID", "failed verification must be PASS/FAIL")
        result.check("failed_manifest", True, f"failure.kind={failure['kind']}")
        result.accept("PASS", "failed manifest passed")

    # ------------------------------------------------------------- helpers
    def _check_inputs(self, manifest: dict, run_dir: Path, result: ValidationResult) -> bool:
        inputs = manifest.get("inputs")
        if not isinstance(inputs, dict):
            result.check("inputs", False, "not an object")
            return False
        for key in ("yaml", "combined_hdf5", "binary"):
            entry = inputs.get(key)
            if not isinstance(entry, dict):
                result.check(f"inputs.{key}", False, "missing entry")
                return False
            path_value = entry.get("path")
            if not isinstance(path_value, str) or not path_value:
                result.check(f"inputs.{key}.path", False, "missing")
                return False
            if key == "binary":
                if not Path(path_value).is_absolute():
                    result.check("inputs.binary.path", False, "binary must be an absolute path")
                    return False
                target = Path(path_value).resolve()
                if not target.is_file():
                    result.check("inputs.binary.exists", False, str(target))
                    return False
                if not os.access(target, os.X_OK):
                    result.check("inputs.binary.executable", False, str(target))
                    return False
            else:
                try:
                    relative = sanitize_relative_path(path_value, label=f"inputs.{key}.path")
                except ValueError as exc:
                    result.check(f"inputs.{key}.path", False, str(exc))
                    return False
                target = (run_dir / relative).resolve()
                if not is_within(target, run_dir):
                    result.check(f"inputs.{key}.path", False, "outside RUN_DIR")
                    return False
                if not target.is_file():
                    result.check(f"inputs.{key}.exists", False, str(target))
                    return False
            if not is_sha256(entry.get("sha256")):
                result.check(f"inputs.{key}.sha256", False, "missing or malformed")
                return False
            actual = sha256_file(target)
            if actual != entry["sha256"].lower():
                result.check(f"inputs.{key}.sha256", False, f"expected={entry['sha256']} actual={actual}")
                return False
            if "size_bytes" in entry and entry["size_bytes"] != target.stat().st_size:
                result.check(f"inputs.{key}.size_bytes", False, "size mismatch")
                return False
            result.check(f"inputs.{key}", True, "verified")
        return True

    def _check_output_entry(self, entry: Any, run_dir: Path, result: ValidationResult, label: str) -> bool:
        if not isinstance(entry, dict):
            result.check(label, False, "not an object")
            return False
        if set(entry) - {"path", "sha256", "size_bytes"}:
            result.check(label, False, f"unexpected keys: {sorted(set(entry) - {'path', 'sha256', 'size_bytes'})}")
            return False
        path_value = entry.get("path")
        try:
            relative = sanitize_relative_path(path_value, label=label)
        except ValueError as exc:
            raise_manifest("OUTPUT_OUTSIDE_RUN_DIR", str(exc))
        target = (run_dir / relative).resolve()
        if not is_within(target, run_dir):
            raise_manifest("OUTPUT_OUTSIDE_RUN_DIR", f"{label} resolves outside RUN_DIR: {target}")
        if not target.is_file():
            result.check(f"{label}.exists", False, str(target))
            return False
        if not is_sha256(entry.get("sha256")):
            result.check(f"{label}.sha256", False, "missing or malformed")
            return False
        actual = sha256_file(target)
        if actual != entry["sha256"].lower():
            result.check(f"{label}.sha256", False, f"expected={entry['sha256']} actual={actual}")
            return False
        if "size_bytes" in entry:
            if entry["size_bytes"] != target.stat().st_size:
                result.check(f"{label}.size_bytes", False, "size mismatch")
                return False
        result.check(label, True, "verified")
        return True

    def _check_restart(self, restart: dict, run_dir: Path, result: ValidationResult) -> bool:
        count = restart.get("count")
        files = restart.get("files")
        if not isinstance(count, int) or count < 0 or not isinstance(files, list) or count != len(files):
            result.check("outputs.restart", False, "count/files invalid")
            return False
        for index, entry in enumerate(files):
            if not self._check_output_entry(entry, run_dir, result, f"outputs.restart.files[{index}]"):
                return False
        result.check("outputs.restart", True, f"verified={count}")
        return True


def raise_manifest(code: str, message: str) -> None:
    raise ManifestError(code, message)


# ------------------------------------------------------------------- writer
class ManifestWriter:
    def __init__(self, *, operator: str = "t8-run-guard") -> None:
        self.operator = operator

    def write_running(self, path: Path, manifest: dict) -> str:
        if path.exists():
            raise ManifestError("RUNNING_MANIFEST_EXISTS", f"manifest already exists: {path}")
        return atomic_write_json_exclusive(path, manifest)

    def write_final(self, path: Path, manifest: dict) -> str:
        status = manifest.get("execution", {}).get("status")
        if status not in {"completed", "failed"}:
            raise ManifestError("INVALID_TRANSITION", "write_final only accepts completed or failed")
        if path.exists():
            existing, error = load_json(path)
            if error:
                raise ManifestError("INVALID_JSON", f"existing manifest is invalid: {error}")
            existing_status = existing.get("execution", {}).get("status") if isinstance(existing, dict) else None
            if existing_status == "completed":
                raise ManifestError("COMPLETED_IMMUTABLE", "completed manifest is immutable")
            if existing_status == "failed":
                raise ManifestError("FAILED_IMMUTABLE", "failed manifest is immutable")
            if existing_status != "running":
                raise ManifestError("INVALID_TRANSITION", f"cannot finalize from {existing_status!r}")
        return atomic_write_json(path, manifest, fault_key="manifest_finalize_enospc")
