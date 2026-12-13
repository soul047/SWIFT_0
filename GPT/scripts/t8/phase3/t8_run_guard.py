#!/usr/bin/env python3
"""T8 Phase 3 RUN guard.

One entry point for the atomic RUN lifecycle:
  bootstrap -> reserve -> per-RUN lock -> mkdir -> running manifest ->
  registry running -> execute -> SHA256SUMS -> completed/failed manifest ->
  registry finalize.

Safety rules are enforced here, not in argparse defaults:
  --force / -f / --force=true are rejected before any action.
  --allow-empty-existing is removed.
  RUN_DIR is created with os.mkdir(exist_ok=False); empty directories are not
  reused. completed/failed manifests are immutable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from t8_common3 import (
    ValidationResult,
    atomic_write_json,
    atomic_write_json_exclusive,
    count_hdf5,
    disk_free_bytes,
    is_run_id,
    is_sha256,
    is_within,
    load_json,
    min_free_bytes_from_env,
    sha256_file,
    utc_now,
    write_json_stdout,
)
from t8_lock import LockError, RunLock, inspect_lock
from t8_manifest import (
    ManifestError,
    ManifestValidator3,
    ManifestWriter,
    build_completed,
    build_failed,
    build_running,
    collect_git_info,
    collect_environment,
    verify_sha256sums,
    write_sha256sums,
)
from t8_pathguard import PathGuardError, validate_run_paths
from t8_registry import RegistryError, RegistryStore

EXIT_PASS = 0
EXIT_REJECT = 2
EXIT_ERROR = 3
EXIT_RUN_FAILED = 4


def _reject(code: str, message: str, *, details: dict | None = None, exit_code: int = EXIT_REJECT) -> int:
    payload = {
        "decision": "REJECT",
        "passed": False,
        "code": code,
        "message": message,
        "details": details or {},
    }
    write_json_stdout(payload)
    return exit_code


def _accept(code: str, message: str, *, details: dict | None = None) -> int:
    payload = {
        "decision": "PASS",
        "passed": True,
        "code": code,
        "message": message,
        "details": details or {},
    }
    write_json_stdout(payload)
    return EXIT_PASS


def _force_scan(argv: list[str]) -> int | None:
    for arg in argv:
        if arg in {"--force", "-f"} or arg.startswith("--force="):
            return _reject("FORCE_NOT_ALLOWED", "--force is forbidden; use a new RUN_ID")
        if arg == "--allow-empty-existing":
            return _reject("OPTION_REMOVED", "--allow-empty-existing was removed in Phase 3")
    return None


def _store(args: argparse.Namespace) -> RegistryStore:
    return RegistryStore(
        Path(args.registry),
        lock_timeout=getattr(args, "registry_lock_timeout", 10.0),
        operator=getattr(args, "operator", "t8-run-guard"),
    )


# --------------------------------------------------------------- input model
def load_inputs(path: Path) -> tuple[dict, str | None]:
    inputs, error = load_json(path)
    if error:
        return {}, error
    if not isinstance(inputs, dict):
        return {}, "inputs JSON must be an object"
    for key in ("yaml", "combined_hdf5", "binary"):
        entry = inputs.get(key)
        if not isinstance(entry, dict):
            return {}, f"inputs.{key} is missing"
        if not isinstance(entry.get("path"), str) or not entry["path"]:
            return {}, f"inputs.{key}.path is missing"
        if not is_sha256(entry.get("sha256")):
            return {}, f"inputs.{key}.sha256 is invalid"
    return inputs, None


def verify_inputs(inputs: dict, *, run_dir: Path | None = None) -> tuple[dict, str | None]:
    """Verify source inputs; return normalized entries for the manifest."""
    normalized: dict[str, dict] = {}
    for key in ("yaml", "combined_hdf5", "binary"):
        entry = inputs[key]
        source = Path(entry["path"]).expanduser()
        if key == "binary":
            if not source.is_absolute():
                return {}, "inputs.binary.path must be absolute"
            resolved = source.resolve()
            if not resolved.is_file():
                return {}, f"inputs.binary does not exist: {resolved}"
            if not os.access(resolved, os.X_OK):
                return {}, f"inputs.binary is not executable: {resolved}"
        else:
            resolved = source.resolve()
            if not resolved.is_file():
                return {}, f"inputs.{key} does not exist: {resolved}"
        actual = sha256_file(resolved)
        if actual != entry["sha256"].lower():
            return {}, f"inputs.{key}.sha256 mismatch: expected={entry['sha256']} actual={actual}"
        if "size_bytes" in entry and entry["size_bytes"] != resolved.stat().st_size:
            return {}, f"inputs.{key}.size_bytes mismatch"
        normalized[key] = {
            "source_path": str(resolved),
            "path": str(source) if key == "binary" else resolved.name,
            "sha256": actual,
            "size_bytes": resolved.stat().st_size,
        }
        if key == "binary":
            normalized[key]["resolved_path"] = os.path.realpath(str(resolved))
    names = [normalized["yaml"]["path"], normalized["combined_hdf5"]["path"]]
    if names[0] == names[1]:
        return {}, "inputs.yaml and inputs.combined_hdf5 have the same basename"
    for reserved in ("run_manifest.json", "SHA256SUMS", "run.log"):
        if reserved in names:
            return {}, f"input basename collides with reserved output: {reserved}"
    return normalized, None


def _copy_inputs_to_run_dir(normalized: dict, run_dir: Path) -> tuple[dict, str | None]:
    copied: dict[str, dict] = {}
    for key in ("yaml", "combined_hdf5"):
        entry = dict(normalized[key])
        target = run_dir / entry["path"]
        if target.exists():
            return {}, f"input copy already exists: {target}"
        try:
            if os.environ.get("T8_FAULT_INJECT") == "input_copy_fail":
                raise OSError("injected input copy failure")
            shutil.copyfile(entry["source_path"], target)
        except OSError as exc:
            return {}, f"cannot copy inputs.{key}: {exc}"
        actual = sha256_file(target)
        if actual != entry["sha256"]:
            return {}, f"copied inputs.{key} SHA changed"
        entry["path"] = entry["path"]
        entry["size_bytes"] = target.stat().st_size
        copied[key] = entry
    copied["binary"] = dict(normalized["binary"])
    return copied, None


def _make_command(args: argparse.Namespace, inputs: dict) -> tuple[str, list[str]]:
    argv = shlex.split(args.command_args) if getattr(args, "command_args", "") else []
    binary = inputs["binary"]["path"]
    display = " ".join([binary, *argv])
    return display, argv


def _validate_paths(
    *,
    args: argparse.Namespace,
    inputs: dict,
    run_dir: Path,
    runs_root: Path,
) -> dict[str, int]:
    allowed_inputs = [
        Path(inputs[key]["source_path"])
        for key in ("yaml", "combined_hdf5", "binary")
        if isinstance(inputs.get(key), dict) and inputs[key].get("source_path")
    ]
    return validate_run_paths(
        yaml_path=Path(inputs["yaml"]["source_path"]),
        command_args=getattr(args, "command_args", ""),
        run_dir=run_dir,
        allowed_inputs=allowed_inputs,
        runs_root=runs_root,
    )


# ------------------------------------------------------------------ commands
def cmd_bootstrap(args: argparse.Namespace) -> int:
    runs_root = Path(args.runs_root).expanduser()
    if not runs_root.exists() or not runs_root.is_dir():
        return _reject("RUNS_ROOT_MISSING", f"RUNS_ROOT must already exist: {runs_root}")
    store = _store(args)
    try:
        registry = store.bootstrap()
    except RegistryError as exc:
        return _reject(exc.code, exc.message)
    return _accept("BOOTSTRAPPED", "empty registry created with explicit bootstrap", details={
        "registry": str(store.registry_path),
        "revision": registry["revision"],
        "runs_root": str(runs_root.resolve()),
    })


def cmd_reserve(args: argparse.Namespace) -> int:
    if not is_run_id(args.run_id):
        return _reject("INVALID_RUN_ID", f"not a canonical RUN_ID: {args.run_id!r}")
    inputs, error = load_inputs(Path(args.inputs_json))
    if error:
        return _reject("INPUTS_INVALID", error)
    normalized, error = verify_inputs(inputs)
    if error:
        return _reject("INPUT_INVALID", error)
    command, _ = _make_command(args, normalized)
    runs_root = Path(args.runs_root).expanduser()
    try:
        path_details = _validate_paths(
            args=args,
            inputs=normalized,
            run_dir=runs_root / args.run_id,
            runs_root=runs_root,
        )
    except PathGuardError as exc:
        return _reject(exc.code, exc.message)
    notes = args.notes or ""
    if runs_root.is_symlink():
        notes = (notes + "; " if notes else "") + f"runs_root_resolved={runs_root.resolve()}"
    store = _store(args)
    try:
        reserved = store.reserve(
            run_id=args.run_id,
            stage=args.stage,
            body=args.body,
            inputs=normalized,
            command=command,
            cwd=str((Path(args.runs_root) / args.run_id).resolve()),
            restart_enabled=args.restart_enabled,
            aliases=args.alias,
            notes=notes or None,
        )
    except RegistryError as exc:
        return _reject(exc.code, exc.message)
    return _accept("RESERVED", "planned reservation recorded", details={
        "run_id": args.run_id,
        "planned_path": reserved["planned_path"],
        "planned_sha256": reserved["planned_sha256"],
        "registry_revision": reserved["registry"]["revision"],
        "token": reserved["token"],
        "path_guard": path_details,
    })


def cmd_run(args: argparse.Namespace) -> int:
    run_id = args.run_id
    if not is_run_id(run_id):
        return _reject("INVALID_RUN_ID", f"not a canonical RUN_ID: {run_id!r}")
    runs_root = Path(args.runs_root).expanduser()
    if not runs_root.exists() or not runs_root.is_dir():
        return _reject("RUNS_ROOT_MISSING", f"RUNS_ROOT must already exist: {runs_root}")
    if runs_root.is_symlink():
        pass  # allowed; realpath is recorded below
    resolved_root = runs_root.resolve()
    run_dir = runs_root / run_id
    if run_dir.is_symlink():
        return _reject("RUN_DIR_IS_SYMLINK", f"RUN_DIR is a symlink: {run_dir}")
    if run_dir.exists():
        return _reject("RUN_DIR_EXISTS", f"RUN_DIR already exists (empty or not): {run_dir}")
    if run_dir.parent.resolve() != resolved_root:
        return _reject("RUN_DIR_OUTSIDE_ROOT", "RUN_DIR must be a direct child of RUNS_ROOT")

    try:
        min_free = args.min_free_bytes if args.min_free_bytes is not None else min_free_bytes_from_env()
    except ValueError as exc:
        return _reject("MIN_FREE_INVALID", str(exc))
    if min_free <= 0:
        return _reject("MIN_FREE_INVALID", "minimum free bytes must be > 0")
    free = disk_free_bytes(resolved_root)
    if free < min_free:
        return _reject(
            "DISK_SPACE_LOW",
            f"free={free} bytes < required={min_free} bytes; SWIFT not started",
        )

    inputs, error = load_inputs(Path(args.inputs_json))
    if error:
        return _reject("INPUTS_INVALID", error)
    normalized, error = verify_inputs(inputs)
    if error:
        return _reject("INPUT_INVALID", error)
    try:
        path_details = _validate_paths(
            args=args,
            inputs=normalized,
            run_dir=run_dir,
            runs_root=runs_root,
        )
    except PathGuardError as exc:
        return _reject(exc.code, exc.message)
    binary_sha_before = normalized["binary"]["sha256"]
    command, command_argv = _make_command(args, normalized)
    run_notes = _binary_note(normalized)
    if runs_root.is_symlink():
        run_notes += f"; runs_root_resolved={resolved_root}"

    store = _store(args)
    try:
        reserved = store.reserve(
            run_id=run_id,
            stage=args.stage,
            body=args.body,
            inputs=normalized,
            command=command,
            cwd=str(run_dir.resolve()),
            restart_enabled=args.restart_enabled,
            aliases=args.alias,
            notes=run_notes,
        )
    except RegistryError as exc:
        return _reject(exc.code, exc.message)

    lock = RunLock(store.locks_dir, run_id, operator=args.operator)
    try:
        lock.acquire()
    except LockError as exc:
        return _reject(exc.code, exc.message, details={"planned_path": reserved["planned_path"]})

    try:
        os.mkdir(run_dir, 0o700)
    except FileExistsError:
        try:
            lock.release()
        except LockError:
            pass
        return _reject("RUN_DIR_EXISTS", f"RUN_DIR appeared after preflight: {run_dir}")
    except OSError as exc:
        try:
            lock.release()
        except LockError:
            pass
        return _reject("RUN_DIR_CREATE_FAILED", f"cannot create RUN_DIR: {exc}")

    planned_event = reserved["planned_manifest"]["status_history"][0]
    copied, error = _copy_inputs_to_run_dir(normalized, run_dir)
    if error:
        _write_early_failure(store, lock, run_id, run_dir, reserved, copied, command,
                             "disk_full" if "No space" in error else "other", "INPUT_COPY_FAILED", error)
        return _reject("INPUT_COPY_FAILED", error, details={"run_dir": str(run_dir)})

    try:
        # Re-check both the copied YAML and the command arguments. A command
        # that pointed at the verified source YAML before mkdir must now point
        # at the copied YAML with the same basename; a different YAML is a
        # hard failure, not a warning.
        validate_run_paths(
            yaml_path=run_dir / copied["yaml"]["path"],
            command_args=getattr(args, "command_args", ""),
            run_dir=run_dir,
            allowed_inputs=[
                *[Path(copied[key]["source_path"]) for key in ("yaml", "combined_hdf5", "binary")],
                *[run_dir / copied[key]["path"] for key in ("yaml", "combined_hdf5")],
            ],
            runs_root=runs_root,
        )
    except PathGuardError as exc:
        _write_early_failure(
            store, lock, run_id, run_dir, reserved, copied, command,
            "other", exc.code, exc.message,
        )
        return _reject(exc.code, exc.message, details={"run_dir": str(run_dir)})

    running_manifest = build_running(
        run_id=run_id,
        stage=args.stage,
        body=args.body,
        aliases=args.alias,
        inputs=copied,
        command=command,
        cwd=str(run_dir),
        run_dir=run_dir,
        restart_enabled=args.restart_enabled,
        pid=os.getpid(),
        start_utc=utc_now(),
        planned_event=planned_event,
        operator=args.operator,
        git=collect_git_info(Path(args.project_root) if args.project_root else None),
        environment=collect_environment(args.swift_version),
        notes=run_notes,
    )
    manifest_path = run_dir / "run_manifest.json"
    try:
        ManifestWriter(operator=args.operator).write_running(manifest_path, running_manifest)
    except (ManifestError, OSError) as exc:
        # mkdir succeeded but the running manifest did not. Keep the empty
        # RUN_DIR and the lock as evidence; never delete or reuse it.
        return _reject(
            "RUNNING_MANIFEST_WRITE_FAILED",
            f"{type(exc).__name__}: {exc}; RUN_DIR preserved for manual review",
            details={"run_dir": str(run_dir), "lock": str(lock.path)},
        )

    try:
        store.mark_running(
            run_id=run_id,
            token=reserved["token"],
            run_dir=str(run_dir),
            manifest_path=str(manifest_path),
            manifest_sha256=sha256_file(manifest_path),
            started_utc=running_manifest["execution"]["start_utc"],
        )
    except RegistryError as exc:
        return _reject(
            "REGISTRY_UPDATE_FAILED",
            f"{exc.code}: {exc.message}; SWIFT not started; RUN_DIR preserved",
            details={"run_dir": str(run_dir), "lock": str(lock.path)},
        )

    def _record_start_failure(code: str, message: str) -> int:
        failed = build_failed(
            run_id=run_id,
            stage=args.stage,
            body=args.body,
            aliases=args.alias,
            inputs=copied,
            command=command,
            run_dir=run_dir,
            restart_enabled=args.restart_enabled,
            pid=None,
            start_utc=running_manifest["execution"]["start_utc"],
            end_utc=utc_now(),
            wall_seconds=0,
            exit_code=None,
            signal_name=None,
            failure_kind="other",
            failure_code=code,
            failure_message=message,
            planned_event=planned_event,
            running_event=running_manifest["status_history"][1],
            operator=args.operator,
            git=collect_git_info(Path(args.project_root) if args.project_root else None),
            environment=collect_environment(args.swift_version),
            notes=run_notes,
        )
        ManifestWriter(operator=args.operator).write_final(manifest_path, failed)
        registry = store.finalize(
            run_id=run_id,
            status="failed",
            manifest_path=str(manifest_path),
            manifest_sha256=sha256_file(manifest_path),
            sha256sums_path=None,
            data_status="unknown",
            ended_utc=failed["execution"]["end_utc"],
            reason=f"other: {code}",
        )
        _safe_release(lock)
        payload = {
            "decision": "FAILED",
            "passed": False,
            "code": code,
            "message": failed["failure"]["message"],
            "details": {
                "run_id": run_id,
                "run_dir": str(run_dir),
                "manifest": str(manifest_path),
                "registry_revision": registry["revision"],
            },
        }
        write_json_stdout(payload)
        return EXIT_RUN_FAILED

    # The binary must be identical at manifest time and immediately before
    # Popen. A symlink target swap in this window aborts without executing.
    try:
        pre_exec_delay = float(os.environ.get("T8_PRE_EXEC_DELAY", "0") or 0)
    except ValueError:
        pre_exec_delay = 0.0
    if pre_exec_delay > 0:
        time.sleep(pre_exec_delay)
    pre_exec_sha = sha256_file(Path(copied["binary"]["path"]).resolve())
    if pre_exec_sha != binary_sha_before:
        return _record_start_failure(
            "BINARY_CHANGED_BEFORE_START",
            f"binary SHA changed before start: manifest={binary_sha_before} now={pre_exec_sha}",
        )

    try:
        binary_fd, binary_identity = open_verified_binary(
            Path(copied["binary"]["path"]),
            binary_sha_before,
        )
    except BinaryGuardError as exc:
        return _record_start_failure(exc.code, exc.message)

    try:
        execution = _execute(
            binary=Path(copied["binary"]["path"]),
            binary_fd=binary_fd,
            binary_identity=binary_identity,
            argv=command_argv,
            run_dir=run_dir,
            command=command,
            timeout=args.timeout,
            kill_on_timeout=args.kill_on_timeout,
            timeout_grace_seconds=args.timeout_grace_seconds,
            stall_warning_seconds=args.stall_warning_seconds,
            heartbeat_seconds=args.heartbeat_seconds,
            monitor_interval_seconds=args.monitor_interval_seconds,
            operator=args.operator,
        )
    except BinaryGuardError as exc:
        return _record_start_failure(exc.code, exc.message)

    binary_after = execution.get("binary_identity_after")
    binary_changed = bool(execution.get("binary_identity_changed"))
    binary_after_sha = binary_after.get("sha256") if isinstance(binary_after, dict) else None
    snapshot_count = count_hdf5(run_dir / "snapshots")
    failure_kind = None
    failure_code = None
    failure_message = None
    if binary_changed:
        failure_kind, failure_code, failure_message = (
            "other",
            "BINARY_CHANGED",
            f"binary SHA changed during run: before={binary_sha_before} after={binary_after_sha}",
        )
    elif execution["timed_out"] and execution["kill_requested"]:
        failure_kind, failure_code, failure_message = (
            "other",
            "TIMEOUT",
            f"process exceeded timeout {args.timeout}s and was terminated after explicit --kill-on-timeout",
        )
    elif execution["exit_code"] == 28:
        failure_kind, failure_code, failure_message = (
            "disk_full",
            "ENOSPC",
            "process exited 28 (ENOSPC); partial outputs preserved",
        )
    elif execution["exit_code"] != 0:
        if execution["signal"] is not None:
            failure_kind, failure_code, failure_message = (
                "aborted",
                f"SIGNAL_{execution['signal']}",
                f"process terminated by {execution['signal']}",
            )
        else:
            failure_kind, failure_code, failure_message = (
                "crash",
                "NONZERO_EXIT",
                f"process exited {execution['exit_code']}",
            )

    if failure_kind is None:
        statistics = run_dir / "statistics.txt"
        restart_dir = run_dir / "restart"
        restart_files = sorted(p for p in restart_dir.glob("*") if p.is_file()) if restart_dir.is_dir() else []
        if not statistics.is_file():
            failure_kind, failure_code, failure_message = (
                "other",
                "STATISTICS_MISSING",
                "exit 0 but statistics.txt is missing; completed refused",
            )
        elif args.restart_enabled and not restart_files:
            failure_kind, failure_code, failure_message = (
                "restart_error",
                "RESTART_MISSING",
                "restart_enabled=true but no restart files; completed refused",
            )

    if failure_kind is None:
        try:
            sums_path, _entries = write_sha256sums(run_dir, copied, include_run_log=True)
            ok, _entries, errors = verify_sha256sums(sums_path, run_dir)
            if not ok:
                raise ManifestError("OUTPUT_SHA_MISMATCH", "; ".join(errors[:5]))
        except (ManifestError, OSError) as exc:
            failure_kind, failure_code, failure_message = (
                "sha_mismatch",
                "SHA256SUMS_FAILED",
                f"{type(exc).__name__}: {exc}",
            )

    if failure_kind is None:
        completed = build_completed(
            run_id=run_id,
            stage=args.stage,
            body=args.body,
            aliases=args.alias,
            inputs=copied,
            command=command,
            run_dir=run_dir,
            restart_enabled=args.restart_enabled,
            pid=execution["pid"],
            start_utc=running_manifest["execution"]["start_utc"],
            end_utc=execution["end_utc"],
            wall_seconds=execution["wall_seconds"],
            monitor=execution["monitor"],
            planned_event=planned_event,
            running_event=running_manifest["status_history"][1],
            operator=args.operator,
            git=collect_git_info(Path(args.project_root) if args.project_root else None),
            environment=collect_environment(args.swift_version),
            notes=run_notes,
        )
        try:
            ManifestWriter(operator=args.operator).write_final(manifest_path, completed)
        except OSError as exc:
            # Preserve the running manifest; do not pretend completion.
            return _reject(
                "MANIFEST_WRITE_FAILED",
                f"{type(exc).__name__}: {exc}; running manifest preserved",
                details={"run_dir": str(run_dir), "manifest": str(manifest_path)},
                exit_code=EXIT_RUN_FAILED,
            )
        try:
            registry = store.finalize(
                run_id=run_id,
                status="completed",
                manifest_path=str(manifest_path),
                manifest_sha256=sha256_file(manifest_path),
                sha256sums_path=str(sums_path),
                data_status="intact",
                ended_utc=execution["end_utc"],
                reason="exit 0 and SHA256SUMS verified",
            )
        except RegistryError as exc:
            return _reject(
                "REGISTRY_FINALIZE_FAILED",
                f"{exc.code}: {exc.message}; manifest is authoritative, manual resync required",
                details={"run_dir": str(run_dir), "manifest": str(manifest_path)},
                exit_code=EXIT_RUN_FAILED,
            )
        _safe_release(lock)
        return _accept("COMPLETED", "run completed and registry finalized", details={
            "run_id": run_id,
            "run_dir": str(run_dir),
            "manifest": str(manifest_path),
            "manifest_sha256": sha256_file(manifest_path),
            "sha256sums": str(sums_path),
            "exit_code": 0,
            "wall_seconds": execution["wall_seconds"],
            "snapshots": snapshot_count,
            "registry_revision": registry["revision"],
        })

    # Failure path: write a failed manifest, preserve partial outputs.
    failed = build_failed(
        run_id=run_id,
        stage=args.stage,
        body=args.body,
        aliases=args.alias,
        inputs=copied,
        command=command,
        run_dir=run_dir,
        restart_enabled=args.restart_enabled,
        pid=execution["pid"],
        start_utc=running_manifest["execution"]["start_utc"],
        end_utc=execution["end_utc"],
        wall_seconds=execution["wall_seconds"],
        monitor=execution["monitor"],
        exit_code=execution["exit_code"],
        signal_name=execution["signal"],
        failure_kind=failure_kind,
        failure_code=failure_code,
        failure_message=failure_message,
        planned_event=planned_event,
        running_event=running_manifest["status_history"][1],
        operator=args.operator,
        git=collect_git_info(Path(args.project_root) if args.project_root else None),
        environment=collect_environment(args.swift_version),
        notes=run_notes,
    )
    try:
        ManifestWriter(operator=args.operator).write_final(manifest_path, failed)
    except OSError as exc:
        return _reject(
            "MANIFEST_WRITE_FAILED",
            f"{type(exc).__name__}: {exc}; running manifest preserved",
            details={"run_dir": str(run_dir), "manifest": str(manifest_path)},
            exit_code=EXIT_RUN_FAILED,
        )
    data_status = "partial" if snapshot_count > 0 else "unknown"
    try:
        registry = store.finalize(
            run_id=run_id,
            status="failed",
            manifest_path=str(manifest_path),
            manifest_sha256=sha256_file(manifest_path),
            sha256sums_path=None,
            data_status=data_status,
            ended_utc=execution["end_utc"] or utc_now(),
            reason=f"{failure_kind}: {failure_code}",
        )
    except RegistryError as exc:
        return _reject(
            "REGISTRY_FINALIZE_FAILED",
            f"{exc.code}: {exc.message}; failed manifest is authoritative, manual resync required",
            details={"run_dir": str(run_dir), "manifest": str(manifest_path)},
            exit_code=EXIT_RUN_FAILED,
        )
    _safe_release(lock)
    payload = {
        "decision": "FAILED",
        "passed": False,
        "code": failure_code,
        "message": failure_message,
        "details": {
            "run_id": run_id,
            "run_dir": str(run_dir),
            "manifest": str(manifest_path),
            "exit_code": execution["exit_code"],
            "signal": execution["signal"],
            "wall_seconds": execution["wall_seconds"],
            "snapshots": snapshot_count,
            "registry_revision": registry["revision"],
        },
    }
    write_json_stdout(payload)
    return EXIT_RUN_FAILED


def _write_early_failure(
    store: RegistryStore,
    lock: RunLock,
    run_id: str,
    run_dir: Path,
    reserved: dict,
    inputs: dict,
    command: str,
    kind: str,
    code: str,
    message: str,
) -> None:
    """Best-effort failed manifest before execution starts."""
    try:
        planned_event = reserved["planned_manifest"]["status_history"][0]
        failed = build_failed(
            run_id=run_id,
            stage=reserved["planned_manifest"]["stage"],
            body=reserved["planned_manifest"]["body"],
            aliases=reserved["planned_manifest"]["aliases"],
            manifest_scope="early_failure",
            inputs=inputs,
            command=command,
            run_dir=run_dir,
            restart_enabled=reserved["planned_manifest"]["execution"]["restart_enabled"],
            pid=None,
            start_utc=None,
            end_utc=utc_now(),
            wall_seconds=None,
            exit_code=None,
            signal_name=None,
            failure_kind=kind,
            failure_code=code,
            failure_message=message,
            planned_event=planned_event,
            running_event=None,
            operator="t8-run-guard",
        )
        manifest_path = run_dir / "run_manifest.json"
        ManifestWriter().write_final(manifest_path, failed)
        store.finalize(
            run_id=run_id,
            status="failed",
            manifest_path=str(manifest_path),
            manifest_sha256=sha256_file(manifest_path),
            sha256sums_path=None,
            data_status="unknown",
            ended_utc=utc_now(),
            reason=f"{kind}: {code}",
            manifest_scope="early_failure",
        )
    except Exception:
        pass
    _safe_release(lock)


def _safe_release(lock: RunLock) -> None:
    try:
        lock.release()
    except LockError:
        pass


def _binary_note(inputs: dict) -> str:
    binary = inputs.get("binary", {})
    resolved = binary.get("resolved_path")
    if resolved and resolved != binary.get("path"):
        return f"binary_resolved={resolved}"
    return "binary_resolved=" + str(binary.get("path", "unknown"))


def _proc_io(pid: int) -> tuple[int, int]:
    try:
        text = Path(f"/proc/{pid}/io").read_text(encoding="utf-8")
    except OSError:
        return 0, 0
    values: dict[str, int] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, raw = line.split(":", 1)
        try:
            values[key.strip()] = int(raw.strip())
        except ValueError:
            continue
    return values.get("read_bytes", 0), values.get("write_bytes", 0)


def _proc_cpu_seconds(pid: int) -> float:
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return 0.0
    close = text.rfind(")")
    if close < 0:
        return 0.0
    fields = text[close + 2 :].split()
    if len(fields) < 15:
        return 0.0
    try:
        ticks = int(fields[13]) + int(fields[14])
        hz = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
        return round(ticks / hz, 3)
    except (ValueError, KeyError, OSError):
        return 0.0


def _log_state(path: Path) -> tuple[int, float]:
    try:
        stat = path.stat()
        return stat.st_size, max(0.0, time.time() - stat.st_mtime)
    except OSError:
        return 0, 0.0


def _append_jsonl(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _write_stall_evidence(run_dir: Path, payload: dict) -> None:
    path = run_dir / "diagnostics" / "guard_stall.json"
    if path.exists():
        return
    try:
        log_tail = (run_dir / "run.log").read_text(encoding="utf-8", errors="replace").splitlines()[-20:]
    except OSError:
        log_tail = []
    atomic_write_json(path, {**payload, "run_log_tail": log_tail})


class BinaryGuardError(Exception):
    """A binary identity violation detected before execution."""

    def __init__(self, code: str, message: str, identity: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.identity = identity or {}


def _identity_from_stat(st: os.stat_result) -> dict:
    return {
        "st_dev": int(st.st_dev),
        "st_ino": int(st.st_ino),
        "size_bytes": int(st.st_size),
        "mtime_ns": int(st.st_mtime_ns),
        "mode": int(st.st_mode),
    }


def _hash_open_fd(fd: int) -> str:
    digest = hashlib.sha256()
    os.lseek(fd, 0, os.SEEK_SET)
    while True:
        chunk = os.read(fd, 1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
    os.lseek(fd, 0, os.SEEK_SET)
    return digest.hexdigest()


def open_verified_binary(path: Path, expected_sha256: str) -> tuple[int, dict]:
    """Open the exact binary inode that will be executed.

    The returned descriptor is passed to the child. The path is only used for
    audit/diagnostics; execution itself uses /proc/self/fd/N (or /dev/fd/N),
    so a path replacement between this check and Popen cannot swap the binary.
    """
    fd: int | None = None
    try:
        fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
        st = os.fstat(fd)
        identity = _identity_from_stat(st)
        if not stat.S_ISREG(st.st_mode):
            raise BinaryGuardError(
                "BINARY_NOT_REGULAR",
                f"binary is not a regular file: {path}",
                identity,
            )
        actual = _hash_open_fd(fd)
        identity["sha256"] = actual
        if actual != expected_sha256:
            raise BinaryGuardError(
                "BINARY_CHANGED_BEFORE_START",
                f"binary SHA changed before start: manifest={expected_sha256} now={actual}",
                identity,
            )
        return fd, identity
    except BinaryGuardError:
        if fd is not None:
            os.close(fd)
        raise
    except OSError as exc:
        if fd is not None:
            os.close(fd)
        raise BinaryGuardError(
            "BINARY_OPEN_FAILED",
            f"cannot open binary for execution: {type(exc).__name__}: {exc}",
        ) from exc


def binary_state(path: Path) -> dict | None:
    """Return current path identity + SHA, or None if the path vanished."""
    try:
        st = path.stat()
        if not stat.S_ISREG(st.st_mode):
            return None
        identity = _identity_from_stat(st)
        identity["sha256"] = sha256_file(path)
        return identity
    except OSError:
        return None


def _fd_exec_path(fd: int) -> str:
    if Path("/proc/self/fd").is_dir():
        return f"/proc/self/fd/{fd}"
    if Path("/dev/fd").is_dir():
        return f"/dev/fd/{fd}"
    raise BinaryGuardError("BINARY_FD_EXEC_UNSUPPORTED", "neither /proc/self/fd nor /dev/fd is available")


def _execute(
    *,
    binary: Path,
    binary_fd: int,
    binary_identity: dict,
    argv: list[str],
    run_dir: Path,
    command: str,
    timeout: int | None,
    kill_on_timeout: bool,
    timeout_grace_seconds: float,
    stall_warning_seconds: float,
    heartbeat_seconds: float,
    monitor_interval_seconds: float,
    operator: str,
) -> dict:
    """Execute one child while recording heartbeat/progress diagnostics.

    No automatic timeout is applied unless the caller passes both a timeout
    and --kill-on-timeout. A timeout without that flag only raises a
    suspected_stall signal; it never terminates a long-running simulation.
    """
    log_path = run_dir / "run.log"
    diagnostics = run_dir / "diagnostics"
    diagnostics.mkdir(parents=True, exist_ok=True)
    heartbeat_path = diagnostics / "guard_heartbeat.jsonl"
    summary_path = diagnostics / "guard_summary.json"
    received: dict[str, str | None] = {"signal": None}
    try:
        log = log_path.open("a", encoding="utf-8", buffering=1)
    except OSError:
        os.close(binary_fd)
        raise
    start_wall = time.time()
    start_monotonic = time.monotonic()
    start_utc = utc_now()
    monitor: dict[str, Any] = {
        "heartbeat_utc": start_utc,
        "last_progress_utc": start_utc,
        "last_progress_source": "start",
        "log_size_bytes": 0,
        "log_freshness_seconds": 0.0,
        "snapshot_count": 0,
        "cpu_time_seconds": 0.0,
        "io_read_bytes": 0,
        "io_write_bytes": 0,
        "suspected_stall": False,
        "stall_since_utc": None,
        "timeout_seconds": timeout,
        "timeout_reached": False,
        "kill_on_timeout": bool(kill_on_timeout),
        "kill_requested": False,
        "kill_reason": None,
        "monitor_interval_seconds": monitor_interval_seconds,
        "stall_warning_seconds": stall_warning_seconds,
        "heartbeat_seconds": heartbeat_seconds,
        "diagnostics_path": "diagnostics/guard_summary.json",
    }
    log.write(f"# RUN_ID: {run_dir.name}\n")
    log.write(f"# COMMAND: {command}\n")
    log.write(f"# START_UTC: {start_utc}\n")
    log.write(f"# BINARY: {binary}\n")
    log.write(f"# BINARY_SHA256: {binary_identity.get('sha256')}\n")
    log.write(
        "# BINARY_IDENTITY: "
        f"dev={binary_identity.get('st_dev')} ino={binary_identity.get('st_ino')} "
        f"size={binary_identity.get('size_bytes')} mtime_ns={binary_identity.get('mtime_ns')}\n"
    )
    log.write("# " + "-" * 60 + "\n")
    log.flush()
    env = dict(os.environ)
    env["T8_RUN_DIR"] = str(run_dir)
    env["T8_SELF_PATH"] = str(binary.resolve())
    try:
        fd_exec = _fd_exec_path(binary_fd)
    except BinaryGuardError:
        os.close(binary_fd)
        log.close()
        raise
    log.write(f"# BINARY_FD_EXEC: {fd_exec}\n")
    log.flush()
    try:
        child = subprocess.Popen(
            [fd_exec, *argv],
            cwd=str(run_dir),
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
            pass_fds=(binary_fd,),
        )
    except OSError as exc:
        os.close(binary_fd)
        log.close()
        raise BinaryGuardError(
            "BINARY_EXEC_FAILED",
            f"cannot execute verified binary fd: {type(exc).__name__}: {exc}",
            binary_identity,
        ) from exc
    # The child owns its copy of the descriptor after fork/exec. Keeping the
    # parent copy open would leak it across a long simulation.
    os.close(binary_fd)

    def handler(signum: int, _frame: Any) -> None:
        received["signal"] = signal.Signals(signum).name
        if child.poll() is None:
            child.send_signal(signum)

    previous = {}
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            previous[sig] = signal.signal(sig, handler)
        except (ValueError, OSError):
            pass

    last_progress = start_monotonic
    last_progress_utc = start_utc
    last_log_size = 0
    last_snapshot_count = 0
    last_heartbeat = start_monotonic
    stall_written = False
    timeout_reached = False
    kill_requested = False
    kill_reason: str | None = None
    timed_out = False
    interval = max(0.2, float(monitor_interval_seconds))
    try:
        while child.poll() is None:
            now = time.monotonic()
            log_size, log_freshness = _log_state(log_path)
            snapshot_count = count_hdf5(run_dir / "snapshots")
            progress = log_size > last_log_size or snapshot_count > last_snapshot_count
            if progress:
                last_progress = now
                last_progress_utc = utc_now()
                last_log_size = log_size
                last_snapshot_count = snapshot_count
                monitor["last_progress_source"] = "log_or_snapshot"
            stale_seconds = max(0.0, now - last_progress)
            suspected = bool(stall_warning_seconds > 0 and stale_seconds >= stall_warning_seconds)
            read_bytes, write_bytes = _proc_io(child.pid)
            monitor.update({
                "heartbeat_utc": utc_now(),
                "last_progress_utc": last_progress_utc,
                "log_size_bytes": log_size,
                "log_freshness_seconds": round(log_freshness, 3),
                "snapshot_count": snapshot_count,
                "cpu_time_seconds": _proc_cpu_seconds(child.pid),
                "io_read_bytes": read_bytes,
                "io_write_bytes": write_bytes,
                "suspected_stall": suspected,
            })
            if suspected and monitor["stall_since_utc"] is None:
                monitor["stall_since_utc"] = utc_now()
            if suspected and not stall_written:
                _write_stall_evidence(run_dir, {
                    "event": "suspected_stall",
                    "utc": utc_now(),
                    "monitor": monitor,
                    "note": "diagnostic only; no kill/restart without explicit approval",
                })
                stall_written = True
            if heartbeat_seconds > 0 and now - last_heartbeat >= heartbeat_seconds:
                _append_jsonl(heartbeat_path, {"event": "heartbeat", "utc": utc_now(), "monitor": monitor})
                last_heartbeat = now
            if timeout is not None and now - start_monotonic >= timeout and not timeout_reached:
                timeout_reached = True
                monitor["timeout_reached"] = True
                if kill_on_timeout:
                    kill_requested = True
                    timed_out = True
                    kill_reason = "timeout"
                    monitor["kill_requested"] = True
                    monitor["kill_reason"] = kill_reason
                    _append_jsonl(heartbeat_path, {
                        "event": "timeout_kill_authorized",
                        "utc": utc_now(),
                        "monitor": monitor,
                    })
                    if child.poll() is None:
                        child.send_signal(signal.SIGTERM)
                    try:
                        child.wait(timeout=max(0.0, float(timeout_grace_seconds)))
                    except subprocess.TimeoutExpired:
                        if child.poll() is None:
                            child.kill()
                        child.wait()
                    break
                else:
                    _append_jsonl(heartbeat_path, {
                        "event": "timeout_no_kill",
                        "utc": utc_now(),
                        "monitor": monitor,
                        "note": "timeout reached; --kill-on-timeout not set; process left running",
                    })
            time.sleep(interval)
        child.wait()
    finally:
        for sig, old in previous.items():
            try:
                signal.signal(sig, old)
            except (ValueError, OSError):
                pass
        log.flush()
        os.fsync(log.fileno())
        log.close()

    end_utc = utc_now()
    wall_seconds = max(0, int(round(time.time() - start_wall)))
    return_code = child.returncode
    signal_name = received["signal"]
    exit_code: int | None
    if return_code is None:
        exit_code = None
    elif return_code < 0:
        signal_name = signal_name or signal.Signals(-return_code).name
        exit_code = 128 + (-return_code)
    else:
        exit_code = return_code
    if timed_out:
        exit_code = 124
    monitor.update({
        "heartbeat_utc": end_utc,
        "cpu_time_seconds": _proc_cpu_seconds(child.pid),
        "timeout_reached": timeout_reached,
        "kill_requested": kill_requested,
        "kill_reason": kill_reason,
    })
    binary_after = binary_state(binary)
    identity_keys = ("st_dev", "st_ino", "size_bytes", "mtime_ns", "sha256")
    binary_identity_changed = binary_after is None or any(
        binary_after.get(key) != binary_identity.get(key) for key in identity_keys
    )
    summary = {
        "pid": child.pid,
        "start_utc": start_utc,
        "end_utc": end_utc,
        "wall_seconds": wall_seconds,
        "exit_code": exit_code,
        "signal": signal_name,
        "timed_out": timed_out,
        "kill_requested": kill_requested,
        "kill_reason": kill_reason,
        "returncode": return_code,
        "binary_path": str(binary),
        "binary_fd_exec": fd_exec,
        "binary_identity_before": binary_identity,
        "binary_identity_after": binary_after,
        "binary_identity_changed": binary_identity_changed,
        "monitor": monitor,
    }
    atomic_write_json(summary_path, summary)
    _append_jsonl(heartbeat_path, {"event": "final", "utc": end_utc, "monitor": monitor})
    return summary


def cmd_break_lock(args: argparse.Namespace) -> int:
    try:
        result = RunLock.break_lock(
            Path(args.locks_dir),
            run_id=args.run_id,
            confirm_run_id=args.confirm_run_id,
            reason=args.reason,
            operator=args.operator,
            registry_path=Path(args.registry) if args.registry else None,
        )
    except LockError as exc:
        return _reject(exc.code, exc.message)
    return _accept("LOCK_BROKEN", "stale lock moved to quarantine", details=result)


def cmd_abandon(args: argparse.Namespace) -> int:
    store = _store(args)
    try:
        registry = store.abandon_reservation(
            run_id=args.run_id,
            confirm_run_id=args.confirm_run_id,
            reason=args.reason,
        )
    except RegistryError as exc:
        return _reject(exc.code, exc.message)
    return _accept("ABANDONED", "planned reservation marked failed", details={
        "run_id": args.run_id,
        "registry_revision": registry["revision"],
    })


def cmd_inspect_lock(args: argparse.Namespace) -> int:
    info = inspect_lock(Path(args.locks_dir), args.run_id)
    if info is None:
        return _reject("LOCK_NOT_FOUND", "no lock file")
    return _accept("LOCK_PRESENT", "lock inspected", details=info)


def cmd_verify(args: argparse.Namespace) -> int:
    store = _store(args)
    try:
        registry, _sha, revision = store.read_snapshot()
    except RegistryError as exc:
        return _reject(exc.code, exc.message)
    record = next((r for r in registry["runs"] if r.get("run_id") == args.run_id), None)
    if record is None:
        return _reject("RUN_NOT_FOUND", f"run_id not found: {args.run_id}")
    manifest_path = record.get("manifest_path")
    run_dir = record.get("run_dir")
    if not manifest_path or not run_dir:
        return _reject("MANIFEST_MISSING", "run has no run_dir manifest to verify")
    result = ManifestValidator3(
        manifest_path=Path(manifest_path),
        run_dir=Path(run_dir),
        expected_run_id=args.run_id,
    ).validate()
    if not result.passed:
        try:
            store.mark_quarantined(
                run_id=args.run_id,
                reason=f"postflight verify failed: {result.code} {result.message}",
            )
        except RegistryError:
            pass
        payload = result.to_dict()
        payload["registry_revision"] = revision
        payload["data_status"] = "quarantined"
        write_json_stdout(payload)
        return EXIT_REJECT
    payload = result.to_dict()
    payload["registry_revision"] = revision
    payload["data_status"] = record.get("data_status")
    write_json_stdout(payload)
    return EXIT_PASS


def cmd_validate_manifest(args: argparse.Namespace) -> int:
    result = ManifestValidator3(
        manifest_path=Path(args.manifest),
        run_dir=Path(args.run_dir) if args.run_dir else None,
        expected_run_id=args.expected_run_id,
    ).validate()
    if args.expected_status is not None:
        manifest, error = load_json(Path(args.manifest))
        actual = None
        if error is None and isinstance(manifest, dict):
            actual = manifest.get("execution", {}).get("status")
        if actual != args.expected_status:
            result.reject("STATUS_MISMATCH", f"expected status {args.expected_status}, found {actual}")
    write_json_stdout(result.to_dict())
    return EXIT_PASS if result.passed else EXIT_REJECT


def cmd_status(args: argparse.Namespace) -> int:
    store = _store(args)
    try:
        registry, sha, revision = store.read_snapshot()
    except RegistryError as exc:
        return _reject(exc.code, exc.message)
    runs = [
        {
            "run_id": record.get("run_id"),
            "execution_status": record.get("execution_status"),
            "data_status": record.get("data_status"),
            "manifest_path": record.get("manifest_path"),
            "manifest_scope": record.get("manifest_scope"),
        }
        for record in registry["runs"]
    ]
    return _accept("REGISTRY_OK", "registry snapshot read", details={
        "registry": str(store.registry_path),
        "revision": revision,
        "sha256": sha,
        "runs": runs,
    })


# --------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="T8 Phase 3 RUN guard (atomic create, manifest, registry)")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--registry", required=True)
        p.add_argument("--operator", default="t8-run-guard")
        p.add_argument("--registry-lock-timeout", type=float, default=10.0)

    boot = sub.add_parser("bootstrap", help="create the empty registry (explicit approval)")
    boot.add_argument("--registry", required=True)
    boot.add_argument("--runs-root", required=True)
    boot.add_argument("--operator", default="t8-run-guard")
    boot.add_argument("--registry-lock-timeout", type=float, default=10.0)

    reserve = sub.add_parser("reserve", help="record a planned reservation only")
    add_common(reserve)
    reserve.add_argument("--runs-root", required=True)
    reserve.add_argument("--run-id", required=True)
    reserve.add_argument("--stage", required=True, choices=["ic", "settle", "impact", "analysis"])
    reserve.add_argument("--body", default=None, choices=["target", "impactor", "combined"])
    reserve.add_argument("--inputs-json", required=True)
    reserve.add_argument("--command-args", default="")
    reserve.add_argument("--restart-enabled", action="store_true")
    reserve.add_argument("--alias", action="append", default=[])
    reserve.add_argument("--notes", default=None)

    run = sub.add_parser("run", help="atomic create, execute, and finalize a RUN")
    add_common(run)
    run.add_argument("--runs-root", required=True)
    run.add_argument("--run-id", required=True)
    run.add_argument("--stage", required=True, choices=["ic", "settle", "impact", "analysis"])
    run.add_argument("--body", default=None, choices=["target", "impactor", "combined"])
    run.add_argument("--inputs-json", required=True)
    run.add_argument("--command-args", default="")
    run.add_argument("--restart-enabled", action="store_true")
    run.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="Optional timeout in seconds. It never kills unless --kill-on-timeout is also set.",
    )
    run.add_argument(
        "--kill-on-timeout",
        action="store_true",
        help="Explicitly authorize SIGTERM/SIGKILL after --timeout. Forbidden for unattended long runs without approval.",
    )
    run.add_argument("--timeout-grace-seconds", type=float, default=5.0)
    run.add_argument("--stall-warning-seconds", type=float, default=300.0)
    run.add_argument("--heartbeat-seconds", type=float, default=30.0)
    run.add_argument("--monitor-interval-seconds", type=float, default=1.0)
    run.add_argument("--min-free-bytes", type=int, default=None)
    run.add_argument("--alias", action="append", default=[])
    run.add_argument("--notes", default=None)
    run.add_argument("--project-root", default=None)
    run.add_argument("--swift-version", default="fake")

    brk = sub.add_parser("break-lock", help="manually quarantine a stale per-RUN lock")
    brk.add_argument("--locks-dir", required=True)
    brk.add_argument("--run-id", required=True)
    brk.add_argument("--confirm-run-id", required=True)
    brk.add_argument("--reason", required=True)
    brk.add_argument("--operator", default="t8-run-guard")
    brk.add_argument("--registry", default=None)

    abandon = sub.add_parser("abandon", help="mark an abandoned planned reservation failed")
    add_common(abandon)
    abandon.add_argument("--run-id", required=True)
    abandon.add_argument("--confirm-run-id", required=True)
    abandon.add_argument("--reason", required=True)

    lock = sub.add_parser("inspect-lock", help="inspect a per-RUN lock without changing it")
    lock.add_argument("--locks-dir", required=True)
    lock.add_argument("--run-id", required=True)

    verify = sub.add_parser("verify", help="re-validate a recorded run and quarantine on failure")
    add_common(verify)
    verify.add_argument("--run-id", required=True)

    val = sub.add_parser("validate-manifest", help="validate a planned or run_dir manifest")
    val.add_argument("--manifest", required=True)
    val.add_argument("--run-dir", default=None)
    val.add_argument("--expected-run-id", default=None)
    val.add_argument("--expected-status", default=None, choices=["planned", "running", "completed", "failed"])

    status = sub.add_parser("status", help="read a registry snapshot")
    add_common(status)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    forced = _force_scan(argv)
    if forced is not None:
        return forced
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "bootstrap":
            return cmd_bootstrap(args)
        if args.command == "reserve":
            return cmd_reserve(args)
        if args.command == "run":
            return cmd_run(args)
        if args.command == "break-lock":
            return cmd_break_lock(args)
        if args.command == "abandon":
            return cmd_abandon(args)
        if args.command == "inspect-lock":
            return cmd_inspect_lock(args)
        if args.command == "verify":
            return cmd_verify(args)
        if args.command == "validate-manifest":
            return cmd_validate_manifest(args)
        if args.command == "status":
            return cmd_status(args)
    except Exception as exc:  # unexpected bug: never hide it
        payload = {
            "decision": "ERROR",
            "passed": False,
            "code": "INTERNAL_ERROR",
            "message": f"{type(exc).__name__}: {exc}",
            "details": {},
        }
        write_json_stdout(payload)
        return EXIT_ERROR
    return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
