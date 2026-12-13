#!/usr/bin/env python3
"""T14 SQLite Registry+Outbox prototype.

This module is a sandbox-only candidate for the T8/T14 control plane.  It is
not wired into the operational runner.  Its central invariant is:

    a run reservation and its first outbox event commit together, or neither
    exists.

SQLite can only make database state atomic.  RUN_DIR creation, manifest writes,
and process start remain outside the transaction and are represented by
explicit reservation/attempt states and recovery rules.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import signal
import sqlite3
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

from .events import (
    EventValidationError,
    canonical_event_bytes,
    compute_record_sha256,
    event_line_bytes,
    expected_idempotency_key,
    validate_event,
    validate_event_chain,
)
from .ids import (
    IdentityError,
    is_host_id,
    new_attempt_uid,
    new_event_id,
    new_run_uid,
    uuid7,
    validate_display_run_id,
    validate_uuid7,
)
from .profile import HostProfile, HostProfileError
from .state import (
    ATTEMPT_STATUSES,
    RUN_STATUSES,
    SYNC_STATUSES,
    StateTransitionError,
    validate_transition,
)

SCHEMA_VERSION = "1.2"
DEFAULT_BUSY_TIMEOUT_MS = 5000
SEVERITIES = {"info", "warning", "error", "critical"}


class T14StoreError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class AppendResult:
    status: str
    event: dict | None = None
    error_code: str | None = None
    quarantine_id: str | None = None


@dataclass
class ReservationResult:
    run_uid: str
    token: str
    duplicate: bool
    event: dict
    run: dict


@dataclass
class AttemptResult:
    run_uid: str
    attempt_uid: str
    attempt_no: int
    event: dict | None


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def _boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def _process_start_ticks(pid: int) -> int | None:
    try:
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return None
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


def _pid_is_live(pid: int | None, boot_id: str | None, ticks: int | None) -> bool:
    return _process_state(pid, boot_id, ticks) == "live"


def _process_state(pid: int | None, boot_id: str | None, ticks: int | None) -> str:
    """Return live/dead/unknown without killing or restarting anything.

    ``unknown`` is deliberately distinct from ``dead``: recovery must not seal
    a process merely because the host cannot inspect /proc or because the
    recorded boot ID is missing.
    """
    if not isinstance(pid, int) or pid <= 0:
        return "unknown"
    recorded_boot = boot_id if isinstance(boot_id, str) and boot_id != "unknown" else None
    current_boot = _boot_id()
    if recorded_boot is None or current_boot == "unknown":
        return "unknown"
    if recorded_boot != current_boot:
        # A PID cannot survive a reboot; this is evidence of a stale process.
        return "dead"
    try:
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except FileNotFoundError:
        return "dead"
    except OSError:
        return "unknown"
    close = raw.rfind(")")
    if close < 0:
        return "unknown"
    fields = raw[close + 2 :].split()
    if len(fields) < 20:
        return "unknown"
    if fields[0] == "Z":
        # A zombie has already stopped executing and cannot be adopted.
        return "dead"
    try:
        current_ticks = int(fields[19])
    except ValueError:
        return "unknown"
    if ticks is not None and current_ticks != ticks:
        return "dead"
    return "live"


def _lease_expiry(seconds: int, *, now: str | None = None) -> str | None:
    if seconds <= 0:
        return None
    base = now or _utc_now()
    parsed = datetime.strptime(base, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (parsed + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


class SqliteRegistryOutbox:
    """A single-file SQLite Registry+Outbox prototype."""

    def __init__(
        self,
        path: Path,
        *,
        busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
        fault_hook: Any | None = None,
        clock: Any | None = None,
    ) -> None:
        self.path = Path(path)
        self.busy_timeout_ms = int(busy_timeout_ms)
        self.fault_hook = fault_hook
        self.clock = clock or _utc_now

    # ------------------------------------------------------------------ setup
    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.path), timeout=self.busy_timeout_ms / 1000.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA busy_timeout={self.busy_timeout_ms}")
        return conn

    @contextlib.contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    @staticmethod
    def _table_sql(conn: sqlite3.Connection, table: str) -> str | None:
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        return str(row["sql"]) if row is not None and row["sql"] else None

    @staticmethod
    def _rebuild_table(
        conn: sqlite3.Connection,
        table: str,
        create_sql: str,
        columns: tuple[str, ...],
    ) -> None:
        tmp = f"{table}_b5_migrate"
        conn.execute(f"DROP TABLE IF EXISTS {tmp}")
        conn.execute(create_sql.format(table=tmp))
        joined = ",".join(columns)
        conn.execute(f"INSERT INTO {tmp}({joined}) SELECT {joined} FROM {table}")
        conn.execute(f"DROP TABLE {table}")
        conn.execute(f"ALTER TABLE {tmp} RENAME TO {table}")

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, column: str, declaration: str) -> None:
        existing = {str(row["name"]) for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")

    def _migrate_schema(self) -> None:
        """Upgrade a B4 database without rewriting immutable event rows.

        SQLite cannot alter CHECK constraints in place.  Only the mutable
        registry/sync tables are rebuilt; ``outbox_events`` is never touched.
        """
        conn = self._connect()
        try:
            runs_sql = self._table_sql(conn, "runs")
            attempts_sql = self._table_sql(conn, "run_attempts")
            sync_sql = self._table_sql(conn, "sync_state")
            reservations_sql = self._table_sql(conn, "reservations")
            if runs_sql is None and attempts_sql is None and sync_sql is None:
                return
            needs_runs = runs_sql is not None and "'aborted'" not in runs_sql
            needs_attempts = attempts_sql is not None and "'suspected'" not in attempts_sql
            needs_sync = sync_sql is not None and "'local_only'" not in sync_sql
            needs_attempt_columns = attempts_sql is not None and any(
                column not in attempts_sql
                for column in ("launch_intent_utc", "launch_intent_sha256", "launch_nonce")
            )
            if not (
                needs_runs
                or needs_attempts
                or needs_sync
                or needs_attempt_columns
                or reservations_sql is not None
            ):
                return
            conn.execute("PRAGMA foreign_keys=OFF")
            conn.execute("BEGIN IMMEDIATE")
            try:
                if needs_sync:
                    self._rebuild_table(
                        conn,
                        "sync_state",
                        """
                        CREATE TABLE {table} (
                            event_id TEXT PRIMARY KEY,
                            status TEXT NOT NULL CHECK(status IN ('pending','retry','synced','dead_letter','local_only')),
                            attempts INTEGER NOT NULL DEFAULT 0,
                            last_attempt_utc TEXT,
                            next_retry_utc TEXT,
                            synced_utc TEXT,
                            remote_table TEXT,
                            remote_id TEXT,
                            last_error_code TEXT,
                            last_error_message TEXT,
                            updated_utc TEXT NOT NULL
                        )
                        """,
                        (
                            "event_id",
                            "status",
                            "attempts",
                            "last_attempt_utc",
                            "next_retry_utc",
                            "synced_utc",
                            "remote_table",
                            "remote_id",
                            "last_error_code",
                            "last_error_message",
                            "updated_utc",
                        ),
                    )
                if needs_runs:
                    self._rebuild_table(
                        conn,
                        "runs",
                        """
                        CREATE TABLE {table} (
                            run_uid TEXT PRIMARY KEY,
                            display_run_id TEXT NOT NULL,
                            host_id TEXT NOT NULL REFERENCES hosts(host_id),
                            stage TEXT NOT NULL,
                            body TEXT,
                            status TEXT NOT NULL CHECK(status IN ('reserved','running','completed','failed','aborted','interrupted','failed_before_start','abandoned','quarantined')),
                            run_dir_relpath TEXT NOT NULL,
                            created_utc TEXT NOT NULL,
                            updated_utc TEXT NOT NULL,
                            current_attempt_uid TEXT,
                            legacy INTEGER NOT NULL DEFAULT 0,
                            metadata_json TEXT NOT NULL DEFAULT '{}',
                            UNIQUE(host_id, display_run_id)
                        )
                        """,
                        (
                            "run_uid",
                            "display_run_id",
                            "host_id",
                            "stage",
                            "body",
                            "status",
                            "run_dir_relpath",
                            "created_utc",
                            "updated_utc",
                            "current_attempt_uid",
                            "legacy",
                            "metadata_json",
                        ),
                    )
                if needs_attempts:
                    self._rebuild_table(
                        conn,
                        "run_attempts",
                        """
                        CREATE TABLE {table} (
                            attempt_uid TEXT PRIMARY KEY,
                            run_uid TEXT NOT NULL REFERENCES runs(run_uid),
                            attempt_no INTEGER NOT NULL,
                            status TEXT NOT NULL CHECK(status IN ('starting','running','completed','failed','aborted','interrupted','failed_before_start','unknown','suspected')),
                            started_utc TEXT,
                            ended_utc TEXT,
                            pid INTEGER,
                            boot_id TEXT,
                            process_start_ticks INTEGER,
                            command_sha256 TEXT,
                            exit_code INTEGER,
                            failure_code TEXT,
                            failure_message TEXT,
                            manifest_sha256 TEXT,
                            launch_intent_utc TEXT,
                            launch_intent_sha256 TEXT,
                            launch_nonce TEXT,
                            diagnostics_relpath TEXT,
                            created_utc TEXT NOT NULL,
                            updated_utc TEXT NOT NULL,
                            UNIQUE(run_uid, attempt_no)
                        )
                        """,
                        (
                            "attempt_uid",
                            "run_uid",
                            "attempt_no",
                            "status",
                            "started_utc",
                            "ended_utc",
                            "pid",
                            "boot_id",
                            "process_start_ticks",
                            "command_sha256",
                            "exit_code",
                            "failure_code",
                            "failure_message",
                            "manifest_sha256",
                            "launch_intent_utc",
                            "launch_intent_sha256",
                            "launch_nonce",
                            "diagnostics_relpath",
                            "created_utc",
                            "updated_utc",
                        ),
                    )
                if attempts_sql is not None:
                    for column, declaration in (
                        ("launch_intent_utc", "TEXT"),
                        ("launch_intent_sha256", "TEXT"),
                        ("launch_nonce", "TEXT"),
                    ):
                        self._ensure_column(conn, "run_attempts", column, declaration)
                if reservations_sql is not None:
                    for column, declaration in (
                        ("owner_pid", "INTEGER"),
                        ("owner_boot_id", "TEXT"),
                        ("owner_process_start_ticks", "INTEGER"),
                        ("lease_expires_utc", "TEXT"),
                        ("prepared_utc", "TEXT"),
                        ("manifest_sha256", "TEXT"),
                        ("updated_utc", "TEXT"),
                    ):
                        self._ensure_column(conn, "reservations", column, declaration)
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            finally:
                conn.execute("PRAGMA foreign_keys=ON")
        finally:
            conn.close()

    def initialize(self) -> None:
        self._migrate_schema()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS hosts (
                    host_id TEXT PRIMARY KEY,
                    host_label TEXT NOT NULL,
                    role TEXT NOT NULL,
                    os TEXT NOT NULL,
                    profile_sha256 TEXT NOT NULL,
                    registered_utc TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS runs (
                    run_uid TEXT PRIMARY KEY,
                    display_run_id TEXT NOT NULL,
                    host_id TEXT NOT NULL REFERENCES hosts(host_id),
                    stage TEXT NOT NULL,
                    body TEXT,
                    status TEXT NOT NULL CHECK(status IN ('reserved','running','completed','failed','aborted','interrupted','failed_before_start','abandoned','quarantined')),
                    run_dir_relpath TEXT NOT NULL,
                    created_utc TEXT NOT NULL,
                    updated_utc TEXT NOT NULL,
                    current_attempt_uid TEXT,
                    legacy INTEGER NOT NULL DEFAULT 0,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    UNIQUE(host_id, display_run_id)
                );

                CREATE TABLE IF NOT EXISTS reservations (
                    run_uid TEXT PRIMARY KEY REFERENCES runs(run_uid),
                    token TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('reserved','committed','abandoned')),
                    run_dir_relpath TEXT NOT NULL,
                    created_utc TEXT NOT NULL,
                    committed_utc TEXT,
                    owner_pid INTEGER,
                    owner_boot_id TEXT,
                    owner_process_start_ticks INTEGER,
                    lease_expires_utc TEXT,
                    prepared_utc TEXT,
                    manifest_sha256 TEXT,
                    updated_utc TEXT
                );

                CREATE TABLE IF NOT EXISTS run_attempts (
                    attempt_uid TEXT PRIMARY KEY,
                    run_uid TEXT NOT NULL REFERENCES runs(run_uid),
                    attempt_no INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('starting','running','completed','failed','aborted','interrupted','failed_before_start','unknown','suspected')),
                    started_utc TEXT,
                    ended_utc TEXT,
                    pid INTEGER,
                    boot_id TEXT,
                    process_start_ticks INTEGER,
                    command_sha256 TEXT,
                    exit_code INTEGER,
                    failure_code TEXT,
                    failure_message TEXT,
                    manifest_sha256 TEXT,
                    launch_intent_utc TEXT,
                    launch_intent_sha256 TEXT,
                    launch_nonce TEXT,
                    diagnostics_relpath TEXT,
                    created_utc TEXT NOT NULL,
                    updated_utc TEXT NOT NULL,
                    UNIQUE(run_uid, attempt_no)
                );

                CREATE TABLE IF NOT EXISTS event_sequences (
                    run_uid TEXT NOT NULL REFERENCES runs(run_uid),
                    attempt_scope TEXT NOT NULL,
                    next_sequence INTEGER NOT NULL,
                    PRIMARY KEY(run_uid, attempt_scope)
                );

                CREATE TABLE IF NOT EXISTS outbox_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    event_sequence INTEGER NOT NULL,
                    run_uid TEXT NOT NULL REFERENCES runs(run_uid),
                    attempt_uid TEXT REFERENCES run_attempts(attempt_uid),
                    attempt_scope TEXT NOT NULL,
                    host_id TEXT NOT NULL REFERENCES hosts(host_id),
                    display_run_id TEXT NOT NULL,
                    occurred_utc TEXT NOT NULL,
                    recorded_utc TEXT NOT NULL,
                    producer_json TEXT NOT NULL,
                    sync_scope TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    canonical_bytes BLOB NOT NULL,
                    prev_record_sha256 TEXT,
                    record_sha256 TEXT NOT NULL UNIQUE,
                    created_utc TEXT NOT NULL,
                    UNIQUE(run_uid, attempt_scope, event_sequence)
                );

                CREATE INDEX IF NOT EXISTS idx_outbox_run_order
                    ON outbox_events(run_uid, attempt_scope, event_sequence);

                CREATE TABLE IF NOT EXISTS sync_state (
                    event_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK(status IN ('pending','retry','synced','dead_letter','local_only')),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_attempt_utc TEXT,
                    next_retry_utc TEXT,
                    synced_utc TEXT,
                    remote_table TEXT,
                    remote_id TEXT,
                    last_error_code TEXT,
                    last_error_message TEXT,
                    updated_utc TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sync_state_orphans (
                    event_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL,
                    observed_utc TEXT NOT NULL,
                    details_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY,
                    run_uid TEXT REFERENCES runs(run_uid),
                    attempt_uid TEXT REFERENCES run_attempts(attempt_uid),
                    severity TEXT NOT NULL CHECK(severity IN ('info','warning','error','critical')),
                    code TEXT NOT NULL,
                    message TEXT NOT NULL,
                    evidence_relpath TEXT,
                    opened_utc TEXT NOT NULL,
                    closed_utc TEXT,
                    details_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS quarantine_events (
                    quarantine_id TEXT PRIMARY KEY,
                    reason_code TEXT NOT NULL,
                    existing_event_id TEXT,
                    candidate_json TEXT NOT NULL,
                    created_utc TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS legacy_registry (
                    source_path TEXT PRIMARY KEY,
                    raw_bytes BLOB NOT NULL,
                    sha256 TEXT NOT NULL,
                    imported_utc TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS legacy_jsonl (
                    source_path TEXT NOT NULL,
                    line_no INTEGER NOT NULL,
                    raw_bytes BLOB NOT NULL,
                    sha256 TEXT NOT NULL,
                    imported_utc TEXT NOT NULL,
                    PRIMARY KEY(source_path, line_no)
                );

                CREATE TABLE IF NOT EXISTS legacy_runs (
                    legacy_key TEXT PRIMARY KEY,
                    source_path TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    imported_utc TEXT NOT NULL
                );

                CREATE TRIGGER IF NOT EXISTS outbox_events_no_update
                BEFORE UPDATE ON outbox_events
                BEGIN
                    SELECT RAISE(ABORT, 'OUTBOX_EVENTS_IMMUTABLE');
                END;

                CREATE TRIGGER IF NOT EXISTS outbox_events_no_delete
                BEFORE DELETE ON outbox_events
                BEGIN
                    SELECT RAISE(ABORT, 'OUTBOX_EVENTS_IMMUTABLE');
                END;
                """
            )
            conn.execute(
                "INSERT INTO schema_meta(key, value) VALUES('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (SCHEMA_VERSION,),
            )
            conn.execute(
                "INSERT INTO schema_meta(key, value) VALUES('created_utc', ?) "
                "ON CONFLICT(key) DO NOTHING",
                (_utc_now(),),
            )

    # ------------------------------------------------------------------ fault
    def _fault(self, point: str, requested: str | None) -> None:
        if requested != point:
            return
        if self.fault_hook is not None:
            self.fault_hook(point)
            return
        mode = os.environ.get("T14_FAULT_MODE", "kill")
        if point == "before_commit_fsync":
            raise OSError(errno.ENOSPC, f"injected ENOSPC at {point}")
        if mode == "kill":
            os.kill(os.getpid(), signal.SIGKILL)
        if mode == "exit":
            os._exit(137)
        raise RuntimeError(f"injected fault at {point}")

    # ------------------------------------------------------------------ host
    def register_host(self, profile: HostProfile | dict) -> dict:
        if isinstance(profile, HostProfile):
            data = {
                "host_id": profile.host_id,
                "host_label": profile.host_label,
                "role": profile.role,
                "os": profile.os_kind,
                "profile_sha256": profile.profile_sha256,
            }
        elif isinstance(profile, dict):
            data = dict(profile)
        else:
            raise T14StoreError("HOST_PROFILE_INVALID", "profile must be HostProfile or dict")
        if not is_host_id(data.get("host_id")):
            raise T14StoreError("HOST_ID_INVALID", "host_id is invalid")
        for key in ("host_label", "role", "os", "profile_sha256"):
            if not isinstance(data.get(key), str) or not data[key]:
                raise T14StoreError("HOST_PROFILE_INVALID", f"host field is invalid: {key}")
        with self._transaction() as conn:
            existing = conn.execute("SELECT * FROM hosts WHERE host_id=?", (data["host_id"],)).fetchone()
            if existing is not None:
                current = dict(existing)
                if current["profile_sha256"] != data["profile_sha256"]:
                    raise T14StoreError(
                        "HOST_PROFILE_CONFLICT",
                        f"host_id already registered with a different profile: {data['host_id']}",
                    )
                return current
            conn.execute(
                "INSERT INTO hosts(host_id, host_label, role, os, profile_sha256, registered_utc) "
                "VALUES(?,?,?,?,?,?)",
                (
                    data["host_id"],
                    data["host_label"],
                    data["role"],
                    data["os"],
                    data["profile_sha256"],
                    self.clock(),
                ),
            )
            return dict(conn.execute("SELECT * FROM hosts WHERE host_id=?", (data["host_id"],)).fetchone())

    # ------------------------------------------------------------- event build
    def _last_record_sha_locked(self, conn: sqlite3.Connection) -> str | None:
        row = conn.execute("SELECT record_sha256 FROM outbox_events ORDER BY id DESC LIMIT 1").fetchone()
        return row["record_sha256"] if row is not None else None

    def _next_sequence_locked(self, conn: sqlite3.Connection, run_uid: str, attempt_scope: str) -> int:
        row = conn.execute(
            "SELECT next_sequence FROM event_sequences WHERE run_uid=? AND attempt_scope=?",
            (run_uid, attempt_scope),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO event_sequences(run_uid, attempt_scope, next_sequence) VALUES(?,?,?)",
                (run_uid, attempt_scope, 2),
            )
            return 1
        current = int(row["next_sequence"])
        if current > 9999999999:
            raise T14StoreError("EVENT_SEQUENCE_EXHAUSTED", "event_sequence exhausted")
        conn.execute(
            "UPDATE event_sequences SET next_sequence=? WHERE run_uid=? AND attempt_scope=?",
            (current + 1, run_uid, attempt_scope),
        )
        return current

    def _build_event_locked(
        self,
        conn: sqlite3.Connection,
        *,
        run_uid: str,
        attempt_uid: str | None,
        event_type: str,
        payload: dict,
        host_id: str,
        display_run_id: str,
        event_sequence: int,
        occurred_utc: str | None = None,
        recorded_utc: str | None = None,
        sync_scope: str = "remote",
        producer: dict | None = None,
    ) -> dict:
        event = {
            "schema_version": "1.0",
            "event_id": new_event_id(),
            "idempotency_key": expected_idempotency_key(run_uid, attempt_uid, event_type, event_sequence),
            "event_type": event_type,
            "event_sequence": event_sequence,
            "occurred_utc": occurred_utc or self.clock(),
            "recorded_utc": recorded_utc or self.clock(),
            "host_id": host_id,
            "run_uid": run_uid,
            "attempt_uid": attempt_uid,
            "display_run_id": display_run_id,
            "producer": producer or {"component": "t14_sqlite_prototype", "version": "0.1.0"},
            "sync_scope": sync_scope,
            "payload": payload,
            "prev_record_sha256": self._last_record_sha_locked(conn),
            "record_sha256": "0" * 64,
        }
        event["record_sha256"] = compute_record_sha256(event)
        validate_event(event, expected_prev=event["prev_record_sha256"])
        return event

    def build_event(
        self,
        *,
        run_uid: str,
        attempt_uid: str | None,
        event_type: str,
        event_sequence: int,
        host_id: str,
        display_run_id: str,
        payload: dict,
        occurred_utc: str | None = None,
        recorded_utc: str | None = None,
        sync_scope: str = "remote",
        producer: dict | None = None,
    ) -> dict:
        with self._transaction() as conn:
            return self._build_event_locked(
                conn,
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                event_type=event_type,
                payload=payload,
                host_id=host_id,
                display_run_id=display_run_id,
                event_sequence=event_sequence,
                occurred_utc=occurred_utc,
                recorded_utc=recorded_utc,
                sync_scope=sync_scope,
                producer=producer,
            )

    # ------------------------------------------------------------- event append
    def _insert_event_locked(self, conn: sqlite3.Connection, event: dict) -> AppendResult:
        validate_event(event, expected_prev=event["prev_record_sha256"])
        run = conn.execute(
            "SELECT * FROM runs WHERE run_uid=?",
            (event["run_uid"],),
        ).fetchone()
        if run is None:
            raise T14StoreError("RUN_NOT_FOUND", f"run not found for event: {event['run_uid']}")
        if run["host_id"] != event["host_id"]:
            raise T14StoreError("EVENT_HOST_MISMATCH", "event host_id does not match the run")
        if run["display_run_id"] != event["display_run_id"]:
            raise T14StoreError("EVENT_DISPLAY_ID_MISMATCH", "event display_run_id does not match the run")
        if event["attempt_uid"] is not None:
            attempt = conn.execute(
                "SELECT run_uid FROM run_attempts WHERE attempt_uid=?",
                (event["attempt_uid"],),
            ).fetchone()
            if attempt is None or attempt["run_uid"] != event["run_uid"]:
                raise T14StoreError(
                    "EVENT_ATTEMPT_SCOPE_MISMATCH",
                    "event attempt_uid does not belong to the event run_uid",
                )
        canonical = canonical_event_bytes(event)
        existing_by_id = conn.execute(
            "SELECT * FROM outbox_events WHERE event_id=?", (event["event_id"],)
        ).fetchone()
        if existing_by_id is not None:
            stored = dict(existing_by_id)
            if stored["canonical_bytes"] == canonical:
                return AppendResult("duplicate", event=stored)
            qid = self._quarantine_locked(
                conn,
                "OUTBOX_EVENT_ID_CONFLICT",
                event["event_id"],
                event,
            )
            return AppendResult("conflict", error_code="OUTBOX_EVENT_ID_CONFLICT", quarantine_id=qid)
        actual_prev = self._last_record_sha_locked(conn)
        if event["prev_record_sha256"] != actual_prev:
            raise T14StoreError(
                "OUTBOX_CHAIN_MISMATCH",
                "prev_record_sha256 does not match the current outbox tail",
            )
        existing_by_key = conn.execute(
            "SELECT * FROM outbox_events WHERE idempotency_key=?", (event["idempotency_key"],)
        ).fetchone()
        if existing_by_key is not None:
            stored = dict(existing_by_key)
            if stored["event_id"] == event["event_id"] and stored["canonical_bytes"] == canonical:
                return AppendResult("duplicate", event=stored)
            qid = self._quarantine_locked(
                conn,
                "IDEMPOTENCY_CONFLICT",
                stored["event_id"],
                event,
            )
            return AppendResult("conflict", error_code="IDEMPOTENCY_CONFLICT", quarantine_id=qid)
        existing_scope = conn.execute(
            "SELECT * FROM outbox_events WHERE run_uid=? AND attempt_scope=? AND event_sequence=?",
            (event["run_uid"], event["attempt_uid"] or "none", event["event_sequence"]),
        ).fetchone()
        if existing_scope is not None:
            stored = dict(existing_scope)
            if stored["event_id"] == event["event_id"] and stored["canonical_bytes"] == canonical:
                return AppendResult("duplicate", event=stored)
            qid = self._quarantine_locked(
                conn,
                "EVENT_SEQUENCE_CONFLICT",
                stored["event_id"],
                event,
            )
            return AppendResult("conflict", error_code="EVENT_SEQUENCE_CONFLICT", quarantine_id=qid)
        if event["event_type"] == "attempt_started":
            # A second attempt_started for the same attempt is not a new
            # lifecycle event.  Exact duplicates were returned above; anything
            # else is a late or fabricated start and must not create a second
            # start record.
            attempt_row = conn.execute(
                "SELECT status FROM run_attempts WHERE attempt_uid=?",
                (event["attempt_uid"],),
            ).fetchone()
            if attempt_row is None:
                raise T14StoreError(
                    "EVENT_ATTEMPT_SCOPE_MISMATCH",
                    "attempt_started has no attempt row",
                )
            already_started = conn.execute(
                "SELECT 1 FROM outbox_events WHERE attempt_uid=? AND event_type='attempt_started' LIMIT 1",
                (event["attempt_uid"],),
            ).fetchone()
            if already_started is not None:
                raise T14StoreError(
                    "ATTEMPT_ALREADY_STARTED",
                    f"attempt_started already exists for attempt: {event['attempt_uid']}",
                )
            if attempt_row["status"] not in {"starting", "running"}:
                raise T14StoreError(
                    "ATTEMPT_NOT_STARTABLE",
                    f"attempt is already terminal: {attempt_row['status']}",
                )
            current_uid = run["current_attempt_uid"]
            if current_uid is not None and current_uid != event["attempt_uid"]:
                current = conn.execute(
                    "SELECT status FROM run_attempts WHERE attempt_uid=?",
                    (current_uid,),
                ).fetchone()
                if current is not None and current["status"] in {"starting", "running"}:
                    raise T14StoreError(
                        "ATTEMPT_ALREADY_ACTIVE",
                        f"another attempt is active for run: {current_uid}",
                    )
        conn.execute(
            """
            INSERT INTO outbox_events(
                event_id, idempotency_key, event_type, event_sequence, run_uid,
                attempt_uid, attempt_scope, host_id, display_run_id, occurred_utc,
                recorded_utc, producer_json, sync_scope, payload_json, canonical_bytes,
                prev_record_sha256, record_sha256, created_utc
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                event["event_id"],
                event["idempotency_key"],
                event["event_type"],
                event["event_sequence"],
                event["run_uid"],
                event["attempt_uid"],
                event["attempt_uid"] or "none",
                event["host_id"],
                event["display_run_id"],
                event["occurred_utc"],
                event["recorded_utc"],
                json.dumps(event["producer"], ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                event["sync_scope"],
                json.dumps(event["payload"], ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                canonical,
                event["prev_record_sha256"],
                event["record_sha256"],
                self.clock(),
            ),
        )
        conn.execute(
            "INSERT INTO sync_state(event_id, status, attempts, updated_utc) VALUES(?,?,0,?)",
            (
                event["event_id"],
                "local_only" if event["sync_scope"] == "local_only" else "pending",
                self.clock(),
            ),
        )
        row = conn.execute("SELECT * FROM outbox_events WHERE event_id=?", (event["event_id"],)).fetchone()
        return AppendResult("inserted", event=dict(row))

    def _quarantine_locked(
        self,
        conn: sqlite3.Connection,
        reason_code: str,
        existing_event_id: str | None,
        candidate: dict,
    ) -> str:
        qid = uuid7()
        conn.execute(
            "INSERT INTO quarantine_events(quarantine_id, reason_code, existing_event_id, candidate_json, created_utc) "
            "VALUES(?,?,?,?,?)",
            (
                qid,
                reason_code,
                existing_event_id,
                json.dumps(candidate, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                self.clock(),
            ),
        )
        return qid

    def append_event(self, event: dict, *, fault: str | None = None) -> AppendResult:
        self._fault("before_transaction", fault)
        with self._transaction() as conn:
            # A replay of an already durable event is idempotent even when the
            # chain head has advanced.  A different candidate with the same
            # event_id is quarantined before any chain-head comparison.
            existing_by_id = conn.execute(
                "SELECT * FROM outbox_events WHERE event_id=?", (event.get("event_id"),)
            ).fetchone()
            if existing_by_id is not None:
                result = self._insert_event_locked(conn, event)
                return result
            current_prev = self._last_record_sha_locked(conn)
            if event.get("prev_record_sha256") != current_prev:
                raise T14StoreError(
                    "OUTBOX_CHAIN_MISMATCH",
                    f"event prev_record_sha256 must be {current_prev!r}, "
                    f"got {event.get('prev_record_sha256')!r}",
                )
            result = self._insert_event_locked(conn, event)
            self._fault("after_event_insert", fault)
            if fault == "before_commit_fsync":
                raise OSError(errno.ENOSPC, "injected ENOSPC before commit")
            return result

    # -------------------------------------------------------------- reservation
    def reserve_run(
        self,
        *,
        host_id: str,
        display_run_id: str,
        stage: str,
        body: str | None,
        run_dir_relpath: str,
        run_uid: str | None = None,
        token: str | None = None,
        owner_pid: int | None = None,
        owner_boot_id: str | None = None,
        owner_process_start_ticks: int | None = None,
        lease_seconds: int = 0,
        fault: str | None = None,
    ) -> ReservationResult:
        if not is_host_id(host_id):
            raise T14StoreError("HOST_ID_INVALID", f"host_id is invalid: {host_id!r}")
        validate_display_run_id(display_run_id)
        run_uid = run_uid or new_run_uid()
        validate_uuid7(run_uid, label="run_uid")
        token = token or uuid7()
        validate_uuid7(token, label="reservation token")
        if stage not in {"ic", "settle", "impact", "analysis"}:
            raise T14StoreError("STAGE_INVALID", f"stage is invalid: {stage!r}")
        if body not in {None, "target", "impactor", "combined"}:
            raise T14StoreError("BODY_INVALID", f"body is invalid: {body!r}")
        if owner_pid is not None and (not isinstance(owner_pid, int) or owner_pid < 1):
            raise T14StoreError("OWNER_PID_INVALID", "owner_pid must be a positive integer")
        if lease_seconds < 0:
            raise T14StoreError("LEASE_INVALID", "lease_seconds must be >= 0")
        owner_boot_id = owner_boot_id if owner_boot_id is not None else _boot_id()
        owner_process_start_ticks = (
            owner_process_start_ticks
            if owner_process_start_ticks is not None
            else (_process_start_ticks(owner_pid) if owner_pid is not None else None)
        )
        from .events import _require_relative_path  # local import keeps validation in one place

        _require_relative_path(run_dir_relpath, label="run_dir_relpath")

        self._fault("before_transaction", fault)
        with self._transaction() as conn:
            host = conn.execute("SELECT * FROM hosts WHERE host_id=?", (host_id,)).fetchone()
            if host is None:
                raise T14StoreError("HOST_NOT_REGISTERED", f"host is not registered: {host_id}")
            existing = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            if existing is not None:
                current = dict(existing)
                if (
                    current["host_id"] == host_id
                    and current["display_run_id"] == display_run_id
                    and current["stage"] == stage
                    and current["body"] == body
                    and current["run_dir_relpath"] == run_dir_relpath
                ):
                    if current["status"] != "reserved":
                        raise T14StoreError(
                            "RUN_NOT_RESERVABLE",
                            f"run is no longer reservable: {current['status']}",
                        )
                    reservation = conn.execute(
                        "SELECT * FROM reservations WHERE run_uid=?", (run_uid,)
                    ).fetchone()
                    event = conn.execute(
                        "SELECT * FROM outbox_events WHERE run_uid=? AND attempt_scope='none' AND event_sequence=1",
                        (run_uid,),
                    ).fetchone()
                    if reservation is None or event is None:
                        raise T14StoreError(
                            "RESERVATION_INCOMPLETE",
                            f"existing run is missing its reservation or first event: {run_uid}",
                        )
                    return ReservationResult(
                        run_uid=run_uid,
                        token=dict(reservation)["token"],
                        duplicate=True,
                        event=dict(event),
                        run=current,
                    )
                raise T14StoreError(
                    "RUN_UID_CONFLICT",
                    f"run_uid already exists with different reservation data: {run_uid}",
                )
            display = conn.execute(
                "SELECT * FROM runs WHERE host_id=? AND display_run_id=?",
                (host_id, display_run_id),
            ).fetchone()
            if display is not None:
                raise T14StoreError(
                    "DISPLAY_ID_CONFLICT",
                    f"display_run_id already exists on this host: {display_run_id}",
                )
            now = self.clock()
            conn.execute(
                "INSERT INTO runs(run_uid, display_run_id, host_id, stage, body, status, run_dir_relpath, "
                "created_utc, updated_utc, current_attempt_uid, legacy, metadata_json) "
                "VALUES(?,?,?,?,?, 'reserved', ?, ?, ?, NULL, 0, '{}')",
                (run_uid, display_run_id, host_id, stage, body, run_dir_relpath, now, now),
            )
            lease_expires = _lease_expiry(lease_seconds, now=now)
            conn.execute(
                "INSERT INTO reservations(run_uid, token, status, run_dir_relpath, created_utc, committed_utc, "
                "owner_pid, owner_boot_id, owner_process_start_ticks, lease_expires_utc, prepared_utc, "
                "manifest_sha256, updated_utc) "
                "VALUES(?,?,'reserved',?,?,NULL,?,?,?,?,NULL,NULL,?)",
                (
                    run_uid,
                    token,
                    run_dir_relpath,
                    now,
                    owner_pid,
                    owner_boot_id,
                    owner_process_start_ticks,
                    lease_expires,
                    now,
                ),
            )
            self._fault("after_run_insert", fault)
            sequence = self._next_sequence_locked(conn, run_uid, "none")
            event = self._build_event_locked(
                conn,
                run_uid=run_uid,
                attempt_uid=None,
                event_type="run_reserved",
                payload={"stage": stage, "body": body, "run_dir_relpath": run_dir_relpath},
                host_id=host_id,
                display_run_id=display_run_id,
                event_sequence=sequence,
            )
            result = self._insert_event_locked(conn, event)
            if result.status != "inserted":
                raise T14StoreError(
                    result.error_code or "RESERVATION_EVENT_CONFLICT",
                    "run_reserved event was not inserted",
                )
            self._fault("after_event_insert", fault)
            if fault == "before_commit_fsync":
                raise OSError(errno.ENOSPC, "injected ENOSPC before reservation commit")
            run = dict(conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone())
            return ReservationResult(
                run_uid=run_uid,
                token=token,
                duplicate=False,
                event=event,
                run=run,
            )

    def commit_reservation(self, run_uid: str, token: str, *, fault: str | None = None) -> dict:
        with self._transaction() as conn:
            reservation = conn.execute(
                "SELECT * FROM reservations WHERE run_uid=?", (run_uid,)
            ).fetchone()
            if reservation is None:
                raise T14StoreError("RESERVATION_NOT_FOUND", f"reservation not found: {run_uid}")
            if reservation["token"] != token:
                raise T14StoreError("RESERVATION_TOKEN_MISMATCH", "reservation token mismatch")
            if reservation["status"] == "committed":
                return dict(reservation)
            if reservation["status"] != "reserved":
                raise T14StoreError("INVALID_TRANSITION", f"reservation status is {reservation['status']}")
            now = self.clock()
            conn.execute(
                "UPDATE reservations SET status='committed', committed_utc=?, updated_utc=? WHERE run_uid=?",
                (now, now, run_uid),
            )
            conn.execute("UPDATE runs SET updated_utc=? WHERE run_uid=?", (now, run_uid))
            result = dict(conn.execute("SELECT * FROM reservations WHERE run_uid=?", (run_uid,)).fetchone())
        self._fault("after_commit", fault)
        return result

    def mark_reservation_preparing(
        self,
        run_uid: str,
        token: str,
        *,
        manifest_sha256: str,
        owner_pid: int | None = None,
        owner_boot_id: str | None = None,
        owner_process_start_ticks: int | None = None,
        lease_seconds: int = 60,
    ) -> dict:
        """Mark RUN_DIR/manifest preparation without starting a process."""
        if not isinstance(manifest_sha256, str) or len(manifest_sha256) != 64:
            raise T14StoreError("MANIFEST_SHA_INVALID", "manifest_sha256 must be 64 hex characters")
        with self._transaction() as conn:
            reservation = conn.execute(
                "SELECT * FROM reservations WHERE run_uid=?", (run_uid,)
            ).fetchone()
            if reservation is None:
                raise T14StoreError("RESERVATION_NOT_FOUND", f"reservation not found: {run_uid}")
            if reservation["token"] != token:
                raise T14StoreError("RESERVATION_TOKEN_MISMATCH", "reservation token mismatch")
            if reservation["status"] != "committed":
                raise T14StoreError("RESERVATION_NOT_COMMITTED", "reservation must be committed")
            now = self.clock()
            conn.execute(
                "UPDATE reservations SET prepared_utc=?, manifest_sha256=?, owner_pid=?, "
                "owner_boot_id=?, owner_process_start_ticks=?, lease_expires_utc=?, updated_utc=? "
                "WHERE run_uid=?",
                (
                    now,
                    manifest_sha256,
                    owner_pid if owner_pid is not None else reservation["owner_pid"],
                    owner_boot_id if owner_boot_id is not None else reservation["owner_boot_id"],
                    (
                        owner_process_start_ticks
                        if owner_process_start_ticks is not None
                        else reservation["owner_process_start_ticks"]
                    ),
                    _lease_expiry(lease_seconds, now=now),
                    now,
                    run_uid,
                ),
            )
            return dict(conn.execute("SELECT * FROM reservations WHERE run_uid=?", (run_uid,)).fetchone())

    def renew_reservation_lease(self, run_uid: str, token: str, *, lease_seconds: int = 60) -> dict:
        if lease_seconds <= 0:
            raise T14StoreError("LEASE_INVALID", "lease_seconds must be positive")
        with self._transaction() as conn:
            reservation = conn.execute(
                "SELECT * FROM reservations WHERE run_uid=?", (run_uid,)
            ).fetchone()
            if reservation is None:
                raise T14StoreError("RESERVATION_NOT_FOUND", f"reservation not found: {run_uid}")
            if reservation["token"] != token:
                raise T14StoreError("RESERVATION_TOKEN_MISMATCH", "reservation token mismatch")
            if reservation["status"] not in {"reserved", "committed"}:
                raise T14StoreError("INVALID_TRANSITION", "reservation is not renewable")
            now = self.clock()
            conn.execute(
                "UPDATE reservations SET lease_expires_utc=?, updated_utc=? WHERE run_uid=?",
                (_lease_expiry(lease_seconds, now=now), now, run_uid),
            )
            return dict(conn.execute("SELECT * FROM reservations WHERE run_uid=?", (run_uid,)).fetchone())

    # ------------------------------------------------------------------ attempt
    def prepare_attempt(
        self,
        *,
        run_uid: str,
        token: str,
        command_sha256: str,
        attempt_no: int | None = None,
    ) -> AttemptResult:
        """Create a ``starting`` attempt row before the process is launched.

        No ``attempt_started`` event is appended here.  That keeps the crash
        window between RUN_DIR creation and process launch explicit: recovery
        can seal a starting attempt as ``failed_before_start`` without
        inventing a process that never existed.
        """
        validate_uuid7(run_uid, label="run_uid")
        validate_uuid7(token, label="reservation token")
        if not isinstance(command_sha256, str) or len(command_sha256) != 64:
            raise T14StoreError("COMMAND_SHA_INVALID", "command_sha256 must be 64 hex characters")
        with self._transaction() as conn:
            run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            if run is None:
                raise T14StoreError("RUN_NOT_FOUND", f"run not found: {run_uid}")
            reservation = conn.execute(
                "SELECT * FROM reservations WHERE run_uid=?", (run_uid,)
            ).fetchone()
            if reservation is None:
                raise T14StoreError("RESERVATION_NOT_FOUND", f"reservation not found: {run_uid}")
            if reservation["token"] != token:
                raise T14StoreError("RESERVATION_TOKEN_MISMATCH", "reservation token mismatch")
            if reservation["status"] != "committed":
                raise T14StoreError("RESERVATION_NOT_COMMITTED", "reservation must be committed")
            if run["status"] not in {"reserved", "running"}:
                raise T14StoreError("INVALID_TRANSITION", f"run status is {run['status']}")
            active = conn.execute(
                "SELECT * FROM run_attempts WHERE run_uid=? AND status IN ('starting','running')",
                (run_uid,),
            ).fetchone()
            if active is not None:
                raise T14StoreError("ACTIVE_ATTEMPT_EXISTS", f"active attempt exists: {active['attempt_uid']}")
            if attempt_no is None:
                row = conn.execute(
                    "SELECT COALESCE(MAX(attempt_no), 0) AS n FROM run_attempts WHERE run_uid=?",
                    (run_uid,),
                ).fetchone()
                attempt_no = int(row["n"]) + 1
            if not isinstance(attempt_no, int) or attempt_no < 1:
                raise T14StoreError("ATTEMPT_NO_INVALID", "attempt_no must be positive")
            attempt_uid = new_attempt_uid()
            now = self.clock()
            conn.execute(
                "INSERT INTO run_attempts(attempt_uid, run_uid, attempt_no, status, started_utc, "
                "pid, boot_id, process_start_ticks, command_sha256, created_utc, updated_utc) "
                "VALUES(?,?,?,'starting',NULL,NULL,NULL,NULL,?,?,?)",
                (attempt_uid, run_uid, attempt_no, command_sha256, now, now),
            )
            return AttemptResult(
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                attempt_no=attempt_no,
                event=None,
            )

    def record_launch_intent(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        token: str,
        command_sha256: str,
        launch_intent_sha256: str,
        launch_nonce: str,
    ) -> dict:
        """Persist the decision to launch before any process is created.

        This is the B7 boundary.  A starting attempt without this marker can
        still be sealed as ``failed_before_start`` because no launch decision
        was durable.  Once the marker exists, absence of process evidence is
        ambiguity, not proof that no process started.
        """
        validate_uuid7(run_uid, label="run_uid")
        validate_uuid7(attempt_uid, label="attempt_uid")
        validate_uuid7(token, label="reservation token")
        if not isinstance(command_sha256, str) or len(command_sha256) != 64:
            raise T14StoreError("COMMAND_SHA_INVALID", "command_sha256 must be 64 hex characters")
        if not isinstance(launch_intent_sha256, str) or len(launch_intent_sha256) != 64:
            raise T14StoreError(
                "LAUNCH_INTENT_SHA_INVALID", "launch_intent_sha256 must be 64 hex characters"
            )
        if not isinstance(launch_nonce, str) or not launch_nonce:
            raise T14StoreError("LAUNCH_NONCE_INVALID", "launch_nonce must be non-empty")
        with self._transaction() as conn:
            run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            if run is None:
                raise T14StoreError("RUN_NOT_FOUND", f"run not found: {run_uid}")
            if run["status"] not in {"reserved", "running"}:
                raise T14StoreError("INVALID_TRANSITION", f"run status is {run['status']}")
            reservation = conn.execute(
                "SELECT * FROM reservations WHERE run_uid=?", (run_uid,)
            ).fetchone()
            if reservation is None:
                raise T14StoreError("RESERVATION_NOT_FOUND", f"reservation not found: {run_uid}")
            if reservation["token"] != token:
                raise T14StoreError("RESERVATION_TOKEN_MISMATCH", "reservation token mismatch")
            if reservation["status"] != "committed":
                raise T14StoreError("RESERVATION_NOT_COMMITTED", "reservation must be committed")
            attempt = conn.execute(
                "SELECT * FROM run_attempts WHERE attempt_uid=? AND run_uid=?",
                (attempt_uid, run_uid),
            ).fetchone()
            if attempt is None:
                raise T14StoreError("ATTEMPT_NOT_FOUND", f"attempt not found: {attempt_uid}")
            if attempt["status"] != "starting":
                raise T14StoreError("INVALID_TRANSITION", f"attempt status is {attempt['status']}")
            if attempt["command_sha256"] != command_sha256:
                raise T14StoreError("COMMAND_SHA_MISMATCH", "command_sha256 does not match attempt")
            if attempt["launch_intent_utc"] is not None:
                if (
                    attempt["launch_intent_sha256"] == launch_intent_sha256
                    and attempt["launch_nonce"] == launch_nonce
                ):
                    return dict(attempt)
                raise T14StoreError(
                    "LAUNCH_INTENT_CONFLICT", "launch intent already exists with different data"
                )
            now = self.clock()
            conn.execute(
                "UPDATE run_attempts SET launch_intent_utc=?, launch_intent_sha256=?, "
                "launch_nonce=?, updated_utc=? WHERE attempt_uid=?",
                (now, launch_intent_sha256, launch_nonce, now, attempt_uid),
            )
            return dict(
                conn.execute("SELECT * FROM run_attempts WHERE attempt_uid=?", (attempt_uid,)).fetchone()
            )

    def start_prepared_attempt(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        token: str,
        pid: int,
        command_sha256: str,
        boot_id: str | None = None,
        process_start_ticks: int | None = None,
    ) -> AttemptResult:
        """Confirm a launched process and append the ``attempt_started`` event."""
        validate_uuid7(run_uid, label="run_uid")
        validate_uuid7(attempt_uid, label="attempt_uid")
        validate_uuid7(token, label="reservation token")
        if not isinstance(pid, int) or pid < 1:
            raise T14StoreError("PID_INVALID", "pid must be a positive integer")
        if not isinstance(command_sha256, str) or len(command_sha256) != 64:
            raise T14StoreError("COMMAND_SHA_INVALID", "command_sha256 must be 64 hex characters")
        boot_id = boot_id if boot_id is not None else _boot_id()
        process_start_ticks = (
            process_start_ticks
            if process_start_ticks is not None
            else _process_start_ticks(pid)
        )
        if process_start_ticks is None:
            raise T14StoreError("PROCESS_START_TICKS_UNKNOWN", "cannot verify process start ticks")
        state = _process_state(pid, boot_id, process_start_ticks)
        if state != "live":
            raise T14StoreError(
                "PROCESS_NOT_LIVE",
                f"process must be live before attempt_started is committed: {state}",
            )
        with self._transaction() as conn:
            run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            if run is None:
                raise T14StoreError("RUN_NOT_FOUND", f"run not found: {run_uid}")
            reservation = conn.execute(
                "SELECT * FROM reservations WHERE run_uid=?", (run_uid,)
            ).fetchone()
            if reservation is None:
                raise T14StoreError("RESERVATION_NOT_FOUND", f"reservation not found: {run_uid}")
            if reservation["token"] != token:
                raise T14StoreError("RESERVATION_TOKEN_MISMATCH", "reservation token mismatch")
            if reservation["status"] != "committed":
                raise T14StoreError("RESERVATION_NOT_COMMITTED", "reservation must be committed")
            attempt = conn.execute(
                "SELECT * FROM run_attempts WHERE attempt_uid=? AND run_uid=?",
                (attempt_uid, run_uid),
            ).fetchone()
            if attempt is None:
                raise T14StoreError("ATTEMPT_NOT_FOUND", f"attempt not found: {attempt_uid}")
            if attempt["status"] != "starting":
                raise T14StoreError("INVALID_TRANSITION", f"attempt status is {attempt['status']}")
            validate_transition("attempt", "starting", "running")
            validate_transition("run", run["status"], "running")
            now = self.clock()
            conn.execute(
                "UPDATE run_attempts SET status='running', started_utc=?, pid=?, boot_id=?, "
                "process_start_ticks=?, updated_utc=? WHERE attempt_uid=?",
                (now, pid, boot_id, process_start_ticks, now, attempt_uid),
            )
            sequence = self._next_sequence_locked(conn, run_uid, attempt_uid)
            event = self._build_event_locked(
                conn,
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                event_type="attempt_started",
                payload={
                    "attempt_no": int(attempt["attempt_no"]),
                    "pid": pid,
                    "boot_id": boot_id,
                    "process_start_ticks": process_start_ticks,
                    "command_sha256": command_sha256,
                },
                host_id=run["host_id"],
                display_run_id=run["display_run_id"],
                event_sequence=sequence,
            )
            result = self._insert_event_locked(conn, event)
            if result.status != "inserted":
                raise T14StoreError(result.error_code or "ATTEMPT_EVENT_CONFLICT", "attempt_started not inserted")
            conn.execute(
                "UPDATE runs SET status='running', current_attempt_uid=?, updated_utc=? WHERE run_uid=?",
                (attempt_uid, now, run_uid),
            )
            return AttemptResult(
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                attempt_no=int(attempt["attempt_no"]),
                event=event,
            )

    def start_attempt(
        self,
        *,
        run_uid: str,
        pid: int,
        command_sha256: str,
        boot_id: str | None = None,
        process_start_ticks: int | None = None,
        attempt_no: int | None = None,
        fault: str | None = None,
    ) -> AttemptResult:
        validate_uuid7(run_uid, label="run_uid")
        if not isinstance(pid, int) or pid < 1:
            raise T14StoreError("PID_INVALID", "pid must be a positive integer")
        if not isinstance(command_sha256, str) or len(command_sha256) != 64:
            raise T14StoreError("COMMAND_SHA_INVALID", "command_sha256 must be 64 hex characters")
        boot_id = boot_id or _boot_id()
        process_start_ticks = process_start_ticks if process_start_ticks is not None else _process_start_ticks(pid)
        with self._transaction() as conn:
            run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            if run is None:
                raise T14StoreError("RUN_NOT_FOUND", f"run not found: {run_uid}")
            if run["status"] not in {"reserved", "running"}:
                raise T14StoreError("INVALID_TRANSITION", f"run status is {run['status']}")
            reservation = conn.execute(
                "SELECT * FROM reservations WHERE run_uid=?", (run_uid,)
            ).fetchone()
            if reservation is None:
                raise T14StoreError("RESERVATION_NOT_FOUND", f"reservation not found: {run_uid}")
            if reservation["status"] != "committed":
                raise T14StoreError(
                    "RESERVATION_NOT_COMMITTED",
                    f"reservation must be committed before process start: {reservation['status']}",
                )
            active = conn.execute(
                "SELECT * FROM run_attempts WHERE run_uid=? AND status IN ('starting','running')",
                (run_uid,),
            ).fetchone()
            if active is not None:
                raise T14StoreError("ACTIVE_ATTEMPT_EXISTS", f"active attempt exists: {active['attempt_uid']}")
            if attempt_no is None:
                row = conn.execute(
                    "SELECT COALESCE(MAX(attempt_no), 0) AS n FROM run_attempts WHERE run_uid=?",
                    (run_uid,),
                ).fetchone()
                attempt_no = int(row["n"]) + 1
            if not isinstance(attempt_no, int) or attempt_no < 1:
                raise T14StoreError("ATTEMPT_NO_INVALID", "attempt_no must be positive")
            attempt_uid = new_attempt_uid()
            now = self.clock()
            conn.execute(
                "INSERT INTO run_attempts(attempt_uid, run_uid, attempt_no, status, started_utc, "
                "pid, boot_id, process_start_ticks, command_sha256, created_utc, updated_utc) "
                "VALUES(?,?,?,'running',?,?,?,?,?,?,?)",
                (
                    attempt_uid,
                    run_uid,
                    attempt_no,
                    now,
                    pid,
                    boot_id,
                    process_start_ticks,
                    command_sha256,
                    now,
                    now,
                ),
            )
            sequence = self._next_sequence_locked(conn, run_uid, attempt_uid)
            event = self._build_event_locked(
                conn,
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                event_type="attempt_started",
                payload={
                    "attempt_no": attempt_no,
                    "pid": pid,
                    "boot_id": boot_id,
                    "process_start_ticks": process_start_ticks if process_start_ticks is not None else 0,
                    "command_sha256": command_sha256,
                },
                host_id=run["host_id"],
                display_run_id=run["display_run_id"],
                event_sequence=sequence,
            )
            result = self._insert_event_locked(conn, event)
            if result.status != "inserted":
                raise T14StoreError(result.error_code or "ATTEMPT_EVENT_CONFLICT", "attempt_started not inserted")
            conn.execute(
                "UPDATE runs SET status='running', current_attempt_uid=?, updated_utc=? WHERE run_uid=?",
                (attempt_uid, now, run_uid),
            )
            self._fault("after_event_insert", fault)
            return AttemptResult(run_uid=run_uid, attempt_uid=attempt_uid, attempt_no=attempt_no, event=event)

    def record_heartbeat(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        heartbeat_seq: int,
        elapsed_seconds: float,
    ) -> dict:
        validate_uuid7(run_uid, label="run_uid")
        validate_uuid7(attempt_uid, label="attempt_uid")
        with self._transaction() as conn:
            attempt = conn.execute(
                "SELECT * FROM run_attempts WHERE attempt_uid=? AND run_uid=?",
                (attempt_uid, run_uid),
            ).fetchone()
            if attempt is None:
                raise T14StoreError("ATTEMPT_NOT_FOUND", f"attempt not found: {attempt_uid}")
            if attempt["status"] != "running":
                raise T14StoreError("INVALID_TRANSITION", f"attempt status is {attempt['status']}")
            run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            sequence = self._next_sequence_locked(conn, run_uid, attempt_uid)
            event = self._build_event_locked(
                conn,
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                event_type="attempt_heartbeat",
                payload={"heartbeat_seq": heartbeat_seq, "elapsed_seconds": elapsed_seconds},
                host_id=run["host_id"],
                display_run_id=run["display_run_id"],
                event_sequence=sequence,
            )
            result = self._insert_event_locked(conn, event)
            if result.status != "inserted":
                raise T14StoreError(result.error_code or "HEARTBEAT_EVENT_CONFLICT", "heartbeat not inserted")
            return event

    def attach_process_evidence(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        pid: int,
        boot_id: str,
        process_start_ticks: int,
        mark_running: bool = False,
    ) -> dict:
        """Attach observed PID identity to a prepared attempt without faking start.

        This is used by the runner recovery path when a process was launched but
        the ``attempt_started`` transaction did not commit.  The attempt remains
        ``starting``; the caller must either call ``start_prepared_attempt`` after
        verifying liveness or let recovery seal it.
        """
        validate_uuid7(run_uid, label="run_uid")
        validate_uuid7(attempt_uid, label="attempt_uid")
        if not isinstance(pid, int) or pid < 1:
            raise T14StoreError("PID_INVALID", "pid must be a positive integer")
        if not isinstance(boot_id, str) or not boot_id:
            raise T14StoreError("BOOT_ID_INVALID", "boot_id must be a non-empty string")
        if not isinstance(process_start_ticks, int) or process_start_ticks < 0:
            raise T14StoreError("PROCESS_START_TICKS_INVALID", "process_start_ticks must be >= 0")
        with self._transaction() as conn:
            attempt = conn.execute(
                "SELECT * FROM run_attempts WHERE attempt_uid=? AND run_uid=?",
                (attempt_uid, run_uid),
            ).fetchone()
            if attempt is None:
                raise T14StoreError("ATTEMPT_NOT_FOUND", f"attempt not found: {attempt_uid}")
            if attempt["status"] != "starting":
                raise T14StoreError("INVALID_TRANSITION", f"attempt status is {attempt['status']}")
            now = self.clock()
            if mark_running:
                validate_transition("attempt", "starting", "running")
                conn.execute(
                    "UPDATE run_attempts SET status='running', started_utc=?, pid=?, boot_id=?, "
                    "process_start_ticks=?, updated_utc=? WHERE attempt_uid=?",
                    (now, pid, boot_id, process_start_ticks, now, attempt_uid),
                )
            else:
                conn.execute(
                    "UPDATE run_attempts SET pid=?, boot_id=?, process_start_ticks=?, updated_utc=? "
                    "WHERE attempt_uid=?",
                    (pid, boot_id, process_start_ticks, now, attempt_uid),
                )
            return dict(
                conn.execute("SELECT * FROM run_attempts WHERE attempt_uid=?", (attempt_uid,)).fetchone()
            )

    def record_artifact(
        self,
        *,
        run_uid: str,
        attempt_uid: str | None,
        artifact_id: str,
        kind: str,
        relative_path: str,
        sha256: str,
        size_bytes: int,
        storage_tier: str = "wsl",
    ) -> dict:
        validate_uuid7(run_uid, label="run_uid")
        if attempt_uid is not None:
            validate_uuid7(attempt_uid, label="attempt_uid")
        validate_uuid7(artifact_id, label="artifact_id")
        with self._transaction() as conn:
            run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            if run is None:
                raise T14StoreError("RUN_NOT_FOUND", f"run not found: {run_uid}")
            if attempt_uid is not None:
                attempt = conn.execute(
                    "SELECT run_uid FROM run_attempts WHERE attempt_uid=?", (attempt_uid,)
                ).fetchone()
                if attempt is None or attempt["run_uid"] != run_uid:
                    raise T14StoreError("EVENT_ATTEMPT_SCOPE_MISMATCH", "attempt does not belong to run")
            sequence = self._next_sequence_locked(conn, run_uid, attempt_uid or "none")
            event = self._build_event_locked(
                conn,
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                event_type="artifact_recorded",
                payload={
                    "artifact_id": artifact_id,
                    "kind": kind,
                    "relative_path": relative_path,
                    "sha256": sha256,
                    "size_bytes": size_bytes,
                    "storage_tier": storage_tier,
                },
                host_id=run["host_id"],
                display_run_id=run["display_run_id"],
                event_sequence=sequence,
            )
            result = self._insert_event_locked(conn, event)
            if result.status != "inserted":
                raise T14StoreError(result.error_code or "ARTIFACT_EVENT_CONFLICT", "artifact event not inserted")
            return event

    def _finish_attempt(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        event_type: str,
        status: str,
        payload: dict,
        exit_code: int | None,
        failure_code: str | None = None,
        failure_message: str | None = None,
        manifest_sha256: str | None = None,
    ) -> dict:
        validate_uuid7(run_uid, label="run_uid")
        validate_uuid7(attempt_uid, label="attempt_uid")
        with self._transaction() as conn:
            attempt = conn.execute(
                "SELECT * FROM run_attempts WHERE attempt_uid=? AND run_uid=?",
                (attempt_uid, run_uid),
            ).fetchone()
            if attempt is None:
                raise T14StoreError("ATTEMPT_NOT_FOUND", f"attempt not found: {attempt_uid}")
            if attempt["status"] != "running":
                raise T14StoreError("INVALID_TRANSITION", f"attempt status is {attempt['status']}")
            run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            if run is None:
                raise T14StoreError("RUN_NOT_FOUND", f"run not found: {run_uid}")
            run_is_current = run["current_attempt_uid"] == attempt_uid
            if run_is_current:
                validate_transition("run", run["status"], status)
            validate_transition("attempt", attempt["status"], status)
            sequence = self._next_sequence_locked(conn, run_uid, attempt_uid)
            event = self._build_event_locked(
                conn,
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                event_type=event_type,
                payload=payload,
                host_id=run["host_id"],
                display_run_id=run["display_run_id"],
                event_sequence=sequence,
            )
            result = self._insert_event_locked(conn, event)
            if result.status != "inserted":
                raise T14StoreError(result.error_code or "ATTEMPT_FINISH_EVENT_CONFLICT", "finish event not inserted")
            now = self.clock()
            conn.execute(
                "UPDATE run_attempts SET status=?, ended_utc=?, exit_code=?, failure_code=?, "
                "failure_message=?, manifest_sha256=?, updated_utc=? WHERE attempt_uid=?",
                (
                    status,
                    now,
                    exit_code,
                    failure_code,
                    failure_message,
                    manifest_sha256,
                    now,
                    attempt_uid,
                ),
            )
            if run_is_current:
                conn.execute(
                    "UPDATE runs SET status=?, updated_utc=? WHERE run_uid=?",
                    (status, now, run_uid),
                )
            return event

    def complete_attempt(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        exit_code: int,
        duration_seconds: float,
        snapshot_count: int,
        manifest_sha256: str,
        sha256sums_sha256: str,
    ) -> dict:
        return self._finish_attempt(
            run_uid=run_uid,
            attempt_uid=attempt_uid,
            event_type="attempt_completed",
            status="completed",
            payload={
                "exit_code": exit_code,
                "duration_seconds": duration_seconds,
                "snapshot_count": snapshot_count,
                "manifest_sha256": manifest_sha256,
                "sha256sums_sha256": sha256sums_sha256,
            },
            exit_code=exit_code,
            manifest_sha256=manifest_sha256,
        )

    def fail_attempt(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        exit_code: int | None,
        failure_code: str,
        failure_message: str,
        duration_seconds: float | None,
        evidence_relpath: str = "",
    ) -> dict:
        return self._finish_attempt(
            run_uid=run_uid,
            attempt_uid=attempt_uid,
            event_type="attempt_failed",
            status="failed",
            payload={
                "exit_code": exit_code,
                "failure_code": failure_code,
                "failure_message": failure_message,
                "duration_seconds": duration_seconds,
                "evidence_relpath": evidence_relpath,
            },
            exit_code=exit_code,
            failure_code=failure_code,
            failure_message=failure_message,
        )

    def abort_attempt(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        reason_code: str,
        signal: int | None,
        requested_by: str,
        duration_seconds: float,
    ) -> dict:
        return self._finish_attempt(
            run_uid=run_uid,
            attempt_uid=attempt_uid,
            event_type="attempt_aborted",
            status="aborted",
            payload={
                "reason_code": reason_code,
                "signal": signal,
                "requested_by": requested_by,
                "duration_seconds": duration_seconds,
            },
            exit_code=None,
            failure_code=reason_code,
            failure_message=f"aborted by {requested_by}",
        )

    def fail_before_start(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        failure_code: str,
        failure_message: str,
        evidence_relpath: str = "",
    ) -> dict:
        validate_uuid7(run_uid, label="run_uid")
        validate_uuid7(attempt_uid, label="attempt_uid")
        with self._transaction() as conn:
            attempt = conn.execute(
                "SELECT * FROM run_attempts WHERE attempt_uid=? AND run_uid=?",
                (attempt_uid, run_uid),
            ).fetchone()
            if attempt is None:
                raise T14StoreError("ATTEMPT_NOT_FOUND", f"attempt not found: {attempt_uid}")
            if attempt["status"] != "starting":
                raise T14StoreError("INVALID_TRANSITION", f"attempt status is {attempt['status']}")
            run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            if run is None:
                raise T14StoreError("RUN_NOT_FOUND", f"run not found: {run_uid}")
            validate_transition("attempt", "starting", "failed_before_start")
            validate_transition("run", run["status"], "failed_before_start")
            now = self.clock()
            sequence = self._next_sequence_locked(conn, run_uid, attempt_uid)
            event = self._build_event_locked(
                conn,
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                event_type="attempt_failed",
                payload={
                    "exit_code": None,
                    "failure_code": failure_code,
                    "failure_message": failure_message,
                    "duration_seconds": None,
                    "evidence_relpath": evidence_relpath,
                    "attempt_no": int(attempt["attempt_no"]),
                },
                host_id=run["host_id"],
                display_run_id=run["display_run_id"],
                event_sequence=sequence,
            )
            result = self._insert_event_locked(conn, event)
            if result.status != "inserted":
                raise T14StoreError(result.error_code or "ATTEMPT_EVENT_CONFLICT", "attempt_failed not inserted")
            conn.execute(
                "UPDATE run_attempts SET status='failed_before_start', ended_utc=?, failure_code=?, "
                "failure_message=?, updated_utc=? WHERE attempt_uid=?",
                (now, failure_code, failure_message, now, attempt_uid),
            )
            conn.execute(
                "UPDATE runs SET status='failed_before_start', current_attempt_uid=?, updated_utc=? "
                "WHERE run_uid=?",
                (attempt_uid, now, run_uid),
            )
            return event

    # ----------------------------------------------------------------- incident
    def open_incident(
        self,
        *,
        run_uid: str | None,
        attempt_uid: str | None,
        severity: str,
        code: str,
        message: str,
        evidence_relpath: str = "",
        details: dict | None = None,
    ) -> str:
        if severity not in SEVERITIES:
            raise T14StoreError("INCIDENT_SEVERITY_INVALID", f"severity is invalid: {severity}")
        incident_id = uuid7()
        with self._transaction() as conn:
            if run_uid is not None:
                run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
                if run is None:
                    raise T14StoreError("RUN_NOT_FOUND", f"run not found: {run_uid}")
                host_id = run["host_id"]
                display_run_id = run["display_run_id"]
                scope = attempt_uid or "none"
                sequence = self._next_sequence_locked(conn, run_uid, scope)
            else:
                host_id = None
                display_run_id = "system"
                scope = "none"
                sequence = 1
            now = self.clock()
            conn.execute(
                "INSERT INTO incidents(incident_id, run_uid, attempt_uid, severity, code, message, "
                "evidence_relpath, opened_utc, closed_utc, details_json) "
                "VALUES(?,?,?,?,?,?,?,?,NULL,?)",
                (
                    incident_id,
                    run_uid,
                    attempt_uid,
                    severity,
                    code,
                    message,
                    evidence_relpath or None,
                    now,
                    json.dumps(details or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                ),
            )
            if run_uid is not None and host_id is not None:
                event = self._build_event_locked(
                    conn,
                    run_uid=run_uid,
                    attempt_uid=attempt_uid,
                    event_type="incident_opened",
                    payload={
                        "incident_id": incident_id,
                        "severity": severity,
                        "code": code,
                        "message": message,
                        "evidence_relpath": evidence_relpath,
                    },
                    host_id=host_id,
                    display_run_id=display_run_id,
                    event_sequence=sequence,
                )
                result = self._insert_event_locked(conn, event)
                if result.status != "inserted":
                    raise T14StoreError(result.error_code or "INCIDENT_EVENT_CONFLICT", "incident event not inserted")
            return incident_id

    def close_incident(self, incident_id: str, resolution: str) -> dict:
        validate_uuid7(incident_id, label="incident_id")
        with self._transaction() as conn:
            incident = conn.execute("SELECT * FROM incidents WHERE incident_id=?", (incident_id,)).fetchone()
            if incident is None:
                raise T14StoreError("INCIDENT_NOT_FOUND", f"incident not found: {incident_id}")
            now = self.clock()
            conn.execute(
                "UPDATE incidents SET closed_utc=?, details_json=? WHERE incident_id=?",
                (
                    now,
                    json.dumps({"resolution": resolution}, ensure_ascii=False, sort_keys=True),
                    incident_id,
                ),
            )
            if incident["run_uid"] is not None:
                run = conn.execute("SELECT * FROM runs WHERE run_uid=?", (incident["run_uid"],)).fetchone()
                scope = incident["attempt_uid"] or "none"
                sequence = self._next_sequence_locked(conn, incident["run_uid"], scope)
                event = self._build_event_locked(
                    conn,
                    run_uid=incident["run_uid"],
                    attempt_uid=incident["attempt_uid"],
                    event_type="incident_closed",
                    payload={"incident_id": incident_id, "resolution": resolution},
                    host_id=run["host_id"],
                    display_run_id=run["display_run_id"],
                    event_sequence=sequence,
                )
                self._insert_event_locked(conn, event)
            return dict(conn.execute("SELECT * FROM incidents WHERE incident_id=?", (incident_id,)).fetchone())

    def quarantine_attempt(
        self,
        *,
        run_uid: str,
        attempt_uid: str,
        code: str,
        message: str,
        severity: str = "critical",
    ) -> dict:
        """Quarantine a starting/running attempt without killing its process.

        This is used when a live process exists but cannot be tied to exactly
        one durable launch identity.  The process is left untouched; no gate is
        released, no replacement is started, and the ambiguity is recorded as a
        terminal local incident.
        """
        if severity not in SEVERITIES:
            raise T14StoreError("INVALID_SEVERITY", f"unknown severity: {severity}")
        with self._transaction() as conn:
            run_row = conn.execute("SELECT * FROM runs WHERE run_uid=?", (run_uid,)).fetchone()
            attempt_row = conn.execute(
                "SELECT * FROM run_attempts WHERE attempt_uid=?", (attempt_uid,)
            ).fetchone()
            if run_row is None or attempt_row is None:
                raise T14StoreError(
                    "ATTEMPT_NOT_FOUND", "run or attempt does not exist for quarantine"
                )
            run = dict(run_row)
            attempt = dict(attempt_row)
            if run["current_attempt_uid"] not in {None, attempt_uid}:
                return {
                    "changed": False,
                    "reason": "not_current_attempt",
                    "run_uid": run_uid,
                    "attempt_uid": attempt_uid,
                }
            if attempt["status"] == "unknown" and run["status"] == "quarantined":
                return {
                    "changed": False,
                    "reason": "already_quarantined",
                    "run_uid": run_uid,
                    "attempt_uid": attempt_uid,
                }
            if attempt["status"] not in {"starting", "running"}:
                return {
                    "changed": False,
                    "reason": f"attempt_not_active:{attempt['status']}",
                    "run_uid": run_uid,
                    "attempt_uid": attempt_uid,
                }
            validate_transition("attempt", attempt["status"], "unknown")
            validate_transition("run", run["status"], "quarantined")
            now = self.clock()
            sequence = self._next_sequence_locked(conn, run_uid, attempt_uid)
            event = self._build_event_locked(
                conn,
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                event_type="attempt_failed",
                payload={
                    "exit_code": None,
                    "failure_code": code,
                    "failure_message": message,
                    "duration_seconds": None,
                    "evidence_relpath": "",
                    "attempt_no": int(attempt["attempt_no"]),
                },
                host_id=run["host_id"],
                display_run_id=run["display_run_id"],
                event_sequence=sequence,
            )
            self._insert_event_locked(conn, event)
            conn.execute(
                "UPDATE run_attempts SET status='unknown', ended_utc=?, failure_code=?, "
                "failure_message=?, updated_utc=? WHERE attempt_uid=?",
                (now, code, message, now, attempt_uid),
            )
            conn.execute(
                "UPDATE runs SET status='quarantined', updated_utc=? WHERE run_uid=?",
                (now, run_uid),
            )
            incident_id = uuid7()
            conn.execute(
                "INSERT INTO incidents(incident_id, run_uid, attempt_uid, severity, code, message, "
                "evidence_relpath, opened_utc, closed_utc, details_json) "
                "VALUES(?,?,?,?,?,?,?,?,NULL,'{}')",
                (
                    incident_id,
                    run_uid,
                    attempt_uid,
                    severity,
                    code,
                    message,
                    run["run_dir_relpath"],
                    now,
                ),
            )
            return {
                "changed": True,
                "run_uid": run_uid,
                "attempt_uid": attempt_uid,
                "event_id": event["event_id"],
                "incident_id": incident_id,
                "run_status": "quarantined",
                "attempt_status": "unknown",
            }

    # ----------------------------------------------------------------- recovery
    def recover_after_crash(self) -> dict:
        """Seal only provably dead work; never kill or restart a process.

        A reservation owner that is alive or cannot be inspected is left
        untouched.  This is the guard against one recovery process abandoning a
        different runner's normal RUN_DIR/manifest preparation.
        """
        actions: list[dict] = []

        def lease_active(value: str | None, now: str) -> bool:
            return bool(value) and str(value) > now

        def record_incident(
            conn: sqlite3.Connection,
            *,
            run: dict,
            attempt_uid: str | None,
            code: str,
            message: str,
            severity: str = "error",
        ) -> None:
            now = self.clock()
            incident_id = uuid7()
            conn.execute(
                "INSERT INTO incidents(incident_id, run_uid, attempt_uid, severity, code, message, "
                "evidence_relpath, opened_utc, closed_utc, details_json) "
                "VALUES(?,?,?,?,?,?,?,?,NULL,'{}')",
                (
                    incident_id,
                    run["run_uid"],
                    attempt_uid,
                    severity,
                    code,
                    message,
                    run["run_dir_relpath"],
                    now,
                ),
            )
            scope = attempt_uid or "none"
            sequence = self._next_sequence_locked(conn, run["run_uid"], scope)
            event = self._build_event_locked(
                conn,
                run_uid=run["run_uid"],
                attempt_uid=attempt_uid,
                event_type="incident_opened",
                payload={
                    "incident_id": incident_id,
                    "severity": severity,
                    "code": code,
                    "message": message,
                    "evidence_relpath": run["run_dir_relpath"],
                },
                host_id=run["host_id"],
                display_run_id=run["display_run_id"],
                event_sequence=sequence,
            )
            self._insert_event_locked(conn, event)

        def seal_attempt(
            conn: sqlite3.Connection,
            *,
            attempt: dict,
            run: dict,
            target: str,
            code: str,
            message: str,
            run_target: str,
            severity: str = "error",
        ) -> None:
            now = self.clock()
            validate_transition("attempt", attempt["status"], target)
            if run["current_attempt_uid"] == attempt["attempt_uid"] or run["current_attempt_uid"] is None:
                validate_transition("run", run["status"], run_target)
            sequence = self._next_sequence_locked(conn, run["run_uid"], attempt["attempt_uid"])
            event = self._build_event_locked(
                conn,
                run_uid=run["run_uid"],
                attempt_uid=attempt["attempt_uid"],
                event_type="attempt_failed",
                payload={
                    "exit_code": None,
                    "failure_code": code,
                    "failure_message": message,
                    "duration_seconds": None,
                    "evidence_relpath": "",
                    "attempt_no": int(attempt["attempt_no"]),
                },
                host_id=run["host_id"],
                display_run_id=run["display_run_id"],
                event_sequence=sequence,
            )
            self._insert_event_locked(conn, event)
            conn.execute(
                "UPDATE run_attempts SET status=?, ended_utc=?, failure_code=?, failure_message=?, "
                "updated_utc=? WHERE attempt_uid=?",
                (target, now, code, message, now, attempt["attempt_uid"]),
            )
            if run["current_attempt_uid"] in {None, attempt["attempt_uid"]}:
                conn.execute(
                    "UPDATE runs SET status=?, current_attempt_uid=?, updated_utc=? WHERE run_uid=?",
                    (run_target, attempt["attempt_uid"], now, run["run_uid"]),
                )
            record_incident(
                conn,
                run=run,
                attempt_uid=attempt["attempt_uid"],
                code=code,
                message=message,
                severity=severity,
            )

        with self._transaction() as conn:
            reserved_runs = conn.execute("SELECT * FROM runs WHERE status='reserved'").fetchall()
            for raw_run in reserved_runs:
                run = dict(raw_run)
                reservation = conn.execute(
                    "SELECT * FROM reservations WHERE run_uid=?", (run["run_uid"],)
                ).fetchone()
                attempt = conn.execute(
                    "SELECT * FROM run_attempts WHERE run_uid=? ORDER BY attempt_no DESC LIMIT 1",
                    (run["run_uid"],),
                ).fetchone()
                if attempt is not None:
                    attempt = dict(attempt)
                    if attempt["status"] not in {"starting", "running"}:
                        continue
                    if attempt["status"] == "starting" and attempt["pid"] is None:
                        owner_pid = reservation["owner_pid"] if reservation is not None else None
                        owner_state = _process_state(
                            owner_pid,
                            reservation["owner_boot_id"] if reservation is not None else None,
                            reservation["owner_process_start_ticks"] if reservation is not None else None,
                        )
                        if owner_pid is not None and owner_state == "live":
                            actions.append(
                                {
                                    "run_uid": run["run_uid"],
                                    "attempt_uid": attempt["attempt_uid"],
                                    "action": "left_owner_alive",
                                    "code": "RESERVATION_OWNER_ALIVE",
                                }
                            )
                            continue
                        if owner_pid is not None and owner_state == "unknown":
                            actions.append(
                                {
                                    "run_uid": run["run_uid"],
                                    "attempt_uid": attempt["attempt_uid"],
                                    "action": "left_owner_unknown",
                                    "code": "RESERVATION_OWNER_UNKNOWN",
                                }
                            )
                            continue
                        if lease_active(
                            reservation["lease_expires_utc"] if reservation is not None else None,
                            now := self.clock(),
                        ):
                            actions.append(
                                {
                                    "run_uid": run["run_uid"],
                                    "attempt_uid": attempt["attempt_uid"],
                                    "action": "left_lease_active",
                                    "code": "RESERVATION_LEASE_ACTIVE",
                                }
                            )
                            continue
                        if attempt["launch_intent_utc"] is not None:
                            seal_attempt(
                                conn,
                                attempt=attempt,
                                run=run,
                                target="unknown",
                                code="PROCESS_LAUNCH_AMBIGUOUS",
                                message=(
                                    "durable launch intent exists but no process identity was "
                                    "recorded; launch outcome is unknown"
                                ),
                                run_target="quarantined",
                                severity="critical",
                            )
                            actions.append(
                                {
                                    "run_uid": run["run_uid"],
                                    "attempt_uid": attempt["attempt_uid"],
                                    "action": "quarantined_launch_ambiguous",
                                    "code": "PROCESS_LAUNCH_AMBIGUOUS",
                                }
                            )
                        else:
                            seal_attempt(
                                conn,
                                attempt=attempt,
                                run=run,
                                target="failed_before_start",
                                code="PROCESS_NOT_STARTED",
                                message="prepared attempt never launched a process; sealed before start",
                                run_target="failed_before_start",
                            )
                            actions.append(
                                {
                                    "run_uid": run["run_uid"],
                                    "attempt_uid": attempt["attempt_uid"],
                                    "action": "sealed_before_start",
                                    "code": "PROCESS_NOT_STARTED",
                                }
                            )
                        continue
                    state = _process_state(attempt["pid"], attempt["boot_id"], attempt["process_start_ticks"])
                    if state == "live":
                        actions.append(
                            {
                                "run_uid": run["run_uid"],
                                "attempt_uid": attempt["attempt_uid"],
                                "action": "left_live",
                                "code": "LIVE_PROCESS_NOT_KILLED",
                            }
                        )
                    elif state == "unknown":
                        seal_attempt(
                            conn,
                            attempt=attempt,
                            run=run,
                            target="unknown",
                            code="PROCESS_STATE_UNKNOWN",
                            message="process liveness could not be established; quarantined without kill",
                            run_target="quarantined" if attempt["status"] == "starting" else "interrupted",
                            severity="critical",
                        )
                        actions.append(
                            {
                                "run_uid": run["run_uid"],
                                "attempt_uid": attempt["attempt_uid"],
                                "action": "quarantined_unknown",
                                "code": "PROCESS_STATE_UNKNOWN",
                            }
                        )
                    else:
                        before_start = attempt["status"] == "starting"
                        ambiguous_start = before_start and attempt["launch_intent_utc"] is not None
                        target = "interrupted" if (not before_start or ambiguous_start) else "failed_before_start"
                        code = "RUN_INTERRUPTED" if (not before_start or ambiguous_start) else "PROCESS_NOT_STARTED"
                        seal_attempt(
                            conn,
                            attempt=attempt,
                            run=run,
                            target=target,
                            code=code,
                            message=(
                                "launch intent exists and the recorded process is dead; "
                                "sealed interrupted without automatic restart"
                                if ambiguous_start
                                else (
                                    "process never started; sealed before start"
                                    if before_start
                                    else "stale process; attempt sealed without automatic restart"
                                )
                            ),
                            run_target=target,
                        )
                        actions.append(
                            {
                                "run_uid": run["run_uid"],
                                "attempt_uid": attempt["attempt_uid"],
                                "action": "sealed_interrupted"
                                if (not before_start or ambiguous_start)
                                else "sealed_before_start",
                                "code": code,
                            }
                        )
                    continue

                now = self.clock()
                owner_pid = reservation["owner_pid"] if reservation is not None else None
                owner_state = _process_state(
                    owner_pid,
                    reservation["owner_boot_id"] if reservation is not None else None,
                    reservation["owner_process_start_ticks"] if reservation is not None else None,
                )
                if reservation is not None and reservation["status"] in {"reserved", "committed"}:
                    if owner_pid is not None and owner_state == "live":
                        actions.append(
                            {
                                "run_uid": run["run_uid"],
                                "action": "left_owner_alive",
                                "code": "RESERVATION_OWNER_ALIVE",
                            }
                        )
                        continue
                    if owner_pid is not None and owner_state == "unknown":
                        actions.append(
                            {
                                "run_uid": run["run_uid"],
                                "action": "left_owner_unknown",
                                "code": "RESERVATION_OWNER_UNKNOWN",
                            }
                        )
                        continue
                    if lease_active(reservation["lease_expires_utc"], now):
                        actions.append(
                            {
                                "run_uid": run["run_uid"],
                                "action": "left_lease_active",
                                "code": "RESERVATION_LEASE_ACTIVE",
                            }
                        )
                        continue
                committed = reservation is not None and reservation["status"] == "committed"
                prepared = reservation is not None and (
                    reservation["prepared_utc"] is not None or reservation["manifest_sha256"] is not None
                )
                target = "failed_before_start" if committed else "abandoned"
                code = "PROCESS_NOT_STARTED" if committed and prepared else (
                    "PROCESS_NOT_STARTED" if committed else "RESERVATION_NOT_COMMITTED"
                )
                validate_transition("run", run["status"], target)
                conn.execute(
                    "UPDATE runs SET status=?, updated_utc=? WHERE run_uid=?",
                    (target, now, run["run_uid"]),
                )
                if reservation is not None:
                    conn.execute(
                        "UPDATE reservations SET status='abandoned', updated_utc=? WHERE run_uid=?",
                        (now, run["run_uid"]),
                    )
                actions.append(
                    {
                        "run_uid": run["run_uid"],
                        "action": "sealed_before_start" if target == "failed_before_start" else "sealed_abandoned",
                        "code": code,
                    }
                )
                record_incident(
                    conn,
                    run=run,
                    attempt_uid=None,
                    code=code,
                    message="Recovery sealed a reservation that never started a process",
                )

            running_attempts = conn.execute(
                "SELECT * FROM run_attempts WHERE status IN ('starting','running')"
            ).fetchall()
            for raw_attempt in running_attempts:
                attempt = dict(raw_attempt)
                run_row = conn.execute("SELECT * FROM runs WHERE run_uid=?", (attempt["run_uid"],)).fetchone()
                if run_row is None:
                    continue
                run = dict(run_row)
                if attempt["status"] == "starting" and attempt["pid"] is None:
                    reservation = conn.execute(
                        "SELECT * FROM reservations WHERE run_uid=?", (attempt["run_uid"],)
                    ).fetchone()
                    owner_pid = reservation["owner_pid"] if reservation is not None else None
                    owner_state = _process_state(
                        owner_pid,
                        reservation["owner_boot_id"] if reservation is not None else None,
                        reservation["owner_process_start_ticks"] if reservation is not None else None,
                    )
                    if owner_pid is not None and owner_state == "live":
                        actions.append(
                            {
                                "run_uid": attempt["run_uid"],
                                "attempt_uid": attempt["attempt_uid"],
                                "action": "left_owner_alive",
                                "code": "RESERVATION_OWNER_ALIVE",
                            }
                        )
                        continue
                    if owner_pid is not None and owner_state == "unknown":
                        actions.append(
                            {
                                "run_uid": attempt["run_uid"],
                                "attempt_uid": attempt["attempt_uid"],
                                "action": "left_owner_unknown",
                                "code": "RESERVATION_OWNER_UNKNOWN",
                            }
                        )
                        continue
                    if lease_active(
                        reservation["lease_expires_utc"] if reservation is not None else None,
                        self.clock(),
                    ):
                        actions.append(
                            {
                                "run_uid": attempt["run_uid"],
                                "attempt_uid": attempt["attempt_uid"],
                                "action": "left_lease_active",
                                "code": "RESERVATION_LEASE_ACTIVE",
                            }
                        )
                        continue
                    if attempt["launch_intent_utc"] is not None:
                        seal_attempt(
                            conn,
                            attempt=attempt,
                            run=run,
                            target="unknown",
                            code="PROCESS_LAUNCH_AMBIGUOUS",
                            message=(
                                "durable launch intent exists but no process identity was "
                                "recorded; launch outcome is unknown"
                            ),
                            run_target="quarantined",
                            severity="critical",
                        )
                        actions.append(
                            {
                                "run_uid": attempt["run_uid"],
                                "attempt_uid": attempt["attempt_uid"],
                                "action": "quarantined_launch_ambiguous",
                                "code": "PROCESS_LAUNCH_AMBIGUOUS",
                            }
                        )
                    else:
                        seal_attempt(
                            conn,
                            attempt=attempt,
                            run=run,
                            target="failed_before_start",
                            code="PROCESS_NOT_STARTED",
                            message="prepared attempt never launched a process; sealed before start",
                            run_target="failed_before_start",
                        )
                        actions.append(
                            {
                                "run_uid": attempt["run_uid"],
                                "attempt_uid": attempt["attempt_uid"],
                                "action": "sealed_before_start",
                                "code": "PROCESS_NOT_STARTED",
                            }
                        )
                    continue
                state = _process_state(attempt["pid"], attempt["boot_id"], attempt["process_start_ticks"])
                if state == "live":
                    actions.append(
                        {
                            "run_uid": attempt["run_uid"],
                            "attempt_uid": attempt["attempt_uid"],
                            "action": "left_live",
                            "code": "LIVE_PROCESS_NOT_KILLED",
                        }
                    )
                    continue
                if state == "unknown":
                    seal_attempt(
                        conn,
                        attempt=attempt,
                        run=run,
                        target="unknown",
                        code="PROCESS_STATE_UNKNOWN",
                        message="process liveness could not be established; quarantined without kill",
                        run_target="quarantined" if attempt["status"] == "starting" else "interrupted",
                        severity="critical",
                    )
                    actions.append(
                        {
                            "run_uid": attempt["run_uid"],
                            "attempt_uid": attempt["attempt_uid"],
                            "action": "quarantined_unknown",
                            "code": "PROCESS_STATE_UNKNOWN",
                        }
                    )
                    continue
                before_start = attempt["status"] == "starting"
                ambiguous_start = before_start and attempt["launch_intent_utc"] is not None
                target = "interrupted" if (not before_start or ambiguous_start) else "failed_before_start"
                code = "RUN_INTERRUPTED" if (not before_start or ambiguous_start) else "PROCESS_NOT_STARTED"
                seal_attempt(
                    conn,
                    attempt=attempt,
                    run=run,
                    target=target,
                    code=code,
                    message=(
                        "launch intent exists and the recorded process is dead; "
                        "sealed interrupted without automatic restart"
                        if ambiguous_start
                        else (
                            "process never started; sealed before start"
                            if before_start
                            else "stale process; attempt sealed without automatic restart"
                        )
                    ),
                    run_target=target,
                )
                actions.append(
                    {
                        "run_uid": attempt["run_uid"],
                        "attempt_uid": attempt["attempt_uid"],
                        "action": "sealed_interrupted"
                        if (not before_start or ambiguous_start)
                        else "sealed_before_start",
                        "code": code,
                    }
                )
        return {"actions": actions, "auto_kill": False, "auto_restart": False}

    def record_runtime_failure(
        self,
        *,
        run_uid: str | None,
        attempt_uid: str | None,
        code: str,
        message: str,
        diagnostics_dir: Path,
    ) -> dict:
        """Record an incident if possible; always leave a filesystem diagnostic."""
        diagnostics_dir = Path(diagnostics_dir)
        diagnostics_dir.mkdir(parents=True, exist_ok=True)
        diagnostics_path = diagnostics_dir / f"runtime_failure_{uuid7()}.json"
        payload = {
            "utc": self.clock(),
            "run_uid": run_uid,
            "attempt_uid": attempt_uid,
            "code": code,
            "message": message,
            "auto_kill": False,
            "auto_restart": False,
        }
        diagnostics_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        recorded = False
        incident_id = None
        try:
            incident_id = self.open_incident(
                run_uid=run_uid,
                attempt_uid=attempt_uid,
                severity="error",
                code=code,
                message=message,
                evidence_relpath=str(diagnostics_path.name),
                details={"diagnostics_path": str(diagnostics_path)},
            )
            recorded = True
        except Exception:
            recorded = False
        return {
            "recorded": recorded,
            "incident_id": incident_id,
            "diagnostics_path": str(diagnostics_path),
            "auto_kill": False,
            "auto_restart": False,
        }

    # -------------------------------------------------------------- sync state
    def reconstruct_sync_state(self) -> dict:
        with self._transaction() as conn:
            event_rows = {
                row["event_id"]: dict(row)
                for row in conn.execute("SELECT event_id, sync_scope FROM outbox_events")
            }
            event_ids = set(event_rows)
            state_ids = {row["event_id"] for row in conn.execute("SELECT event_id FROM sync_state")}
            missing = sorted(event_ids - state_ids)
            for event_id in missing:
                scope = event_rows[event_id]["sync_scope"]
                conn.execute(
                    "INSERT INTO sync_state(event_id, status, attempts, updated_utc) VALUES(?,?,0,?)",
                    (event_id, "local_only" if scope == "local_only" else "pending", self.clock()),
                )
            # A local_only event must never remain in the remote retry queue.
            conn.execute(
                "UPDATE sync_state SET status='local_only', updated_utc=? "
                "WHERE status IN ('pending','retry') AND event_id IN "
                "(SELECT event_id FROM outbox_events WHERE sync_scope='local_only')",
                (self.clock(),),
            )
            orphans = sorted(state_ids - event_ids)
            for event_id in orphans:
                row = conn.execute("SELECT * FROM sync_state WHERE event_id=?", (event_id,)).fetchone()
                conn.execute(
                    "INSERT INTO sync_state_orphans(event_id, status, attempts, observed_utc, details_json) "
                    "VALUES(?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING",
                    (
                        event_id,
                        row["status"],
                        row["attempts"],
                        self.clock(),
                        json.dumps(dict(row), ensure_ascii=False, sort_keys=True),
                    ),
                )
            local_only = conn.execute(
                "SELECT COUNT(*) AS n FROM sync_state WHERE status='local_only'"
            ).fetchone()["n"]
            return {
                "added_pending": len(missing),
                "orphans": len(orphans),
                "local_only": int(local_only),
            }

    def mark_sync(
        self,
        event_id: str,
        *,
        status: str,
        remote_table: str | None = None,
        remote_id: str | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        next_retry_utc: str | None = None,
    ) -> dict:
        if status not in SYNC_STATUSES:
            raise T14StoreError("SYNC_STATUS_INVALID", f"status is invalid: {status}")
        with self._transaction() as conn:
            row = conn.execute("SELECT * FROM sync_state WHERE event_id=?", (event_id,)).fetchone()
            if row is None:
                raise T14StoreError("SYNC_STATE_NOT_FOUND", f"sync state not found: {event_id}")
            now = self.clock()
            attempts = int(row["attempts"]) + 1
            conn.execute(
                "UPDATE sync_state SET status=?, attempts=?, last_attempt_utc=?, next_retry_utc=?, "
                "synced_utc=?, remote_table=?, remote_id=?, last_error_code=?, last_error_message=?, "
                "updated_utc=? WHERE event_id=?",
                (
                    status,
                    attempts,
                    now,
                    next_retry_utc,
                    now if status == "synced" else None,
                    remote_table,
                    remote_id,
                    error_code,
                    error_message,
                    now,
                    event_id,
                ),
            )
            return dict(conn.execute("SELECT * FROM sync_state WHERE event_id=?", (event_id,)).fetchone())

    # ----------------------------------------------------------------- queries
    def validate_outbox_chain(self) -> list[dict]:
        """Validate the complete local chain before any remote replay."""
        events = self.get_event_objects()
        try:
            return validate_event_chain(events)
        except EventValidationError as exc:
            raise T14StoreError(exc.code, exc.message) from exc

    def get_event(self, event_id: str) -> dict | None:
        with self._transaction() as conn:
            row = conn.execute("SELECT * FROM outbox_events WHERE event_id=?", (event_id,)).fetchone()
            return dict(row) if row is not None else None

    def get_events(self, *, run_uid: str | None = None) -> list[dict]:
        with self._transaction() as conn:
            if run_uid is None:
                rows = conn.execute("SELECT * FROM outbox_events ORDER BY id").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM outbox_events WHERE run_uid=? ORDER BY id", (run_uid,)
                ).fetchall()
            return [dict(row) for row in rows]

    def get_event_objects(self, *, run_uid: str | None = None) -> list[dict]:
        events = []
        for row in self.get_events(run_uid=run_uid):
            event = json.loads(row["canonical_bytes"].decode("utf-8"))
            event["record_sha256"] = row["record_sha256"]
            events.append(event)
        return events

    def get_runs(self) -> list[dict]:
        with self._transaction() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM runs ORDER BY created_utc, run_uid")]

    def get_attempts(self, run_uid: str | None = None) -> list[dict]:
        with self._transaction() as conn:
            if run_uid is None:
                rows = conn.execute("SELECT * FROM run_attempts ORDER BY created_utc, attempt_uid").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM run_attempts WHERE run_uid=? ORDER BY attempt_no", (run_uid,)
                ).fetchall()
            return [dict(row) for row in rows]

    def get_reservations(self, run_uid: str | None = None) -> list[dict]:
        with self._transaction() as conn:
            if run_uid is None:
                rows = conn.execute("SELECT * FROM reservations ORDER BY created_utc").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM reservations WHERE run_uid=?", (run_uid,)
                ).fetchall()
            return [dict(row) for row in rows]

    def get_sync_state(self) -> list[dict]:
        with self._transaction() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM sync_state ORDER BY event_id")]

    def get_quarantine(self) -> list[dict]:
        with self._transaction() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM quarantine_events ORDER BY created_utc")]

    def get_incidents(self) -> list[dict]:
        with self._transaction() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM incidents ORDER BY opened_utc")]

    # ------------------------------------------------------------------ backup
    def integrity_check(self) -> str:
        with self._transaction() as conn:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            return str(row[0])

    def backup_to(self, target: Path) -> dict:
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        source = self._connect()
        dest = sqlite3.connect(str(target))
        try:
            source.backup(dest)
            dest.commit()
        finally:
            dest.close()
            source.close()
        return {
            "target": str(target),
            "size_bytes": target.stat().st_size,
            "sha256": _sha256_file(target),
            "integrity_check": self._integrity_check_path(target),
        }

    @staticmethod
    def _integrity_check_path(path: Path) -> str:
        conn = sqlite3.connect(str(path))
        try:
            return str(conn.execute("PRAGMA integrity_check").fetchone()[0])
        finally:
            conn.close()

    @classmethod
    def restore_from(cls, backup_path: Path, target_path: Path) -> "SqliteRegistryOutbox":
        backup_path = Path(backup_path)
        target_path = Path(target_path)
        if target_path.exists():
            raise T14StoreError("RESTORE_TARGET_EXISTS", f"restore target already exists: {target_path}")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        source = sqlite3.connect(str(backup_path))
        dest = sqlite3.connect(str(target_path))
        try:
            source.backup(dest)
            dest.commit()
        finally:
            dest.close()
            source.close()
        store = cls(target_path)
        if store.integrity_check() != "ok":
            raise T14StoreError("RESTORE_INTEGRITY_FAILED", "restored database failed integrity_check")
        return store

    # ------------------------------------------------------------------ export
    def export_jsonl(self, *, include_legacy: bool = True) -> bytes:
        chunks: list[bytes] = []
        if include_legacy:
            with self._transaction() as conn:
                legacy = conn.execute(
                    "SELECT raw_bytes FROM legacy_jsonl ORDER BY source_path, line_no"
                ).fetchall()
                chunks.extend(bytes(row["raw_bytes"]) for row in legacy)
        for row in self.get_events():
            chunks.append(bytes(row["canonical_bytes"]) + b"\n")
        return b"".join(chunks)

    def export_registry_json(self, *, legacy_compatible: bool = False) -> bytes:
        with self._transaction() as conn:
            legacy = conn.execute("SELECT * FROM legacy_registry ORDER BY source_path").fetchall()
            runs = conn.execute("SELECT * FROM runs ORDER BY created_utc, run_uid").fetchall()
            attempts = conn.execute("SELECT * FROM run_attempts ORDER BY created_utc, attempt_uid").fetchall()
        if legacy_compatible and len(runs) == 0 and len(legacy) == 1:
            return bytes(legacy[0]["raw_bytes"])
        payload = {
            "schema_version": "2.0",
            "generated_utc": self.clock(),
            "runs": [dict(row) for row in runs],
            "attempts": [dict(row) for row in attempts],
            "legacy_registry": [
                {
                    "source_path": row["source_path"],
                    "sha256": row["sha256"],
                    "raw_json": bytes(row["raw_bytes"]).decode("utf-8", errors="replace"),
                }
                for row in legacy
            ],
        }
        return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")

    def import_legacy_registry(self, path: Path) -> dict:
        path = Path(path)
        raw = path.read_bytes()
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise T14StoreError("LEGACY_REGISTRY_INVALID", f"invalid legacy registry JSON: {exc}") from exc
        if not isinstance(parsed, dict) or not isinstance(parsed.get("runs"), list):
            raise T14StoreError("LEGACY_REGISTRY_INVALID", "legacy registry must contain a runs array")
        sha = _sha256_bytes(raw)
        with self._transaction() as conn:
            existing = conn.execute(
                "SELECT sha256 FROM legacy_registry WHERE source_path=?", (str(path),)
            ).fetchone()
            if existing is not None:
                if existing["sha256"] != sha:
                    raise T14StoreError(
                        "LEGACY_REGISTRY_CONFLICT",
                        f"legacy registry changed after import: {path}",
                    )
            else:
                conn.execute(
                    "INSERT INTO legacy_registry(source_path, raw_bytes, sha256, imported_utc) "
                    "VALUES(?,?,?,?)",
                    (str(path), raw, sha, self.clock()),
                )
            for index, record in enumerate(parsed["runs"]):
                if not isinstance(record, dict):
                    continue
                legacy_key = f"{sha}:{index}"
                conn.execute(
                    "INSERT INTO legacy_runs(legacy_key, source_path, raw_json, imported_utc) "
                    "VALUES(?,?,?,?) ON CONFLICT(legacy_key) DO NOTHING",
                    (legacy_key, str(path), json.dumps(record, ensure_ascii=False, sort_keys=True), self.clock()),
                )
        return {"source_path": str(path), "sha256": sha, "bytes": len(raw), "runs": len(parsed["runs"])}

    def import_legacy_jsonl(self, path: Path) -> dict:
        path = Path(path)
        raw = path.read_bytes()
        if raw and not raw.endswith(b"\n"):
            raise T14StoreError("LEGACY_JSONL_PARTIAL", "legacy JSONL must end with a newline")
        lines = raw.splitlines(keepends=True)
        sha = _sha256_bytes(raw)
        with self._transaction() as conn:
            existing_rows = conn.execute(
                "SELECT line_no, raw_bytes, sha256 FROM legacy_jsonl WHERE source_path=? ORDER BY line_no",
                (str(path),),
            ).fetchall()
            existing_by_line = {int(row["line_no"]): row for row in existing_rows}
            if any(line_no > len(lines) for line_no in existing_by_line):
                raise T14StoreError(
                    "LEGACY_JSONL_CONFLICT",
                    f"legacy JSONL shrank after import: {path}",
                )
            for line_no, line in enumerate(lines, 1):
                line_sha = _sha256_bytes(line)
                existing = existing_by_line.get(line_no)
                if existing is not None:
                    if bytes(existing["raw_bytes"]) != line or existing["sha256"] != line_sha:
                        raise T14StoreError(
                            "LEGACY_JSONL_CONFLICT",
                            f"legacy JSONL line changed after import: {path}:{line_no}",
                        )
                else:
                    conn.execute(
                        "INSERT INTO legacy_jsonl(source_path, line_no, raw_bytes, sha256, imported_utc) "
                        "VALUES(?,?,?,?,?)",
                        (str(path), line_no, line, line_sha, self.clock()),
                    )
        return {"source_path": str(path), "sha256": sha, "bytes": len(raw), "lines": len(lines)}

    def export_legacy_jsonl(self, source_path: Path) -> bytes:
        with self._transaction() as conn:
            rows = conn.execute(
                "SELECT raw_bytes FROM legacy_jsonl WHERE source_path=? ORDER BY line_no",
                (str(Path(source_path)),),
            ).fetchall()
        return b"".join(bytes(row["raw_bytes"]) for row in rows)

    def export_legacy_registry(self, source_path: Path) -> bytes:
        with self._transaction() as conn:
            row = conn.execute(
                "SELECT raw_bytes FROM legacy_registry WHERE source_path=?",
                (str(Path(source_path)),),
            ).fetchone()
        if row is None:
            raise T14StoreError("LEGACY_REGISTRY_NOT_FOUND", f"legacy registry not imported: {source_path}")
        return bytes(row["raw_bytes"])

    # ------------------------------------------------------------------ counts
    def counts(self) -> dict:
        with self._transaction() as conn:
            return {
                "hosts": conn.execute("SELECT COUNT(*) AS n FROM hosts").fetchone()["n"],
                "runs": conn.execute("SELECT COUNT(*) AS n FROM runs").fetchone()["n"],
                "attempts": conn.execute("SELECT COUNT(*) AS n FROM run_attempts").fetchone()["n"],
                "events": conn.execute("SELECT COUNT(*) AS n FROM outbox_events").fetchone()["n"],
                "sync_pending": conn.execute(
                    "SELECT COUNT(*) AS n FROM sync_state WHERE status IN ('pending','retry')"
                ).fetchone()["n"],
                "sync_synced": conn.execute(
                    "SELECT COUNT(*) AS n FROM sync_state WHERE status='synced'"
                ).fetchone()["n"],
                "quarantine": conn.execute("SELECT COUNT(*) AS n FROM quarantine_events").fetchone()["n"],
                "incidents": conn.execute("SELECT COUNT(*) AS n FROM incidents").fetchone()["n"],
            }
