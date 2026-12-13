#!/usr/bin/env python3
"""T14 fake Supabase adapter and local replay worker.

The adapter is an in-process model of the logical Supabase tables.  It never
contacts a network.  Its job is to make the *contract* executable:

* immutable event envelopes are checked against their canonical bytes;
* ``event_id``, idempotency key, and ``(run_uid, attempt_uid, sequence)``
  are independent uniqueness constraints;
* a remote row is never overwritten by a conflicting replay;
* ``sync_scope=local_only`` is retained locally but rejected remotely;
* run/attempt status projection uses the same vocabulary as the local store;
* a late event for an older attempt cannot overwrite the current run status.

The real Supabase RPC implementation is deliberately out of scope.  The
interface here is the fake used by the sandbox regression suite.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from .events import canonical_event_bytes, compute_record_sha256, validate_event
from .sqlite_store import SqliteRegistryOutbox, T14StoreError
from .state import (
    ATTEMPT_TERMINAL,
    ATTEMPT_STATUSES,
    RUN_TERMINAL,
    RUN_STATUSES,
    StateTransitionError,
    validate_transition,
)


class RemoteError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class RemoteUnavailable(RemoteError):
    pass


class RemoteResponseLost(RemoteError):
    pass


class RemoteConflict(RemoteError):
    pass


class RemoteParentMissing(RemoteError):
    pass


class RemoteLocalOnly(RemoteError):
    pass


class RemoteSchemaMismatch(RemoteError):
    pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _add_seconds(utc: str, seconds: int) -> str:
    parsed = datetime.strptime(utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (parsed + timedelta(seconds=int(seconds))).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_due(now: str, next_retry_utc: str | None) -> bool:
    if not next_retry_utc:
        return True
    try:
        return now >= next_retry_utc
    except TypeError:
        return True


@dataclass
class FakeSupabase:
    """In-process fake with explicit immutable-event and projection rules."""

    available: bool = True
    lose_next_response: bool = False
    hosts: dict[str, dict] = field(default_factory=dict)
    runs: dict[str, dict] = field(default_factory=dict)
    run_attempts: dict[str, dict] = field(default_factory=dict)
    run_events: dict[str, dict] = field(default_factory=dict)
    incidents: dict[str, dict] = field(default_factory=dict)
    artifacts: dict[str, dict] = field(default_factory=dict)
    render_jobs: dict[str, dict] = field(default_factory=dict)
    scientific_originals: dict[str, dict] = field(default_factory=dict)
    sync_conflicts: list[dict] = field(default_factory=list)
    path_guards: list[dict] = field(default_factory=list)
    idempotency: dict[str, str] = field(default_factory=dict)
    event_scope_index: dict[tuple[str, str | None, int], str] = field(default_factory=dict)
    event_canonical: dict[str, bytes] = field(default_factory=dict)
    send_count: int = 0
    rejected_count: int = 0

    # ------------------------------------------------------------- host rows
    def ingest_host(self, host: dict) -> dict:
        if not self.available:
            raise RemoteUnavailable("REMOTE_UNAVAILABLE", "fake Supabase is offline")
        host_id = host.get("host_id")
        if not isinstance(host_id, str) or not host_id:
            raise RemoteSchemaMismatch("REMOTE_SCHEMA_MISMATCH", "host_id is required")
        existing = self.hosts.get(host_id)
        if existing is not None:
            if existing.get("profile_sha256") != host.get("profile_sha256"):
                raise RemoteConflict("HOST_PROFILE_CONFLICT", "host profile conflict")
            return existing
        self.hosts[host_id] = dict(host)
        return self.hosts[host_id]

    def _check_available(self) -> None:
        if not self.available:
            raise RemoteUnavailable("REMOTE_UNAVAILABLE", "fake Supabase is offline")

    def _ensure_event_host(self, host_id: str) -> None:
        # Direct B4 tests ingest an event without a preceding host RPC.  The
        # real RPC layer would upsert the host first; the fake records a minimal
        # row so ownership checks still have a referent.
        self.hosts.setdefault(
            host_id,
            {
                "host_id": host_id,
                "host_label": host_id,
                "role": "runner",
                "os": "unknown",
                "profile_sha256": None,
            },
        )

    def _stored(self, event_id: str) -> dict:
        stored = dict(self.run_events[event_id])
        stored["canonical_sha256"] = __import__("hashlib").sha256(
            self.event_canonical[event_id]
        ).hexdigest()
        return stored

    def _reject(self, code: str, message: str) -> None:
        self.rejected_count += 1
        raise RemoteConflict(code, message)

    def ingest_event(self, event: dict) -> dict:
        self._check_available()
        try:
            validate_event(event)
        except ValueError as exc:
            code = getattr(exc, "code", "REMOTE_SCHEMA_MISMATCH")
            raise RemoteSchemaMismatch(code, str(exc)) from exc

        if event["sync_scope"] != "remote":
            self.rejected_count += 1
            raise RemoteLocalOnly(
                "REMOTE_LOCAL_ONLY_REJECTED",
                "local_only events must never be sent to the remote ledger",
            )

        canonical = canonical_event_bytes(event)
        expected_sha = compute_record_sha256(event)
        if expected_sha != event["record_sha256"]:
            self._reject("T14_RECORD_SHA256_MISMATCH", "record hash does not match canonical bytes")
        self.send_count += 1
        event_id = event["event_id"]
        key = event["idempotency_key"]
        scope_key = (event["run_uid"], event["attempt_uid"], int(event["event_sequence"]))

        # 1. event_id is the immutable primary key.  A retry may return the
        # existing row only when the canonical bytes are byte-identical.
        existing = self.run_events.get(event_id)
        if existing is not None:
            if self.event_canonical.get(event_id) == canonical:
                return self._stored(event_id)
            self._reject("OUTBOX_EVENT_ID_CONFLICT", "event_id reused with a different payload")

        # 2. idempotency key cannot point at a different event.
        existing_event_id = self.idempotency.get(key)
        if existing_event_id is not None:
            if existing_event_id == event_id and self.event_canonical.get(event_id) == canonical:
                return self._stored(event_id)
            self._reject("IDEMPOTENCY_CONFLICT", "idempotency key reused by a different event")

        # 3. A scope/sequence slot is unique even when the event type differs.
        existing_scope = self.event_scope_index.get(scope_key)
        if existing_scope is not None:
            if existing_scope == event_id and self.event_canonical.get(event_id) == canonical:
                return self._stored(event_id)
            self._reject(
                "EVENT_SEQUENCE_CONFLICT",
                "run/attempt/event_sequence already belongs to a different event",
            )

        # 4. Validate parent rows and host ownership before any projection.
        run = self.runs.get(event["run_uid"])
        if event["event_type"] == "run_reserved":
            if run is not None:
                if run.get("host_id") != event["host_id"]:
                    self._reject("HOST_OWNERSHIP_CONFLICT", "run is owned by another host")
                self._reject("RUN_ALREADY_RESERVED", "run_reserved already exists for run_uid")
        else:
            if run is None:
                raise RemoteParentMissing(
                    "REMOTE_PARENT_MISSING",
                    "run_reserved must arrive before any other run event",
                )
            if run.get("host_id") != event["host_id"]:
                self._reject("HOST_OWNERSHIP_CONFLICT", "event host does not own the run")

        attempt = None
        if event["attempt_uid"] is not None:
            attempt = self.run_attempts.get(event["attempt_uid"])
            if attempt is not None:
                if attempt.get("run_uid") != event["run_uid"]:
                    self._reject("ATTEMPT_SCOPE_CONFLICT", "attempt belongs to another run")
                if attempt.get("host_id") != event["host_id"]:
                    self._reject("HOST_OWNERSHIP_CONFLICT", "event host does not own the attempt")
            elif event["event_type"] != "attempt_started" and not (
                event["event_type"] == "attempt_failed"
                and event["payload"].get("failure_code")
                in {
                    "PROCESS_NOT_STARTED",
                    "PROCESS_STATE_UNKNOWN",
                    "PROCESS_LAUNCH_AMBIGUOUS",
                    "PREPARE_FAILED",
                    "RUN_INTERRUPTED",
                }
            ):
                raise RemoteParentMissing(
                    "REMOTE_PARENT_MISSING",
                    "attempt_started must arrive before other attempt events",
                )
        elif event["event_type"] in {
            "attempt_started",
            "attempt_heartbeat",
            "attempt_completed",
            "attempt_failed",
            "attempt_aborted",
        }:
            raise RemoteSchemaMismatch(
                "REMOTE_SCHEMA_MISMATCH",
                f"{event['event_type']} requires attempt_uid",
            )

        self._ensure_event_host(event["host_id"])
        self._project_event(event, attempt=attempt)

        stored = {
            "event_id": event_id,
            "idempotency_key": key,
            "run_uid": event["run_uid"],
            "attempt_uid": event["attempt_uid"],
            "event_type": event["event_type"],
            "event_sequence": event["event_sequence"],
            "host_id": event["host_id"],
            "display_run_id": event["display_run_id"],
            "payload": event["payload"],
            "record_sha256": event["record_sha256"],
        }
        self.run_events[event_id] = stored
        self.event_canonical[event_id] = canonical
        self.idempotency[key] = event_id
        self.event_scope_index[scope_key] = event_id
        if self.lose_next_response:
            self.lose_next_response = False
            raise RemoteResponseLost("REMOTE_RESPONSE_LOST", "remote committed but response was lost")
        return self._stored(event_id)

    # ------------------------------------------------------------- projection
    def _set_run_status(self, run: dict, target: str, *, reason: str = "") -> bool:
        if target not in RUN_STATUSES:
            return False
        if run["status"] == target:
            return True
        try:
            validate_transition("run", run["status"], target)
        except StateTransitionError:
            return False
        run["status"] = target
        run["status_reason"] = reason
        return True

    def _project_attempt_terminal(
        self,
        *,
        run: dict,
        attempt: dict,
        target: str,
        run_target: str,
        event: dict,
    ) -> None:
        late = False
        attempt_updated = False
        if attempt["status"] in ATTEMPT_TERMINAL:
            late = True
        else:
            try:
                validate_transition("attempt", attempt["status"], target)
            except StateTransitionError:
                late = True
            else:
                attempt["status"] = target
                attempt["ended_utc"] = event["recorded_utc"]
                attempt["last_event_id"] = event["event_id"]
                attempt_updated = True

        if attempt_updated and run.get("current_attempt_uid") == event["attempt_uid"]:
            if run["status"] in RUN_TERMINAL:
                late = True
            elif not self._set_run_status(run, run_target, reason=event["event_type"]):
                late = True
        if late:
            attempt["late_event_count"] = int(attempt.get("late_event_count", 0)) + 1
            attempt["last_late_event_id"] = event["event_id"]

    def _project_event(self, event: dict, *, attempt: dict | None) -> None:
        event_type = event["event_type"]
        run = self.runs.get(event["run_uid"])

        if event_type == "run_reserved":
            self.runs[event["run_uid"]] = {
                "run_uid": event["run_uid"],
                "display_run_id": event["display_run_id"],
                "host_id": event["host_id"],
                "stage": event["payload"]["stage"],
                "body": event["payload"]["body"],
                "run_dir_relpath": event["payload"]["run_dir_relpath"],
                "status": "reserved",
                "current_attempt_uid": None,
                "created_utc": event["recorded_utc"],
            }
            return

        assert run is not None
        if event_type == "attempt_started":
            if attempt is not None:
                # The event is retained in the remote ledger, but a second
                # start for an existing attempt is a late semantic event.  It
                # must not reset started_utc, overwrite the current attempt,
                # or crash the projection.
                attempt["late_event_count"] = int(attempt.get("late_event_count", 0)) + 1
                attempt["last_late_event_id"] = event["event_id"]
                return
            attempt = {
                "attempt_uid": event["attempt_uid"],
                "run_uid": event["run_uid"],
                "host_id": event["host_id"],
                "attempt_no": event["payload"]["attempt_no"],
                "status": "running",
                "started_utc": event["recorded_utc"],
                "pid": event["payload"]["pid"],
                "boot_id": event["payload"]["boot_id"],
                "process_start_ticks": event["payload"]["process_start_ticks"],
                "late_event_count": 0,
            }
            self.run_attempts[event["attempt_uid"]] = attempt
            current_uid = run.get("current_attempt_uid")
            current = self.run_attempts.get(current_uid) if current_uid else None
            if run["status"] == "reserved":
                self._set_run_status(run, "running", reason="attempt_started")
                run["current_attempt_uid"] = event["attempt_uid"]
            elif run["status"] != "running":
                attempt["late_event_count"] = int(attempt.get("late_event_count", 0)) + 1
                attempt["last_late_event_id"] = event["event_id"]
            elif current is not None and int(event["payload"]["attempt_no"]) <= int(
                current.get("attempt_no", 0)
            ):
                # A lower or equal attempt number is a late old start.  Keep
                # the current attempt pointer unchanged.  A higher number is a
                # newer attempt even if the remote has not yet seen the older
                # attempt's failure event (replay orders starts before other
                # attempt events).
                attempt["late_event_count"] = int(attempt.get("late_event_count", 0)) + 1
                attempt["last_late_event_id"] = event["event_id"]
            else:
                run["current_attempt_uid"] = event["attempt_uid"]
            return

        if (
            attempt is None
            and event_type == "attempt_failed"
            and event["payload"].get("failure_code")
            in {
                "PROCESS_NOT_STARTED",
                "PROCESS_STATE_UNKNOWN",
                "PROCESS_LAUNCH_AMBIGUOUS",
                "PREPARE_FAILED",
                "RUN_INTERRUPTED",
            }
        ):
            # A prepared attempt can fail before attempt_started is durably
            # recorded.  The failure event is the first remote evidence of that
            # attempt, so create the row in ``starting`` and project the failure
            # rather than inventing a process-start event.
            attempt = {
                "attempt_uid": event["attempt_uid"],
                "run_uid": event["run_uid"],
                "host_id": event["host_id"],
                "attempt_no": int(event["payload"].get("attempt_no", 1)),
                "status": "starting",
                "started_utc": None,
                "late_event_count": 0,
            }
            self.run_attempts[event["attempt_uid"]] = attempt
            run["current_attempt_uid"] = event["attempt_uid"]

        if event_type == "incident_opened":
            incident_id = event["payload"]["incident_id"]
            if incident_id in self.incidents:
                self._reject("INCIDENT_ALREADY_OPENED", "incident already exists")
            self.incidents[incident_id] = {
                "incident_id": incident_id,
                "run_uid": event["run_uid"],
                "attempt_uid": event["attempt_uid"],
                "severity": event["payload"]["severity"],
                "code": event["payload"]["code"],
                "message": event["payload"]["message"],
                "opened_utc": event["recorded_utc"],
                "closed": False,
            }
            code = event["payload"]["code"]
            if code == "RUN_QUARANTINED":
                self._set_run_status(run, "quarantined", reason=code)
            elif code == "RUN_ABANDONED":
                self._set_run_status(run, "abandoned", reason=code)
            elif code == "RUN_INTERRUPTED":
                self._set_run_status(run, "interrupted", reason=code)
            return

        if event_type == "incident_closed":
            incident_id = event["payload"]["incident_id"]
            incident = self.incidents.get(incident_id)
            if incident is None:
                raise RemoteParentMissing(
                    "REMOTE_PARENT_MISSING",
                    "incident_opened must arrive before incident_closed",
                )
            incident["closed"] = True
            incident["closed_utc"] = event["recorded_utc"]
            incident["resolution"] = event["payload"]["resolution"]
            return

        if attempt is None:
            # run-level event
            if event_type == "registry_recovered":
                details = event["payload"].get("details")
                if isinstance(details, dict):
                    to_status = details.get("to_status")
                    if isinstance(to_status, str):
                        self._set_run_status(run, to_status, reason="registry_recovered")
                return
            if event_type == "sync_conflict":
                self.sync_conflicts.append(
                    {
                        "event_id": event["event_id"],
                        "run_uid": event["run_uid"],
                        "conflict_type": event["payload"]["conflict_type"],
                        "resolution": event["payload"]["resolution"],
                    }
                )
                return
            if event_type == "path_guard_rejected":
                self.path_guards.append(dict(event["payload"]))
                return
            if event_type == "scientific_original_verified":
                self.scientific_originals[event["payload"]["sha256"]] = dict(event["payload"])
                return
            if event_type == "render_job_queued":
                render_job_id = event["payload"]["render_job_id"]
                if render_job_id in self.render_jobs:
                    self._reject("RENDER_JOB_ALREADY_EXISTS", "render job already exists")
                self.render_jobs[render_job_id] = {
                    "render_job_id": render_job_id,
                    "run_uid": event["run_uid"],
                    "status": "queued",
                    "backend": event["payload"]["backend"],
                }
                return
            if event_type in {"render_job_completed", "render_job_failed"}:
                render_job_id = event["payload"]["render_job_id"]
                job = self.render_jobs.get(render_job_id)
                if job is None:
                    raise RemoteParentMissing(
                        "REMOTE_PARENT_MISSING",
                        "render_job_queued must arrive before completion/failure",
                    )
                job["status"] = "completed" if event_type == "render_job_completed" else "failed"
                job["last_event_id"] = event["event_id"]
                return
            # run_reserved was handled above; all other run-level events are
            # evidence-only and have no separate projection row yet.
            return

        if event_type == "attempt_heartbeat":
            if attempt["status"] in ATTEMPT_TERMINAL:
                attempt["late_event_count"] = int(attempt.get("late_event_count", 0)) + 1
                attempt["last_late_event_id"] = event["event_id"]
            else:
                attempt["heartbeat_seq"] = event["payload"]["heartbeat_seq"]
                attempt["elapsed_seconds"] = event["payload"]["elapsed_seconds"]
            return

        if event_type == "attempt_completed":
            self._project_attempt_terminal(
                run=run,
                attempt=attempt,
                target="completed",
                run_target="completed",
                event=event,
            )
            return

        if event_type == "attempt_aborted":
            self._project_attempt_terminal(
                run=run,
                attempt=attempt,
                target="aborted",
                run_target="aborted",
                event=event,
            )
            return

        if event_type == "attempt_failed":
            failure_code = str(event["payload"].get("failure_code", ""))
            if failure_code in {
                "PROCESS_STATE_UNKNOWN",
                "PROCESS_UNKNOWN",
                "PROCESS_LAUNCH_AMBIGUOUS",
            }:
                target = "unknown"
                run_target = "quarantined" if run["status"] == "reserved" else "interrupted"
            elif failure_code in {"RUN_INTERRUPTED", "INTERRUPTED"}:
                target, run_target = "interrupted", "interrupted"
            elif failure_code in {
                "PROCESS_NOT_STARTED",
                "PREPARE_FAILED",
                "RUN_DIR_CREATE_FAILED",
                "MANIFEST_FAILED",
                "MANIFEST_WRITE_FAILED",
            }:
                target, run_target = "failed_before_start", "failed_before_start"
            else:
                target, run_target = "failed", "failed"
            self._project_attempt_terminal(
                run=run,
                attempt=attempt,
                target=target,
                run_target=run_target,
                event=event,
            )
            return

        if event_type == "artifact_recorded":
            artifact_id = event["payload"]["artifact_id"]
            if artifact_id in self.artifacts:
                self._reject("ARTIFACT_ALREADY_EXISTS", "artifact_id already exists")
            self.artifacts[artifact_id] = {
                "artifact_id": artifact_id,
                "run_uid": event["run_uid"],
                "attempt_uid": event["attempt_uid"],
                "kind": event["payload"]["kind"],
                "relative_path": event["payload"]["relative_path"],
                "sha256": event["payload"]["sha256"],
                "size_bytes": event["payload"]["size_bytes"],
                "storage_tier": event["payload"]["storage_tier"],
            }
            return

    # ---------------------------------------------------------------- summary
    def snapshot(self) -> dict:
        return {
            "hosts": len(self.hosts),
            "runs": len(self.runs),
            "run_attempts": len(self.run_attempts),
            "run_events": len(self.run_events),
            "incidents": len(self.incidents),
            "artifacts": len(self.artifacts),
            "render_jobs": len(self.render_jobs),
            "send_count": self.send_count,
            "rejected_count": self.rejected_count,
        }


def replay_order(events: list[dict]) -> list[dict]:
    """Order by run, then parent rows, then event sequence.

    ``run_reserved`` is the parent of every run.  ``attempt_started`` is the
    parent of other attempt events.  Sorting by wall clock is deliberately
    forbidden.  A local-only event may be absent from a remote replay, so a
    remote batch is allowed to have a non-contiguous ``prev_record_sha256``
    chain; the *local* chain is validated in full before the batch is built.
    """
    def key(event: dict) -> tuple:
        attempt = event.get("attempt_uid")
        if event["event_type"] == "run_reserved":
            parent_rank = 0
        elif event["event_type"] == "attempt_started":
            parent_rank = 1
        elif attempt is None:
            parent_rank = 0
        else:
            parent_rank = 2
        return (
            event["run_uid"],
            parent_rank,
            attempt or "",
            int(event["event_sequence"]),
            event["event_id"],
        )

    return sorted(events, key=key)


@dataclass
class SyncWorker:
    store: SqliteRegistryOutbox
    adapter: FakeSupabase
    retry_backoff_seconds: tuple[int, ...] = ()
    max_attempts: int = 12
    clock: Any | None = None

    def _now(self) -> str:
        if self.clock is not None:
            return str(self.clock())
        store_clock = getattr(self.store, "clock", None)
        return str(store_clock()) if callable(store_clock) else _utc_now()

    def _next_retry(self, *, attempts_after_failure: int) -> str | None:
        if not self.retry_backoff_seconds:
            return None
        index = min(max(attempts_after_failure - 1, 0), len(self.retry_backoff_seconds) - 1)
        return _add_seconds(self._now(), self.retry_backoff_seconds[index])

    def _retry_or_dead(self, event: dict, *, attempts_before: int, exc: RemoteError) -> str:
        attempts_after = attempts_before + 1
        if attempts_after >= self.max_attempts:
            self.store.mark_sync(
                event["event_id"],
                status="dead_letter",
                error_code="SYNC_RETRY_EXHAUSTED",
                error_message=f"retry budget exhausted after {attempts_after} attempts; last={exc.code}",
            )
            return "dead_letter"
        self.store.mark_sync(
            event["event_id"],
            status="retry",
            error_code=exc.code,
            error_message=exc.message,
            next_retry_utc=self._next_retry(attempts_after_failure=attempts_after),
        )
        return "retry"

    def sync_once(self, *, limit: int = 100) -> dict:
        self.store.reconstruct_sync_state()
        try:
            self.store.validate_outbox_chain()
        except T14StoreError as exc:
            return {
                "chain_ok": False,
                "chain_error_code": exc.code,
                "chain_error": exc.message,
                "considered": 0,
                "sent": 0,
                "synced": 0,
                "retries": 0,
                "dead_letter": 0,
                "local_only": sum(
                    1 for row in self.store.get_sync_state() if row["status"] == "local_only"
                ),
                "skipped_backoff": 0,
                "remote": self.adapter.snapshot(),
            }

        state_by_id = {row["event_id"]: row for row in self.store.get_sync_state()}
        local_only = sum(1 for row in state_by_id.values() if row["status"] == "local_only")
        candidates = []
        for event in self.store.get_event_objects():
            state = state_by_id.get(event["event_id"])
            if state is None:
                continue
            if state["status"] not in {"pending", "retry"}:
                continue
            if event["sync_scope"] != "remote":
                # Defensive: reconstruct_sync_state should already classify it.
                continue
            candidates.append(event)
        events = replay_order(candidates)[:limit]
        sent = 0
        synced = 0
        retries = 0
        dead = 0
        skipped_backoff = 0
        now = self._now()
        for event in events:
            state = state_by_id[event["event_id"]]
            if not _is_due(now, state.get("next_retry_utc")):
                skipped_backoff += 1
                continue
            attempts_before = int(state.get("attempts") or 0)
            try:
                stored = self.adapter.ingest_event(event)
                self.store.mark_sync(
                    event["event_id"],
                    status="synced",
                    remote_table="run_events",
                    remote_id=stored["event_id"],
                )
                synced += 1
                sent += 1
            except RemoteResponseLost as exc:
                sent += 1
                self._retry_or_dead(event, attempts_before=attempts_before, exc=exc)
                retries += 1
            except (RemoteUnavailable, RemoteParentMissing) as exc:
                self._retry_or_dead(event, attempts_before=attempts_before, exc=exc)
                retries += 1
            except RemoteConflict as exc:
                self.store.mark_sync(
                    event["event_id"],
                    status="dead_letter",
                    error_code=exc.code,
                    error_message=exc.message,
                )
                dead += 1
            except RemoteLocalOnly as exc:
                # Should be unreachable because candidates are filtered.  If a
                # caller bypasses the filter, retain the event locally and never
                # send it again.
                self.store.mark_sync(
                    event["event_id"],
                    status="local_only",
                    error_code=exc.code,
                    error_message=exc.message,
                )
                local_only += 1
            except RemoteSchemaMismatch as exc:
                self.store.mark_sync(
                    event["event_id"],
                    status="dead_letter",
                    error_code=exc.code,
                    error_message=exc.message,
                )
                dead += 1
            except (RemoteError, T14StoreError, ValueError) as exc:
                code = getattr(exc, "code", "REMOTE_ERROR")
                self.store.mark_sync(
                    event["event_id"],
                    status="dead_letter",
                    error_code=code,
                    error_message=str(exc),
                )
                dead += 1
        return {
            "chain_ok": True,
            "considered": len(events),
            "sent": sent,
            "synced": synced,
            "retries": retries,
            "dead_letter": dead,
            "local_only": local_only,
            "skipped_backoff": skipped_backoff,
            "remote": self.adapter.snapshot(),
        }
