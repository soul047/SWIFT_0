#!/usr/bin/env python3
"""T8 Phase 3 RUN Registry store.

The registry is a human-readable JSON ledger and a machine-checked duplicate
index. Every write happens under an exclusive flock, through a tmp file and
os.replace. Corruption is quarantined and recovered from last-good; a missing
last-good is fail-closed and never replaced by an empty registry.
"""

from __future__ import annotations

import fcntl
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from t8_common3 import (
    BODIES,
    DATA_STATUSES,
    MANIFEST_SCOPES,
    SCIENTIFIC_VERDICTS,
    STAGES,
    ValidationResult,
    atomic_write_bytes,
    atomic_write_json,
    atomic_write_json_exclusive,
    is_run_id,
    is_sha256,
    load_json,
    parse_utc,
    sha256_bytes,
    sha256_file,
    utc_now,
    utc_stamp,
)

ALLOWED_TOP = {
    "schema_version",
    "revision",
    "updated_utc",
    "last_known_good_sha256",
    "runs",
}
REQUIRED_TOP = ("schema_version", "revision", "updated_utc", "last_known_good_sha256", "runs")
ALLOWED_RUN = {
    "run_id",
    "aliases",
    "stage",
    "body",
    "legacy_dir",
    "current_dir_content",
    "run_dir",
    "execution_status",
    "data_status",
    "scientific_verdict",
    "manifest_scope",
    "manifest_path",
    "manifest_sha256",
    "sha256sums_path",
    "primary_yaml",
    "created_utc",
    "started_utc",
    "ended_utc",
    "mixed_evidence",
    "reservation",
    "notes",
    "status_history",
}
REQUIRED_RUN = (
    "run_id",
    "aliases",
    "stage",
    "body",
    "legacy_dir",
    "current_dir_content",
    "run_dir",
    "execution_status",
    "data_status",
    "scientific_verdict",
    "manifest_scope",
    "manifest_path",
    "manifest_sha256",
    "sha256sums_path",
    "created_utc",
    "status_history",
)
ALLOWED_RESERVATION = {"owner_pid", "host", "lock_path", "token", "created_utc"}
STATUS_EVENT_STATUSES = {
    "planned",
    "running",
    "completed",
    "failed",
    "aborted",
    "quarantined",
    "unknown",
}


class RegistryError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _type_name(value: Any) -> str:
    return type(value).__name__


