#!/usr/bin/env python3
"""T14 fake Supabase adapter and local replay worker.

The adapter follows the logical table and idempotency rules in
`T14_SUPABASE_INTERFACE_CONTRACT.md`.  It never contacts a network.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .events import validate_event
from .sqlite_store import SqliteRegistryOutbox, T14StoreError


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


@dataclass
class FakeSupabase:
    """In-process fake with the same parent-child ordering as the contract."""

    available: bool = True
    lose_next_response: bool = False
    hosts: dict[str, dict] = field(default_factory=dict)
    runs: dict[str, dict] = field(default_factory=dict)
    run_attempts: dict[str, dict] = field(default_factory=dict)
    run_events: dict[str, dict] = field(default_factory=dict)
    incidents: dict[str, dict] = field(default_factory=dict)
    idempotency: dict[str, str] = field(default_factory=dict)
    send_count: int = 0

    def ingest_host(self, host: dict) -> dict:
        if not self.available:
            raise RemoteUnavailable("REMOTE_UNAVAILABLE", "fake Supabase is offline")
        host_id = host["host_id"]
        existing = self.hosts.get(host_id)
        if existing is not None:
            if existing.get("profile_sha256") != host.get("profile_sha256"):
                raise RemoteConflict("REMOTE_CONFLICT", "host profile conflict")
            return existing
        self.hosts[host_id] = dict(host)
        return self.hosts[host_id]

    def _check_available(self) -> None:
        if not self.available:
            raise RemoteUnavailable("REMOTE_UNAVAILABLE", "fake Supabase is offline")

    def ingest_event(self, event: dict) -> dict:
        self._check_available()
        validate_event(event)
        self.send_count += 1
        key = event["idempotency_key"]
        existing_event_id = self.idempotency.get(key)
        if existing_event_id is not None:
            existing = self.run_events.get(existing_event_id)
            if existing is None:
                raise RemoteConflict("REMOTE_CONFLICT", "idempotency index points to a missing event")
            if existing["event_id"] == event["event_id"]:
                return existing
            raise RemoteConflict("REMOTE_CONFLICT", "idempotency key reused by a different event")

        if event["event_type"] == "run_reserved":
            run_uid = event["run_uid"]
            existing_run = self.runs.get(run_uid)
            if existing_run is not None:
                if existing_run.get("display_run_id") != event["display_run_id"]:
                    raise RemoteConflict("REMOTE_CONFLICT", "run_uid exists with a different display ID")
            else:
                self.runs[run_uid] = {
                    "run_uid": run_uid,
                    "display_run_id": event["display_run_id"],
                    "host_id": event["host_id"],
                    "stage": event["payload"]["stage"],
                    "body": event["payload"]["body"],
                    "status": "reserved",
                    "created_utc": event["recorded_utc"],
                }
        elif event["event_type"] == "attempt_started":
            if event["run_uid"] not in self.runs:
                raise RemoteParentMissing("REMOTE_PARENT_MISSING", "run_reserved must arrive before attempt_started")
            attempt_uid = event["attempt_uid"]
            if attempt_uid not in self.run_attempts:
                self.run_attempts[attempt_uid] = {
                    "attempt_uid": attempt_uid,
                    "run_uid": event["run_uid"],
                    "attempt_no": event["payload"]["attempt_no"],
                    "status": "running",
                    "started_utc": event["recorded_utc"],
                }
        elif event["event_type"].startswith("attempt_"):
            if event["run_uid"] not in self.runs:
                raise RemoteParentMissing("REMOTE_PARENT_MISSING", "run row is missing")
            if event["attempt_uid"] not in self.run_attempts:
                raise RemoteParentMissing("REMOTE_PARENT_MISSING", "attempt row is missing")
            if event["event_type"] == "attempt_completed":
                self.run_attempts[event["attempt_uid"]]["status"] = "completed"
                self.runs[event["run_uid"]]["status"] = "completed"
            elif event["event_type"] == "attempt_failed":
                self.run_attempts[event["attempt_uid"]]["status"] = "failed"
                self.runs[event["run_uid"]]["status"] = "failed"
        elif event["event_type"] == "incident_opened":
            incident_id = event["payload"]["incident_id"]
            self.incidents.setdefault(
                incident_id,
                {
                    "incident_id": incident_id,
                    "run_uid": event["run_uid"],
                    "severity": event["payload"]["severity"],
                    "code": event["payload"]["code"],
                },
            )
        elif event["event_type"] == "incident_closed":
            incident_id = event["payload"]["incident_id"]
            if incident_id in self.incidents:
                self.incidents[incident_id]["closed"] = True

        stored = {
            "event_id": event["event_id"],
            "idempotency_key": key,
            "run_uid": event["run_uid"],
            "attempt_uid": event["attempt_uid"],
            "event_type": event["event_type"],
            "event_sequence": event["event_sequence"],
            "payload": event["payload"],
            "record_sha256": event["record_sha256"],
        }
        self.run_events[event["event_id"]] = stored
        self.idempotency[key] = event["event_id"]
        if self.lose_next_response:
            self.lose_next_response = False
            raise RemoteResponseLost("REMOTE_RESPONSE_LOST", "remote committed but response was lost")
        return stored

    def snapshot(self) -> dict:
        return {
            "hosts": len(self.hosts),
            "runs": len(self.runs),
            "run_attempts": len(self.run_attempts),
            "run_events": len(self.run_events),
            "incidents": len(self.incidents),
            "send_count": self.send_count,
        }


def replay_order(events: list[dict]) -> list[dict]:
    """Order by run, then parent rows, then event sequence.

    `run_reserved` is the parent of every run.  `attempt_started` is the parent
    of other attempt events.  Sorting by wall clock is deliberately forbidden.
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

    def sync_once(self, *, limit: int = 100) -> dict:
        self.store.reconstruct_sync_state()
        state_by_id = {row["event_id"]: row for row in self.store.get_sync_state()}
        pending = [
            row
            for row in self.store.get_events()
            if state_by_id.get(row["event_id"], {}).get("status") in {"pending", "retry"}
        ]
        events = []
        for row in pending:
            event = json.loads(row["canonical_bytes"].decode("utf-8"))
            event["record_sha256"] = row["record_sha256"]
            events.append(event)
        events = replay_order(events)[:limit]
        sent = 0
        synced = 0
        retries = 0
        dead = 0
        for event in events:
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
                self.store.mark_sync(
                    event["event_id"],
                    status="retry",
                    remote_table="run_events",
                    error_code=exc.code,
                    error_message=exc.message,
                )
                retries += 1
                sent += 1
            except RemoteUnavailable as exc:
                self.store.mark_sync(
                    event["event_id"],
                    status="retry",
                    error_code=exc.code,
                    error_message=exc.message,
                )
                retries += 1
            except RemoteParentMissing as exc:
                # Parent ordering is a hard gate; leave the child pending.
                self.store.mark_sync(
                    event["event_id"],
                    status="retry",
                    error_code=exc.code,
                    error_message=exc.message,
                )
                retries += 1
            except RemoteConflict as exc:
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
            "considered": len(events),
            "sent": sent,
            "synced": synced,
            "retries": retries,
            "dead_letter": dead,
            "remote": self.adapter.snapshot(),
        }
