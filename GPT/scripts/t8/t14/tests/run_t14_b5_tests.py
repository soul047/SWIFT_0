#!/usr/bin/env python3
"""T14 B5 integrity/synchronization regression tests.

Run from the repository root with ``PYTHONPATH=GPT/scripts/t8``.  This suite
uses temporary directories only.  It never starts SWIFT, touches operational
Registry/RUNS_ROOT data, or contacts Supabase.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Callable

from t14.events import (
    canonical_event_bytes,
    compute_record_sha256,
    validate_event,
    validate_event_chain,
)
from t14.ids import new_event_id, new_run_uid
from t14.profile import HostProfile, load_profile_fixture, validate_profile_dict
from t14.sqlite_store import SqliteRegistryOutbox, T14StoreError
from t14.state import (
    ATTEMPT_STATUSES,
    ATTEMPT_TERMINAL,
    RUN_STATUSES,
    RUN_TERMINAL,
    StateTransitionError,
    validate_transition,
)
from t14.sync import (
    FakeSupabase,
    RemoteConflict,
    RemoteLocalOnly,
    RemoteParentMissing,
    SyncWorker,
)

REPO_ROOT = Path(__file__).resolve().parents[5]
BOOT_ID = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()


def profile_dict(root: Path) -> dict:
    control = root / "control"
    return {
        "schema_version": "1.0",
        "host_id": "host-test-01",
        "host_label": "Test Host",
        "role": "education",
        "os": "windows-wsl2",
        "wsl": {
            "distro": "Ubuntu",
            "control_root": str(control),
            "runs_root": str(control / "runs"),
            "registry_path": str(control / "registry" / "RUN_REGISTRY.json"),
            "outbox_path": str(control / "outbox" / "events.jsonl"),
        },
        "swift": {
            "impact_binary": "/opt/swift/bin/swift",
            "settling_binary": "/opt/swift-settling/bin/swift",
            "python": "/opt/venv/bin/python",
            "eos_path": "/opt/swift/eos",
        },
        "resources": {"cpu_threads": 4, "memory_limit_gib": 8, "viewer_port": 8501},
        "render": {"backend": "cpu", "gpu_device": None, "width": 1920, "height": 1080, "fps": 30},
        "gpu": {"physics_device": None, "render_device": None, "shared": False},
        "windows": {
            "data_root": "D:\\SWIFT_DATA",
            "render_root": "D:\\SWIFT_DATA\\render",
            "final_video_root": "D:\\SWIFT_DATA\\final",
        },
    }


def make_store(root: Path) -> tuple[SqliteRegistryOutbox, HostProfile]:
    for sub in ("runs", "registry", "outbox"):
        (root / "control" / sub).mkdir(parents=True, exist_ok=True)
    profile = load_profile_fixture(profile_dict(root), require_filesystem=True)
    store = SqliteRegistryOutbox(profile.sqlite_path)
    store.initialize()
    store.register_host(profile)
    return store, profile


def reserve(store: SqliteRegistryOutbox, profile: HostProfile, *, display: str = "b5-run-01", **kwargs):
    return store.reserve_run(
        host_id=profile.host_id,
        display_run_id=display,
        stage="impact",
        body="combined",
        run_dir_relpath=display,
        **kwargs,
    )


def commit_and_start(store: SqliteRegistryOutbox, reserved, *, pid: int, ticks: int | None = None):
    store.commit_reservation(reserved.run_uid, reserved.token)
    return store.start_attempt(
        run_uid=reserved.run_uid,
        pid=pid,
        command_sha256="a" * 64,
        boot_id=BOOT_ID,
        process_start_ticks=ticks,
    )


def event_object(store: SqliteRegistryOutbox, index: int = -1) -> dict:
    return store.get_event_objects()[index]


def clone_event(event: dict) -> dict:
    return json.loads(json.dumps(event))


def rehash(event: dict) -> dict:
    event["record_sha256"] = compute_record_sha256(event)
    return event


def expect_error(fn: Callable[[], Any], code: str) -> Exception:
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        actual = getattr(exc, "code", None)
        if actual != code:
            raise AssertionError(f"expected {code!r}, got {actual!r}: {exc}") from exc
        return exc
    raise AssertionError(f"expected {code!r}, but no exception was raised")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------ B5 cases
def b5_01_event_id_payload_conflict() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = event_object(store)
        adapter = FakeSupabase()
        adapter.ingest_event(event)
        changed = clone_event(event)
        changed["payload"]["stage"] = "settle"
        rehash(changed)
        expect_error(lambda: adapter.ingest_event(changed), "OUTBOX_EVENT_ID_CONFLICT")
        assert adapter.snapshot()["run_events"] == 1
        return {"remote_events": 1, "conflict": "OUTBOX_EVENT_ID_CONFLICT"}


def b5_02_idempotency_key_different_event_id() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = event_object(store)
        adapter = FakeSupabase()
        adapter.ingest_event(event)
        changed = clone_event(event)
        changed["event_id"] = new_event_id()
        rehash(changed)
        expect_error(lambda: adapter.ingest_event(changed), "IDEMPOTENCY_CONFLICT")
        assert adapter.snapshot()["run_events"] == 1
        return {"remote_events": 1, "conflict": "IDEMPOTENCY_CONFLICT"}


def b5_03_scope_sequence_different_type() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        run_event = event_object(store)
        adapter = FakeSupabase()
        adapter.ingest_event(run_event)
        candidate = store.build_event(
            run_uid=reserved.run_uid,
            attempt_uid=None,
            event_type="incident_opened",
            event_sequence=1,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
            payload={
                "incident_id": new_event_id(),
                "severity": "warning",
                "code": "TEST",
                "message": "same sequence",
                "evidence_relpath": "",
            },
        )
        expect_error(lambda: adapter.ingest_event(candidate), "EVENT_SEQUENCE_CONFLICT")
        return {"conflict": "EVENT_SEQUENCE_CONFLICT"}


def b5_04_local_only_not_sent() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        local_event = store.build_event(
            run_uid=reserved.run_uid,
            attempt_uid=None,
            event_type="outbox_recovered",
            event_sequence=2,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
            payload={
                "valid_event_count": 1,
                "partial_tail_bytes": 0,
                "quarantine_relpath": "",
                "rebuilt_index_sha256": "b" * 64,
            },
            sync_scope="local_only",
        )
        assert store.append_event(local_event).status == "inserted"
        adapter = FakeSupabase()
        expect_error(lambda: adapter.ingest_event(local_event), "REMOTE_LOCAL_ONLY_REJECTED")
        worker = SyncWorker(store, adapter)
        result = worker.sync_once()
        assert result["synced"] == 1
        assert result["local_only"] == 1
        assert adapter.snapshot()["run_events"] == 1
        assert store.counts()["sync_pending"] == 0
        return {"local_only": result["local_only"], "remote_events": 1}


def b5_05_first_record_prev_mismatch() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = clone_event(event_object(store))
        event["prev_record_sha256"] = "f" * 64
        rehash(event)
        expect_error(lambda: validate_event_chain([event]), "OUTBOX_CHAIN_MISMATCH")
        return {"rejected": "OUTBOX_CHAIN_MISMATCH"}


def b5_06_internal_chain_corruption_replay_blocked() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = event_object(store)
        conn = store._connect()
        try:
            conn.execute("DROP TRIGGER IF EXISTS outbox_events_no_update")
            # canonical_bytes excludes record_sha256; change one byte while
            # leaving the stored record hash untouched.
            row = conn.execute(
                "SELECT canonical_bytes FROM outbox_events WHERE event_id=?", (event["event_id"],)
            ).fetchone()
            raw = bytes(row["canonical_bytes"]).replace(b'"impact"', b'"settle"', 1)
            conn.execute(
                "UPDATE outbox_events SET canonical_bytes=? WHERE event_id=?",
                (raw, event["event_id"]),
            )
            conn.commit()
        finally:
            conn.close()
        expect_error(lambda: store.validate_outbox_chain(), "T14_RECORD_SHA256_MISMATCH")
        adapter = FakeSupabase()
        result = SyncWorker(store, adapter).sync_once()
        assert result["chain_ok"] is False
        assert result["sent"] == 0
        assert adapter.snapshot()["run_events"] == 0
        return {"chain_ok": False, "sent": 0}


def b5_07_normal_reservation_recovery_guard() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(
            store,
            profile,
            owner_pid=os.getpid(),
            owner_boot_id=BOOT_ID,
            lease_seconds=60,
        )
        store.commit_reservation(reserved.run_uid, reserved.token)
        prepared = store.prepare_attempt(
            run_uid=reserved.run_uid,
            token=reserved.token,
            command_sha256="a" * 64,
        )
        result = store.recover_after_crash()
        assert any(a["action"] == "left_owner_alive" for a in result["actions"])
        assert store.get_runs()[0]["status"] == "reserved"
        assert store.get_attempts()[0]["status"] == "starting"
        return {"actions": result["actions"], "attempt": prepared.attempt_uid}


def b5_08_run_dir_created_before_process() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(
            store,
            profile,
            owner_pid=999999,
            owner_boot_id=BOOT_ID,
            lease_seconds=0,
        )
        store.commit_reservation(reserved.run_uid, reserved.token)
        prepared = store.prepare_attempt(
            run_uid=reserved.run_uid,
            token=reserved.token,
            command_sha256="a" * 64,
        )
        result = store.recover_after_crash()
        assert store.get_runs()[0]["status"] == "failed_before_start"
        assert store.get_attempts()[0]["status"] == "failed_before_start"
        assert any(a["action"] == "sealed_before_start" for a in result["actions"])
        return {"attempt": prepared.attempt_uid, "actions": result["actions"]}


def b5_09_process_started_attempt_record_failed_no_kill() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(
            store,
            profile,
            owner_pid=999999,
            owner_boot_id=BOOT_ID,
            lease_seconds=0,
        )
        store.commit_reservation(reserved.run_uid, reserved.token)
        prepared = store.prepare_attempt(
            run_uid=reserved.run_uid,
            token=reserved.token,
            command_sha256="a" * 64,
        )
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            expect_error(
                lambda: store.start_prepared_attempt(
                    run_uid=reserved.run_uid,
                    attempt_uid=prepared.attempt_uid,
                    token=reserved.token,
                    pid=child.pid,
                    command_sha256="a" * 64,
                    boot_id=BOOT_ID,
                    process_start_ticks=0,
                ),
                "PROCESS_NOT_LIVE",
            )
            result = store.recover_after_crash()
            assert child.poll() is None, "recovery must never kill a live process"
            assert store.get_attempts()[0]["status"] == "failed_before_start"
            return {"child_alive": True, "actions": result["actions"]}
        finally:
            child.kill()
            child.wait(timeout=5)


def b5_10_interrupted_and_failed_before_start_remote() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        run_a = reserve(store, profile, display="b5-interrupted", owner_pid=999999, lease_seconds=0)
        store.commit_reservation(run_a.run_uid, run_a.token)
        store.start_attempt(
            run_uid=run_a.run_uid,
            pid=999999,
            command_sha256="a" * 64,
            boot_id=BOOT_ID,
            process_start_ticks=0,
        )
        run_b = reserve(store, profile, display="b5-before-start", owner_pid=999999, lease_seconds=0)
        store.commit_reservation(run_b.run_uid, run_b.token)
        store.prepare_attempt(run_uid=run_b.run_uid, token=run_b.token, command_sha256="a" * 64)
        store.recover_after_crash()
        adapter = FakeSupabase()
        result = SyncWorker(store, adapter).sync_once()
        assert adapter.runs[run_a.run_uid]["status"] == "interrupted"
        assert adapter.runs[run_b.run_uid]["status"] == "failed_before_start"
        assert adapter.run_attempts[store.get_attempts(run_a.run_uid)[0]["attempt_uid"]]["status"] == "interrupted"
        assert adapter.run_attempts[store.get_attempts(run_b.run_uid)[0]["attempt_uid"]]["status"] == "failed_before_start"
        return {"synced": result["synced"], "a": "interrupted", "b": "failed_before_start"}


def b5_11_late_old_attempt_event() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile, owner_pid=os.getpid(), lease_seconds=60)
        store.commit_reservation(reserved.run_uid, reserved.token)
        first = store.start_attempt(
            run_uid=reserved.run_uid,
            pid=os.getpid(),
            command_sha256="a" * 64,
            boot_id=BOOT_ID,
            process_start_ticks=None,
        )
        # Fixture: make attempt 1 look terminally failed locally, then start a
        # newer attempt.  The late event is still a valid outbox record.
        conn = store._connect()
        try:
            conn.execute("UPDATE run_attempts SET status='failed' WHERE attempt_uid=?", (first.attempt_uid,))
            conn.execute(
                "UPDATE runs SET status='running', current_attempt_uid=NULL WHERE run_uid=?",
                (reserved.run_uid,),
            )
            conn.commit()
        finally:
            conn.close()
        second = store.start_attempt(
            run_uid=reserved.run_uid,
            pid=os.getpid(),
            command_sha256="b" * 64,
            boot_id=BOOT_ID,
        )
        late = store.build_event(
            run_uid=reserved.run_uid,
            attempt_uid=first.attempt_uid,
            event_type="attempt_failed",
            event_sequence=2,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
            payload={
                "exit_code": 1,
                "failure_code": "LATE_TEST",
                "failure_message": "late old attempt event",
                "duration_seconds": 1.0,
                "evidence_relpath": "",
            },
        )
        assert store.append_event(late).status == "inserted"
        adapter = FakeSupabase()
        SyncWorker(store, adapter).sync_once()
        assert adapter.runs[reserved.run_uid]["status"] == "running"
        assert adapter.run_attempts[first.attempt_uid]["status"] == "failed"
        assert adapter.run_attempts[second.attempt_uid]["status"] == "running"
        assert adapter.run_attempts[first.attempt_uid]["late_event_count"] == 0
        return {"run": "running", "old_attempt": "failed", "new_attempt": "running"}


def b5_12_multi_host_ownership_conflict() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        adapter = FakeSupabase()
        adapter.ingest_event(event_object(store, 0))
        store.commit_reservation(reserved.run_uid, reserved.token)
        attempt = store.start_attempt(
            run_uid=reserved.run_uid,
            pid=os.getpid(),
            command_sha256="a" * 64,
            boot_id=BOOT_ID,
        )
        changed = clone_event(attempt.event)
        changed["host_id"] = "host-other-01"
        rehash(changed)
        expect_error(lambda: adapter.ingest_event(changed), "HOST_OWNERSHIP_CONFLICT")
        return {"conflict": "HOST_OWNERSHIP_CONFLICT"}


def b5_13_retry_not_before_due() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        fixed = {"now": "2026-12-13T00:00:00Z"}
        store.clock = lambda: fixed["now"]
        reserve(store, profile)
        adapter = FakeSupabase(available=False)
        worker = SyncWorker(store, adapter, retry_backoff_seconds=(5, 15), max_attempts=5)
        first = worker.sync_once()
        assert first["retries"] == 1
        second = worker.sync_once()
        assert second["skipped_backoff"] == 1
        assert second["sent"] == 0
        adapter.available = True
        fixed["now"] = "2026-12-13T00:00:06Z"
        third = worker.sync_once()
        assert third["synced"] == 1
        return {"first_retries": 1, "skipped": 1, "synced_after_due": 1}


def b5_14_response_loss_duplicate() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        adapter = FakeSupabase(lose_next_response=True)
        worker = SyncWorker(store, adapter)
        first = worker.sync_once()
        assert first["retries"] == 1
        event_id = event_object(store)["event_id"]
        retry = worker.sync_once()
        assert retry["synced"] == 1
        assert adapter.snapshot()["run_events"] == 1
        duplicate = adapter.ingest_event(event_object(store))
        assert duplicate["event_id"] == event_id
        assert adapter.snapshot()["run_events"] == 1
        return {"remote_events": 1, "duplicate_event_id": event_id}


def b5_15_pid_or_ticks_unverifiable() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile, owner_pid=999999, lease_seconds=0)
        store.commit_reservation(reserved.run_uid, reserved.token)
        prepared = store.prepare_attempt(
            run_uid=reserved.run_uid,
            token=reserved.token,
            command_sha256="a" * 64,
        )
        conn = store._connect()
        try:
            conn.execute(
                "UPDATE run_attempts SET pid=?, boot_id='unknown', process_start_ticks=NULL WHERE attempt_uid=?",
                (os.getpid(), prepared.attempt_uid),
            )
            conn.commit()
        finally:
            conn.close()
        result = store.recover_after_crash()
        assert store.get_attempts()[0]["status"] == "unknown"
        assert store.get_runs()[0]["status"] == "quarantined"
        assert any(a["action"] == "quarantined_unknown" for a in result["actions"])
        return {"attempt": "unknown", "run": "quarantined", "auto_kill": result["auto_kill"]}


def b5_16_scientific_original_protected() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        science = root / "T4-2_DemoImpactRun4"
        science.mkdir()
        original = science / "snapshot_0000.hdf5"
        original.write_bytes(b"science-original")
        before = sha256_file(original)
        store, profile = make_store(root)
        reserve(store, profile)
        expect_error(
            lambda: store.reserve_run(
                host_id=profile.host_id,
                display_run_id="b5-escape",
                stage="impact",
                body="combined",
                run_dir_relpath="../T4-2_DemoImpactRun4",
            ),
            "EVENT_RELATIVE_PATH_INVALID",
        )
        adapter = FakeSupabase()
        SyncWorker(store, adapter).sync_once()
        assert sha256_file(original) == before
        assert adapter.snapshot()["run_events"] == 1
        return {"sha256_unchanged": before, "path_guard": "EVENT_RELATIVE_PATH_INVALID"}


def b5_17_schema_runtime_cross_check() -> dict:
    try:
        import jsonschema
    except ImportError as exc:  # pragma: no cover - only on missing test venv
        raise AssertionError("jsonschema is required for the cross-check") from exc
    schema_path = REPO_ROOT / "GPT" / "scripts" / "t8" / "schemas" / "T14_OUTBOX_EVENT_SCHEMA.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = event_object(store)
        jsonschema.Draft202012Validator(schema).validate(event)
        validate_event(event)

        bad_key = clone_event(event)
        bad_key["idempotency_key"] = bad_key["idempotency_key"].replace(":000001", ":000002")
        rehash(bad_key)
        # The JSON Schema pattern still accepts this key; only the runtime
        # cross-field check rejects it.
        jsonschema.Draft202012Validator(schema).validate(bad_key)
        expect_error(lambda: validate_event(bad_key), "T14_IDEMPOTENCY_MISMATCH")

        bad_hash = clone_event(event)
        bad_hash["record_sha256"] = "0" * 64
        jsonschema.Draft202012Validator(schema).validate(bad_hash)
        expect_error(lambda: validate_event(bad_hash), "T14_RECORD_SHA256_MISMATCH")
        return {"schema_valid": 1, "runtime_rejections": ["T14_IDEMPOTENCY_MISMATCH", "T14_RECORD_SHA256_MISMATCH"]}


def b5_18_immutable_event_mutable_sync_state() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = event_object(store)
        canonical_before = canonical_event_bytes(event)
        adapter = FakeSupabase()
        SyncWorker(store, adapter).sync_once()
        event_after = event_object(store)
        assert canonical_event_bytes(event_after) == canonical_before
        state = store.get_sync_state()[0]
        assert state["status"] == "synced"
        assert state["attempts"] == 1
        return {"event_unchanged": True, "sync_status": state["status"]}


def b5_19_state_vocabulary_and_transitions() -> dict:
    assert RUN_STATUSES == {
        "reserved",
        "running",
        "completed",
        "failed",
        "aborted",
        "interrupted",
        "failed_before_start",
        "abandoned",
        "quarantined",
    }
    assert ATTEMPT_STATUSES == {
        "starting",
        "running",
        "completed",
        "failed",
        "aborted",
        "interrupted",
        "failed_before_start",
        "unknown",
        "suspected",
    }
    assert RUN_TERMINAL == {
        "completed",
        "failed",
        "aborted",
        "interrupted",
        "failed_before_start",
        "abandoned",
        "quarantined",
    }
    validate_transition("run", "reserved", "running")
    validate_transition("run", "running", "interrupted")
    validate_transition("run", "interrupted", "quarantined")
    expect_error(lambda: validate_transition("run", "completed", "running"), "INVALID_STATE_TRANSITION")
    expect_error(lambda: validate_transition("attempt", "completed", "running"), "INVALID_STATE_TRANSITION")
    return {"run_statuses": len(RUN_STATUSES), "attempt_statuses": len(ATTEMPT_STATUSES)}


def b5_20_late_attempt_started_does_not_overwrite_current() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        store.commit_reservation(reserved.run_uid, reserved.token)
        first = store.start_attempt(
            run_uid=reserved.run_uid,
            pid=os.getpid(),
            command_sha256="a" * 64,
            boot_id=BOOT_ID,
        )
        # Fixture: make attempt 1 terminal and start attempt 2.  The late start
        # event for attempt 1 must not become a second start or steal the
        # current-attempt pointer.
        conn = store._connect()
        try:
            conn.execute("UPDATE run_attempts SET status='failed' WHERE attempt_uid=?", (first.attempt_uid,))
            conn.execute(
                "UPDATE runs SET status='running', current_attempt_uid=NULL WHERE run_uid=?",
                (reserved.run_uid,),
            )
            conn.commit()
        finally:
            conn.close()
        second = store.start_attempt(
            run_uid=reserved.run_uid,
            pid=os.getpid(),
            command_sha256="b" * 64,
            boot_id=BOOT_ID,
        )
        late = store.build_event(
            run_uid=reserved.run_uid,
            attempt_uid=first.attempt_uid,
            event_type="attempt_started",
            event_sequence=2,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
            payload={
                "attempt_no": 1,
                "pid": os.getpid(),
                "boot_id": BOOT_ID,
                "process_start_ticks": 0,
                "command_sha256": "a" * 64,
            },
        )
        expect_error(lambda: store.append_event(late), "ATTEMPT_ALREADY_STARTED")

        events = store.get_event_objects()
        reserved_event = [event for event in events if event["event_type"] == "run_reserved"][0]
        first_event = [
            event
            for event in events
            if event["event_type"] == "attempt_started" and event["attempt_uid"] == first.attempt_uid
        ][0]
        second_event = [
            event
            for event in events
            if event["event_type"] == "attempt_started" and event["attempt_uid"] == second.attempt_uid
        ][0]
        adapter = FakeSupabase()
        adapter.ingest_event(reserved_event)
        adapter.ingest_event(second_event)
        adapter.ingest_event(first_event)
        assert adapter.runs[reserved.run_uid]["current_attempt_uid"] == second.attempt_uid
        assert adapter.run_attempts[first.attempt_uid]["late_event_count"] == 1

        duplicate_start = store.build_event(
            run_uid=reserved.run_uid,
            attempt_uid=second.attempt_uid,
            event_type="attempt_started",
            event_sequence=2,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
            payload={
                "attempt_no": 2,
                "pid": os.getpid(),
                "boot_id": BOOT_ID,
                "process_start_ticks": 0,
                "command_sha256": "b" * 64,
            },
        )
        adapter.ingest_event(duplicate_start)
        assert adapter.runs[reserved.run_uid]["current_attempt_uid"] == second.attempt_uid
        assert adapter.run_attempts[second.attempt_uid]["late_event_count"] == 1
        invalid_terminal = store.build_event(
            run_uid=reserved.run_uid,
            attempt_uid=second.attempt_uid,
            event_type="attempt_failed",
            event_sequence=3,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
            payload={
                "exit_code": None,
                "failure_code": "PROCESS_NOT_STARTED",
                "failure_message": "invalid terminal projection fixture",
                "duration_seconds": None,
                "evidence_relpath": "",
            },
        )
        adapter.ingest_event(invalid_terminal)
        # A running attempt cannot transition to failed_before_start.  The
        # invalid terminal event must be late-only and must not change the run.
        assert adapter.run_attempts[second.attempt_uid]["status"] == "running"
        assert adapter.runs[reserved.run_uid]["status"] == "running"
        assert adapter.run_attempts[second.attempt_uid]["late_event_count"] == 2
        return {
            "local_guard": "ATTEMPT_ALREADY_STARTED",
            "current_attempt": second.attempt_uid,
            "late_first": 1,
            "late_duplicate": 2,
        }


B5_TESTS = [
    ("B5-01", "same remote event_id different payload", b5_01_event_id_payload_conflict),
    ("B5-02", "same idempotency key different event ID", b5_02_idempotency_key_different_event_id),
    ("B5-03", "same scope/sequence different event_type", b5_03_scope_sequence_different_type),
    ("B5-04", "local_only remote send blocked", b5_04_local_only_not_sent),
    ("B5-05", "first record prev hash mismatch", b5_05_first_record_prev_mismatch),
    ("B5-06", "internal hash chain corruption replay blocked", b5_06_internal_chain_corruption_replay_blocked),
    ("B5-07", "normal reservation and recovery concurrent", b5_07_normal_reservation_recovery_guard),
    ("B5-08", "RUN_DIR created before process start", b5_08_run_dir_created_before_process),
    ("B5-09", "process started but attempt record failed", b5_09_process_started_attempt_record_failed_no_kill),
    ("B5-10", "interrupted and failed_before_start remote status", b5_10_interrupted_and_failed_before_start_remote),
    ("B5-11", "late old attempt event", b5_11_late_old_attempt_event),
    ("B5-12", "multi-host ownership conflict", b5_12_multi_host_ownership_conflict),
    ("B5-13", "retry not before due time", b5_13_retry_not_before_due),
    ("B5-14", "response loss then duplicate", b5_14_response_loss_duplicate),
    ("B5-15", "PID/start ticks unverifiable", b5_15_pid_or_ticks_unverifiable),
    ("B5-16", "scientific original protection", b5_16_scientific_original_protected),
    ("B5-17", "runtime validator and JSON Schema cross-check", b5_17_schema_runtime_cross_check),
    ("B5-18", "immutable event and mutable sync state", b5_18_immutable_event_mutable_sync_state),
    ("B5-19", "run/attempt status vocabulary and transitions", b5_19_state_vocabulary_and_transitions),
    (
        "B5-20",
        "late or duplicate attempt_started cannot overwrite current attempt",
        b5_20_late_attempt_started_does_not_overwrite_current,
    ),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=True)
    results = []
    passed = 0
    for test_id, title, fn in B5_TESTS:
        try:
            detail = fn()
            results.append({"id": test_id, "title": title, "pass": True, "detail": detail})
            passed += 1
            print(f"PASS {test_id} {title}")
        except Exception as exc:  # noqa: BLE001
            results.append(
                {
                    "id": test_id,
                    "title": title,
                    "pass": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                }
            )
            print(f"FAIL {test_id} {title}: {type(exc).__name__}: {exc}")
    report = {
        "overall_pass": passed == len(B5_TESTS),
        "group": "b5",
        "passed": passed,
        "total": len(B5_TESTS),
        "failed": len(B5_TESTS) - passed,
        "gate": passed == len(B5_TESTS),
        "tests": results,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("overall_pass", "passed", "total", "failed", "gate")}, indent=2))
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