def validate_registry(registry: Any) -> list[str]:
    """Return a list of structural errors. Cross-record uniqueness included."""
    errors: list[str] = []
    if not isinstance(registry, dict):
        return ["registry is not a JSON object"]
    extra = set(registry) - ALLOWED_TOP
    if extra:
        errors.append(f"unexpected top-level keys: {sorted(extra)}")
    for field in REQUIRED_TOP:
        if field not in registry:
            errors.append(f"missing top-level field: {field}")
    if errors:
        return errors
    if registry.get("schema_version") != "1.0":
        errors.append("schema_version must be 1.0")
    if not isinstance(registry.get("revision"), int) or isinstance(registry.get("revision"), bool) or registry["revision"] < 0:
        errors.append("revision must be a non-negative integer")
    if parse_utc(registry.get("updated_utc")) is None:
        errors.append("updated_utc is not ISO-8601")
    lkg = registry.get("last_known_good_sha256")
    if lkg is not None and not is_sha256(lkg):
        errors.append("last_known_good_sha256 must be null or 64 lowercase hex")
    runs = registry.get("runs")
    if not isinstance(runs, list):
        errors.append("runs must be an array")
        return errors

    seen_ids: set[str] = set()
    seen_aliases: dict[str, str] = {}
    for index, run in enumerate(runs):
        label = f"runs[{index}]"
        if not isinstance(run, dict):
            errors.append(f"{label} is not an object")
            continue
        extra = set(run) - ALLOWED_RUN
        if extra:
            errors.append(f"{label} has unexpected keys: {sorted(extra)}")
        for field in REQUIRED_RUN:
            if field not in run:
                errors.append(f"{label} missing {field}")
        if "run_id" in run:
            run_id = run["run_id"]
            if not is_run_id(run_id):
                errors.append(f"{label}.run_id is not canonical: {run_id!r}")
            elif run_id in seen_ids:
                errors.append(f"duplicate run_id: {run_id}")
            else:
                seen_ids.add(run_id)
        aliases = run.get("aliases")
        if not isinstance(aliases, list) or any(not isinstance(a, str) or not a for a in aliases):
            errors.append(f"{label}.aliases must be an array of non-empty strings")
        else:
            for alias in aliases:
                if alias in seen_ids or alias in seen_aliases:
                    errors.append(f"alias collides with another run_id/alias: {alias}")
                seen_aliases[alias] = str(run.get("run_id"))
        if run.get("stage") not in STAGES:
            errors.append(f"{label}.stage is invalid")
        if run.get("body") not in BODIES:
            errors.append(f"{label}.body is invalid")
        for field in ("legacy_dir", "current_dir_content", "run_dir", "manifest_path", "sha256sums_path", "primary_yaml"):
            if field in run and run[field] is not None and not isinstance(run[field], str):
                errors.append(f"{label}.{field} must be string or null")
        if run.get("execution_status") not in {"planned", "running", "completed", "failed", "aborted", "quarantined", "unknown"}:
            errors.append(f"{label}.execution_status is invalid")
        if run.get("data_status") not in DATA_STATUSES:
            errors.append(f"{label}.data_status is invalid")
        if run.get("scientific_verdict") not in SCIENTIFIC_VERDICTS:
            errors.append(f"{label}.scientific_verdict is invalid")
        if "manifest_scope" in run and run["manifest_scope"] not in MANIFEST_SCOPES:
            errors.append(f"{label}.manifest_scope is invalid")
        if run.get("manifest_sha256") is not None and not is_sha256(run.get("manifest_sha256")):
            errors.append(f"{label}.manifest_sha256 must be null or sha256")
        if parse_utc(run.get("created_utc")) is None:
            errors.append(f"{label}.created_utc is not ISO-8601")
        for field in ("started_utc", "ended_utc"):
            if field in run and run[field] is not None and parse_utc(run[field]) is None:
                errors.append(f"{label}.{field} is not ISO-8601")
        if "mixed_evidence" in run and not isinstance(run["mixed_evidence"], bool):
            errors.append(f"{label}.mixed_evidence must be boolean")
        reservation = run.get("reservation")
        if reservation is not None:
            if not isinstance(reservation, dict):
                errors.append(f"{label}.reservation must be an object or null")
            else:
                extra = set(reservation) - ALLOWED_RESERVATION
                if extra:
                    errors.append(f"{label}.reservation has unexpected keys: {sorted(extra)}")
                for field in ALLOWED_RESERVATION:
                    if field not in reservation:
                        errors.append(f"{label}.reservation missing {field}")
                if not isinstance(reservation.get("owner_pid"), int) or reservation.get("owner_pid", 0) < 1:
                    errors.append(f"{label}.reservation.owner_pid must be a positive integer")
                for field in ("host", "lock_path", "token"):
                    if not isinstance(reservation.get(field), str) or not reservation.get(field):
                        errors.append(f"{label}.reservation.{field} must be a non-empty string")
                if parse_utc(reservation.get("created_utc")) is None:
                    errors.append(f"{label}.reservation.created_utc is not ISO-8601")
        history = run.get("status_history")
        if not isinstance(history, list) or not history:
            errors.append(f"{label}.status_history must be a non-empty array")
        else:
            for j, event in enumerate(history):
                if not isinstance(event, dict):
                    errors.append(f"{label}.status_history[{j}] is not an object")
                    continue
                if set(event) != {"utc", "status", "by", "reason"}:
                    errors.append(f"{label}.status_history[{j}] must have exactly utc/status/by/reason")
                    continue
                if parse_utc(event.get("utc")) is None:
                    errors.append(f"{label}.status_history[{j}].utc is not ISO-8601")
                if event.get("status") not in STATUS_EVENT_STATUSES:
                    errors.append(f"{label}.status_history[{j}].status is invalid")
                for field in ("by", "reason"):
                    if not isinstance(event.get(field), str) or not event.get(field):
                        errors.append(f"{label}.status_history[{j}].{field} must be non-empty")
    return errors


def _append_history(record: dict, status: str, reason: str, by: str) -> None:
    record.setdefault("status_history", []).append(
        {"utc": utc_now(), "status": status, "by": by, "reason": reason}
    )


class RegistryStore:
    def __init__(
        self,
        registry_path: Path,
        *,
        lock_timeout: float = 10.0,
        operator: str = "t8-run-guard",
    ) -> None:
        self.registry_path = Path(registry_path).expanduser()
        self.registry_dir = self.registry_path.parent
        self.lock_path = self.registry_dir / "RUN_REGISTRY.lock"
        self.last_good_path = self.registry_dir / "RUN_REGISTRY.json.last-good"
        self.planned_dir = self.registry_dir / "planned"
        self.locks_dir = self.registry_dir / "locks"
        self.lock_quarantine_dir = self.locks_dir / "quarantine"
        self.quarantine_dir = self.registry_dir / "quarantine"
        self.lock_timeout = float(lock_timeout)
        self.operator = operator

    # ------------------------------------------------------------------ lock
    @contextmanager
    def lock(self, timeout: float | None = None) -> Iterator[None]:
        self.registry_dir.mkdir(parents=True, exist_ok=True)
        wait = self.lock_timeout if timeout is None else float(timeout)
        fd = os.open(str(self.lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        deadline = time.monotonic() + wait
        try:
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise RegistryError(
                            "REGISTRY_LOCK_TIMEOUT",
                            f"could not acquire registry lock within {wait:.2f}s",
                        )
                    time.sleep(0.05)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(fd)

    # -------------------------------------------------------------- bootstrap
    def ensure_layout(self) -> None:
        for directory in (self.registry_dir, self.planned_dir, self.locks_dir, self.lock_quarantine_dir, self.quarantine_dir):
            directory.mkdir(parents=True, exist_ok=True)

    def bootstrap(self) -> dict:
        self.ensure_layout()
        with self.lock():
            if self.registry_path.exists():
                raise RegistryError("REGISTRY_ALREADY_EXISTS", f"registry already exists: {self.registry_path}")
            registry = {
                "schema_version": "1.0",
                "revision": 0,
                "updated_utc": utc_now(),
                "last_known_good_sha256": None,
                "runs": [],
            }
            errors = validate_registry(registry)
            if errors:
                raise RegistryError("REGISTRY_SCHEMA_INVALID", "; ".join(errors))
            payload = (atomic_json_text(registry)).encode("utf-8")
            atomic_write_bytes(self.registry_path, payload)
            atomic_write_bytes(self.last_good_path, payload)
            return registry

    # ------------------------------------------------------------ quarantine
    def _quarantine_stale_tmp(self) -> list[str]:
        """Move abandoned *.tmp.* files out of the registry/planned dirs.

        The caller holds the global lock, so no legitimate writer can be in
        the middle of a tmp write. Age 0 is allowed only for tests.
        """
        try:
            min_age = float(os.environ.get("T8_TMP_QUARANTINE_AGE", "60"))
        except ValueError:
            min_age = 60.0
        moved: list[str] = []
        now = time.time()
        patterns = [
            (self.registry_dir, "RUN_REGISTRY.json.tmp.*"),
            (self.registry_dir, "RUN_REGISTRY.json.last-good.tmp.*"),
            (self.planned_dir, "*.tmp.*"),
        ]
        for directory, pattern in patterns:
            if not directory.is_dir():
                continue
            for candidate in directory.glob(pattern):
                try:
                    age = now - candidate.stat().st_mtime
                except OSError:
                    continue
                if age < min_age:
                    continue
                target = self.quarantine_dir / f"{candidate.name}.{utc_stamp()}"
                try:
                    os.replace(candidate, target)
                    moved.append(str(target))
                except OSError:
                    continue
        if moved:
            log = self.registry_dir / "RECOVERY.log"
            with log.open("a", encoding="utf-8") as handle:
                handle.write(f"{utc_now()} quarantined tmp files: {moved}\n")
        return moved

    # ------------------------------------------------------------------- load
    def load(self) -> dict:
        """Load and validate the registry. Must be called under lock()."""
        moved = self._quarantine_stale_tmp()
        if not self.registry_path.exists():
            raise RegistryError("REGISTRY_MISSING", f"registry does not exist: {self.registry_path}")
        raw = self.registry_path.read_bytes()
        registry, error = _parse_json_bytes(raw)
        if error:
            return self._recover(f"JSON parse failure: {error}", raw)
        errors = validate_registry(registry)
        if errors:
            return self._recover("schema validation failure: " + "; ".join(errors[:10]), raw)
        # A revision lower than last-good is a regression, never auto-fixed.
        if self.last_good_path.exists():
            last_good, lg_error = load_json(self.last_good_path)
            if lg_error is None and isinstance(last_good, dict) and isinstance(last_good.get("revision"), int):
                if registry["revision"] < last_good["revision"]:
                    raise RegistryError(
                        "REGISTRY_REVISION_REGRESSION",
                        f"registry revision {registry['revision']} < last-good {last_good['revision']}",
                    )
        if moved:
            registry["_quarantined_tmp"] = moved  # in-memory only; never saved
        return registry

    def _recover(self, reason: str, corrupt_raw: bytes) -> dict:
        stamp = utc_stamp()
        corrupt_path = self.registry_dir / f"RUN_REGISTRY.corrupt.{stamp}.json"
        os.replace(self.registry_path, corrupt_path)
        if not self.last_good_path.exists():
            raise RegistryError(
                "REGISTRY_CORRUPT_NO_LAST_GOOD",
                f"{reason}; corrupt file preserved at {corrupt_path}; last-good missing -> fail closed",
            )
        last_raw = self.last_good_path.read_bytes()
        restored, lg_error = _parse_json_bytes(last_raw)
        if lg_error:
            raise RegistryError(
                "REGISTRY_CORRUPT_LAST_GOOD_INVALID",
                f"{reason}; last-good invalid ({lg_error}); corrupt={corrupt_path}",
            )
        lg_errors = validate_registry(restored)
        if lg_errors:
            raise RegistryError(
                "REGISTRY_CORRUPT_LAST_GOOD_INVALID",
                f"{reason}; last-good schema invalid ({'; '.join(lg_errors[:5])}); corrupt={corrupt_path}",
            )
        if restored.get("runs"):
            last_run = restored["runs"][-1]
            _append_history(
                last_run,
                "unknown",
                f"registry_recovered: {reason}; corrupt={corrupt_path.name}",
                "t8-registry-recovery",
            )
            restored["updated_utc"] = utc_now()
            atomic_write_json(self.registry_path, restored)
        else:
            atomic_write_bytes(self.registry_path, last_raw)
            log = self.registry_dir / "RECOVERY.log"
            with log.open("a", encoding="utf-8") as handle:
                handle.write(
                    f"{utc_now()} registry_recovered: {reason}; corrupt={corrupt_path}; runs=0\n"
                )
        return restored

    def read_snapshot(self) -> tuple[dict, str, int]:
        """Read-only snapshot. No lock; returns (registry, sha256, revision)."""
        raw = self.registry_path.read_bytes()
        registry, error = _parse_json_bytes(raw)
        if error:
            raise RegistryError("REGISTRY_INVALID", error)
        errors = validate_registry(registry)
        if errors:
            raise RegistryError("REGISTRY_INVALID", "; ".join(errors[:10]))
        return registry, sha256_bytes(raw), registry["revision"]

    # ------------------------------------------------------------------- save
    def save(self, registry: dict) -> dict:
        """Validate and atomically write a new revision. Under lock()."""
        current_raw = self.registry_path.read_bytes()
        current_sha = sha256_bytes(current_raw)
        new = dict(registry)
        new.pop("_quarantined_tmp", None)
        new["revision"] = int(registry["revision"]) + 1
        new["updated_utc"] = utc_now()
        new["last_known_good_sha256"] = current_sha
        errors = validate_registry(new)
        if errors:
            raise RegistryError("REGISTRY_SCHEMA_INVALID", "; ".join(errors[:10]))
        atomic_write_bytes(self.last_good_path, current_raw)
        atomic_write_json(self.registry_path, new)
        return new

    # --------------------------------------------------------------- mutation
    def reserve(
        self,
        *,
        run_id: str,
        stage: str,
        body: str | None,
        inputs: dict,
        command: str,
        cwd: str,
        restart_enabled: bool,
        aliases: list[str] | None = None,
        notes: str | None = None,
    ) -> dict:
        from t8_manifest import build_planned

        aliases = list(aliases or [])
        with self.lock():
            registry = self.load()
            for record in registry["runs"]:
                if record.get("run_id") == run_id:
                    raise RegistryError(
                        "RUN_ID_DUPLICATE",
                        f"RUN_ID already registered (status={record.get('execution_status')})",
                    )
                for alias in aliases:
                    if alias == record.get("run_id") or alias in record.get("aliases", []):
                        raise RegistryError("ALIAS_DUPLICATE", f"alias already registered: {alias}")
            try:
                hold_ms = float(os.environ.get("T8_RESERVE_HOLD_MS", "0"))
            except ValueError:
                hold_ms = 0.0
            if hold_ms > 0:
                time.sleep(hold_ms / 1000.0)
            self.ensure_layout()
            planned_path = self.planned_dir / f"{run_id}.json"
            if planned_path.exists():
                raise RegistryError("PLANNED_EXISTS", f"planned reservation already exists: {planned_path}")
            token = _token()
            reservation = {
                "owner_pid": os.getpid(),
                "host": _host(),
                "lock_path": str(self.locks_dir / f"{run_id}.lock"),
                "token": token,
                "created_utc": utc_now(),
            }
            planned = build_planned(
                run_id=run_id,
                stage=stage,
                body=body,
                aliases=aliases,
                inputs=inputs,
                command=command,
                cwd=cwd,
                restart_enabled=restart_enabled,
                reservation=reservation,
                operator=self.operator,
            )
            planned_sha = atomic_write_json_exclusive(planned_path, planned)
            record = {
                "run_id": run_id,
                "aliases": aliases,
                "stage": stage,
                "body": body,
                "legacy_dir": None,
                "current_dir_content": None,
                "run_dir": None,
                "execution_status": "planned",
                "data_status": "unknown",
                "scientific_verdict": "unverified",
                "manifest_scope": "planned_reservation",
                "manifest_path": str(planned_path),
                "manifest_sha256": planned_sha,
                "sha256sums_path": None,
                "primary_yaml": None,
                "created_utc": utc_now(),
                "started_utc": None,
                "ended_utc": None,
                "mixed_evidence": False,
                "reservation": reservation,
                "status_history": [
                    {
                        "utc": utc_now(),
                        "status": "planned",
                        "by": self.operator,
                        "reason": "planned reservation created",
                    }
                ],
            }
            if notes:
                record["notes"] = notes
            registry["runs"].append(record)
            saved = self.save(registry)
            return {
                "registry": saved,
                "record": record,
                "planned_path": str(planned_path),
                "planned_sha256": planned_sha,
                "planned_manifest": planned,
                "token": token,
            }

    def mark_running(
        self,
        *,
        run_id: str,
        token: str,
        run_dir: str,
        manifest_path: str,
        manifest_sha256: str,
        started_utc: str,
    ) -> dict:
        with self.lock():
            registry = self.load()
            record = _find(registry, run_id)
            if record.get("execution_status") != "planned":
                raise RegistryError(
                    "INVALID_TRANSITION",
                    f"{run_id}: expected planned, found {record.get('execution_status')}",
                )
            if record.get("reservation", {}).get("token") != token:
                raise RegistryError("RESERVATION_TOKEN_MISMATCH", f"{run_id}: reservation token mismatch")
            record["run_dir"] = run_dir
            record["current_dir_content"] = run_id
            record["manifest_scope"] = "run_dir"
            record["manifest_path"] = manifest_path
            record["manifest_sha256"] = manifest_sha256
            record["execution_status"] = "running"
            record["data_status"] = "unknown"
            record["started_utc"] = started_utc
            _append_history(record, "running", "RUN_DIR created and running manifest written", self.operator)
            return self.save(registry)

    def finalize(
        self,
        *,
        run_id: str,
        status: str,
        manifest_path: str,
        manifest_sha256: str,
        sha256sums_path: str | None,
        data_status: str,
        ended_utc: str,
        reason: str,
        manifest_scope: str = "run_dir",
    ) -> dict:
        if status not in {"completed", "failed"}:
            raise RegistryError("INVALID_TRANSITION", f"finalize status must be completed or failed: {status}")
        with self.lock():
            registry = self.load()
            record = _find(registry, run_id)
            if record.get("execution_status") != "running":
                raise RegistryError(
                    "INVALID_TRANSITION",
                    f"{run_id}: expected running, found {record.get('execution_status')}",
                )
            record["manifest_scope"] = manifest_scope
            record["manifest_path"] = manifest_path
            record["manifest_sha256"] = manifest_sha256
            record["sha256sums_path"] = sha256sums_path
            record["execution_status"] = status
            record["data_status"] = data_status
            record["ended_utc"] = ended_utc
            _append_history(record, status, reason, self.operator)
            return self.save(registry)

    def mark_quarantined(self, *, run_id: str, reason: str) -> dict:
        with self.lock():
            registry = self.load()
            record = _find(registry, run_id)
            record["data_status"] = "quarantined"
            _append_history(record, "quarantined", reason, self.operator)
            return self.save(registry)

    def abandon_reservation(self, *, run_id: str, confirm_run_id: str, reason: str) -> dict:
        if run_id != confirm_run_id:
            raise RegistryError("CONFIRMATION_MISMATCH", "run_id and confirm_run_id differ")
        with self.lock():
            registry = self.load()
            record = _find(registry, run_id)
            if record.get("execution_status") != "planned":
                raise RegistryError("INVALID_TRANSITION", f"{run_id}: not a planned reservation")
            if record.get("run_dir") is not None:
                raise RegistryError("RUN_DIR_EXISTS", f"{run_id}: reservation already has a RUN_DIR")
            record["execution_status"] = "failed"
            record["data_status"] = "unknown"
            record["ended_utc"] = utc_now()
            _append_history(record, "failed", f"abandoned reservation: {reason}", self.operator)
            return self.save(registry)


def _find(registry: dict, run_id: str) -> dict:
    for record in registry["runs"]:
        if record.get("run_id") == run_id:
            return record
    raise RegistryError("RUN_NOT_FOUND", f"run_id not found in registry: {run_id}")


def _parse_json_bytes(raw: bytes) -> tuple[Any | None, str | None]:
    import json

    try:
        return json.loads(raw.decode("utf-8")), None
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, str(exc)


def _host() -> str:
    import socket

    return socket.gethostname()


def _token() -> str:
    import uuid

    return str(uuid.uuid4())


def atomic_json_text(data: Any) -> str:
    import json

    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
