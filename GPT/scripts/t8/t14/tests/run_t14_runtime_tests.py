#!/usr/bin/env python3
"""T14 B3/B4 isolated runtime tests.

Run with the repository root as cwd and `PYTHONPATH=GPT/scripts/t8`:

    python3 GPT/scripts/t8/t14/tests/run_t14_runtime_tests.py \
        --scratch /tmp/t14-runtime --report GPT/evidence/T8_2026-12-13/T14_RUNTIME_RESULTS.json

The suite never starts SWIFT, never touches the operational Registry or
RUNS_ROOT, and never contacts Supabase.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import select
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from t14.events import (
    EventValidationError,
    canonical_event_bytes,
    compute_record_sha256,
    event_line_bytes,
    validate_event,
    validate_event_chain,
)
from t14.ids import (
    IdentityError,
    ensure_distinct_ids,
    is_uuid7,
    new_attempt_uid,
    new_event_id,
    new_run_uid,
    uuid7,
    uuid7_time_ms,
    validate_uuid7,
)
from t14.profile import HostProfile, HostProfileError, load_profile_fixture, validate_profile_dict
from t14.sqlite_store import SqliteRegistryOutbox, T14StoreError
from t14.sync import FakeSupabase, RemoteParentMissing, SyncWorker

REPO_ROOT = Path(__file__).resolve().parents[5]
TESTS_DIR = Path(__file__).resolve().parent
FAULT_CHILD = TESTS_DIR / "fault_child.py"
SAMPLE_JSONL = REPO_ROOT / "GPT" / "evidence" / "T8_2026-12-12" / "T14_SAMPLE_EVENTS.jsonl"


# --------------------------------------------------------------------- fixtures
def profile_dict(
    root: Path,
    *,
    os_kind: str = "windows-wsl2",
    schema_version: str = "1.0",
    host_id: str = "host-test-01",
    control: Path | None = None,
    runs: Path | None = None,
    registry: Path | None = None,
    outbox: Path | None = None,
    windows: bool = True,
) -> dict:
    control = Path(control or (root / "control"))
    runs = Path(runs or (control / "runs"))
    registry = Path(registry or (control / "registry" / "RUN_REGISTRY.json"))
    outbox = Path(outbox or (control / "outbox" / "events.jsonl"))
    data: dict[str, Any] = {
        "schema_version": schema_version,
        "host_id": host_id,
        "host_label": "Test Host",
        "role": "education",
        "os": os_kind,
        "wsl": {
            "distro": "Ubuntu",
            "control_root": str(control),
            "runs_root": str(runs),
            "registry_path": str(registry),
            "outbox_path": str(outbox),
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
    }
    if windows and os_kind == "windows-wsl2":
        data["windows"] = {
            "data_root": "D:\\SWIFT_DATA",
            "render_root": "D:\\SWIFT_DATA\\render",
            "final_video_root": "D:\\SWIFT_DATA\\final",
        }
    return data


def make_tree(root: Path, *, windows: bool = True, os_kind: str = "windows-wsl2") -> tuple[dict, HostProfile]:
    (root / "control" / "runs").mkdir(parents=True, exist_ok=True)
    (root / "control" / "registry").mkdir(parents=True, exist_ok=True)
    (root / "control" / "outbox").mkdir(parents=True, exist_ok=True)
    data = profile_dict(root, windows=windows, os_kind=os_kind)
    profile = load_profile_fixture(data, require_filesystem=True)
    return data, profile


def make_store(root: Path) -> tuple[SqliteRegistryOutbox, HostProfile]:
    _, profile = make_tree(root)
    store = SqliteRegistryOutbox(profile.sqlite_path)
    store.initialize()
    store.register_host(profile)
    return store, profile


def reserve(store: SqliteRegistryOutbox, profile: HostProfile, *, display: str = "swift0-impact-20261213-01"):
    return store.reserve_run(
        host_id=profile.host_id,
        display_run_id=display,
        stage="impact",
        body="combined",
        run_dir_relpath=display,
    )


def begin_attempt(store: SqliteRegistryOutbox, reserved, **kwargs):
    store.commit_reservation(reserved.run_uid, reserved.token)
    return store.start_attempt(run_uid=reserved.run_uid, **kwargs)


def event_object(store: SqliteRegistryOutbox, index: int = -1) -> dict:
    events = store.get_event_objects()
    return events[index]


def expect_error(fn: Callable[[], Any], code: str) -> Any:
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - tests assert stable codes
        actual = getattr(exc, "code", None)
        if actual != code:
            raise AssertionError(f"expected error code {code!r}, got {actual!r}: {exc}") from exc
        return exc
    raise AssertionError(f"expected {code!r}, but no exception was raised")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def wait_line(proc: subprocess.Popen, timeout: float = 10.0) -> str:
    assert proc.stdout is not None
    ready, _, _ = select.select([proc.stdout], [], [], timeout)
    if not ready:
        raise AssertionError("child did not produce a startup line")
    line = proc.stdout.readline()
    if not line:
        raise AssertionError("child exited before producing a startup line")
    return line.strip()


def run_child(
    db: Path,
    host_id: str,
    display: str,
    run_dir: str,
    mode: str,
    *,
    run_uid: str | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess:
    child_env = dict(os.environ)
    child_env["PYTHONPATH"] = str(REPO_ROOT / "GPT" / "scripts" / "t8")
    child_env["T14_FAULT_MODE"] = "kill"
    if env:
        child_env.update(env)
    cmd = [
        sys.executable,
        str(FAULT_CHILD),
        "--db",
        str(db),
        "--host-id",
        host_id,
        "--display",
        display,
        "--run-dir",
        run_dir,
        "--mode",
        mode,
    ]
    if run_uid:
        cmd.extend(["--run-uid", run_uid])
    return subprocess.run(cmd, cwd=str(REPO_ROOT), env=child_env, text=True, capture_output=True)


# ------------------------------------------------------------------------- B3
def b3_uuid7_format() -> dict:
    values = [uuid7() for _ in range(100)]
    assert all(is_uuid7(value) for value in values)
    assert all(value[14] == "7" for value in values)
    return {"generated": len(values), "sample": values[0]}


def b3_uuid7_unique_and_order() -> dict:
    values = [uuid7() for _ in range(1000)]
    assert len(set(values)) == len(values)
    times = [uuid7_time_ms(value) for value in values]
    assert times == sorted(times), "UUIDv7 time prefix must be non-decreasing"
    return {"unique": len(set(values)), "first_ms": times[0], "last_ms": times[-1]}


def b3_uuid7_rejects_non_v7() -> dict:
    v4 = "123e4567-e89b-42d3-a456-426614174000"
    ulid = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
    assert not is_uuid7(v4)
    assert not is_uuid7(ulid)
    expect_error(lambda: validate_uuid7(v4, label="run_uid"), "UUID7_REQUIRED")
    expect_error(lambda: validate_uuid7(ulid, label="run_uid"), "UUID7_REQUIRED")
    return {"rejected": ["uuid4", "ulid"]}


def b3_identity_separation() -> dict:
    run_uid = new_run_uid()
    attempt_uid = new_attempt_uid()
    event_id = new_event_id()
    assert run_uid != attempt_uid != event_id
    ensure_distinct_ids(run_uid=run_uid, attempt_uid=attempt_uid, event_id=event_id)
    expect_error(
        lambda: ensure_distinct_ids(run_uid=run_uid, attempt_uid=run_uid),
        "ID_REUSE",
    )
    return {"run_uid": run_uid, "attempt_uid": attempt_uid, "event_id": event_id}


def b3_profile_windows_valid() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _, profile = make_tree(root)
        assert profile.host_id == "host-test-01"
        assert profile.windows_value("data_root") == "D:\\SWIFT_DATA"
        assert profile.to_wsl_path("D:\\SWIFT_DATA") == "/mnt/d/SWIFT_DATA"
        bad_render = profile_dict(root)
        bad_render["windows"]["render_root"] = "E:\\OTHER\\render"
        expect_error(lambda: validate_profile_dict(bad_render), "PROFILE_WINDOWS_ROOT_OUTSIDE")
        bad_video = profile_dict(root)
        bad_video["windows"]["final_video_root"] = "D:\\SWIFT_DATA_OTHER\\final"
        expect_error(lambda: validate_profile_dict(bad_video), "PROFILE_WINDOWS_ROOT_OUTSIDE")
        return {
            "host_id": profile.host_id,
            "sqlite": str(profile.sqlite_path),
            "windows_root_escape_rejected": 2,
        }


def b3_profile_linux_without_windows() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "control" / "runs").mkdir(parents=True)
        (root / "control" / "registry").mkdir()
        (root / "control" / "outbox").mkdir()
        data = profile_dict(root, os_kind="linux", schema_version="1.1", windows=False)
        profile = load_profile_fixture(data, require_filesystem=True)
        assert profile.os_kind == "linux"
        assert profile.windows_value("data_root") is None
        return {"os": profile.os_kind, "schema": profile.schema_version}


def b3_profile_missing_field() -> dict:
    data = profile_dict(Path("/tmp/t14-missing"))
    data.pop("host_id")
    expect_error(lambda: validate_profile_dict(data), "PROFILE_FIELD_MISSING")
    return {"removed": "host_id"}


def b3_profile_path_traversal() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        control = root / "control"
        control.mkdir()
        data = profile_dict(root, control=control, runs=control / ".." / "runs")
        expect_error(lambda: validate_profile_dict(data), "PROFILE_PATH_TRAVERSAL")
        return {"runs_root": str(control / ".." / "runs")}


def b3_profile_symlink_component() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        real = root / "real"
        (real / "control" / "runs").mkdir(parents=True)
        (real / "control" / "registry").mkdir()
        (real / "control" / "outbox").mkdir()
        alias = root / "alias"
        alias.symlink_to(real, target_is_directory=True)
        data = profile_dict(root, control=alias / "control")
        expect_error(lambda: validate_profile_dict(data), "PROFILE_PATH_SYMLINK")
        return {"symlink": str(alias)}


def b3_profile_control_runs_separation() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "control").mkdir()
        data_equal = profile_dict(root, runs=root / "control")
        expect_error(lambda: validate_profile_dict(data_equal), "PROFILE_RUNS_ROOT_OUTSIDE_CONTROL")
        data_outside = profile_dict(root, runs=root / "outside")
        expect_error(lambda: validate_profile_dict(data_outside), "PROFILE_RUNS_ROOT_OUTSIDE_CONTROL")
        return {"rejected": ["equal", "outside"]}


def b3_profile_control_paths_outside_runs() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        control = root / "control"
        runs = control / "runs"
        runs.mkdir(parents=True)
        data = profile_dict(root, control=control, runs=runs, registry=runs / "RUN_REGISTRY.json")
        expect_error(lambda: validate_profile_dict(data), "PROFILE_CONTROL_PATH_IN_RUNS")
        return {"registry": str(runs / "RUN_REGISTRY.json")}


def b3_profile_protected_root_and_run_guard() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        protected = root / "science_original"
        (protected / "DemoImpactRun4").mkdir(parents=True)
        original = protected / "DemoImpactRun4" / "snapshot_0000.hdf5"
        original.write_bytes(b"protected")
        before = sha256_file(original)
        data = profile_dict(root, control=protected / "control")
        expect_error(
            lambda: validate_profile_dict(data, protected_roots=[protected]),
            "PROFILE_CONTROL_IN_PROTECTED",
        )
        assert sha256_file(original) == before
        (root / "control" / "runs").mkdir(parents=True)
        (root / "control" / "registry").mkdir()
        (root / "control" / "outbox").mkdir()
        _, profile = make_tree(root)
        existing = root / "control" / "runs" / "existing"
        existing.mkdir()
        expect_error(
            lambda: profile.assert_run_dir_new(existing, protected_roots=[protected]),
            "RUN_DIR_EXISTS",
        )
        link = root / "control" / "runs" / "link"
        link.symlink_to(existing, target_is_directory=True)
        expect_error(
            lambda: profile.assert_run_dir_new(link, protected_roots=[protected]),
            "RUN_DIR_SYMLINK",
        )
        return {"protected_sha_unchanged": before}


# ------------------------------------------------------------------------- B4
def b4_host_registration_idempotent() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        first = store.register_host(profile)
        second = store.register_host(profile)
        assert first["host_id"] == second["host_id"]
        changed = dict(profile.raw)
        changed["host_label"] = "Changed"
        changed_profile = validate_profile_dict(changed)
        expect_error(lambda: store.register_host(changed_profile), "HOST_PROFILE_CONFLICT")
        return {"host_id": first["host_id"]}


def b4_reservation_event_atomic() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        result = reserve(store, profile)
        expect_error(
            lambda: store.start_attempt(
                run_uid=result.run_uid,
                pid=os.getpid(),
                command_sha256="a" * 64,
            ),
            "RESERVATION_NOT_COMMITTED",
        )
        first_commit = store.commit_reservation(result.run_uid, result.token)
        second_commit = store.commit_reservation(result.run_uid, result.token)
        assert first_commit["status"] == "committed"
        assert second_commit["status"] == "committed"
        counts = store.counts()
        assert counts["runs"] == 1 and counts["events"] == 1 and counts["sync_pending"] == 1
        assert result.event["event_type"] == "run_reserved"
        assert result.event["event_sequence"] == 1
        return {**counts, "precommit_start_rejected": True, "commit_idempotent": True}


def b4_reservation_fail_closed() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        try:
            reserve(store, profile)
            store.reserve_run(
                host_id=profile.host_id,
                display_run_id="swift0-impact-20261213-02",
                stage="impact",
                body="combined",
                run_dir_relpath="swift0-impact-20261213-02",
                fault="before_commit_fsync",
            )
        except OSError:
            pass
        else:
            raise AssertionError("expected injected fsync failure")
        counts = store.counts()
        assert counts["runs"] == 1 and counts["events"] == 1
        return {"runs_before": 1, "runs_after_failure": counts["runs"]}


def b4_immutable_update() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = event_object(store)
        conn = store._connect()
        try:
            try:
                conn.execute("UPDATE outbox_events SET payload_json='{}' WHERE event_id=?", (event["event_id"],))
            except sqlite3.IntegrityError as exc:
                assert "IMMUTABLE" in str(exc)
            else:
                raise AssertionError("outbox update was not blocked")
        finally:
            conn.close()
        return {"event_id": event["event_id"]}


def b4_immutable_delete() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = event_object(store)
        conn = store._connect()
        try:
            try:
                conn.execute("DELETE FROM outbox_events WHERE event_id=?", (event["event_id"],))
            except sqlite3.IntegrityError as exc:
                assert "IMMUTABLE" in str(exc)
            else:
                raise AssertionError("outbox delete was not blocked")
        finally:
            conn.close()
        return {"event_id": event["event_id"]}


def b4_run_attempt_sequence_scopes() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        attempt = begin_attempt(store, reserved, pid=os.getpid(), command_sha256="a" * 64)
        heartbeat = store.record_heartbeat(
            run_uid=reserved.run_uid,
            attempt_uid=attempt.attempt_uid,
            heartbeat_seq=1,
            elapsed_seconds=1.5,
        )
        incident_id = store.open_incident(
            run_uid=reserved.run_uid,
            attempt_uid=None,
            severity="warning",
            code="TEST_RUN_LEVEL",
            message="run-level sequence test",
        )
        events = store.get_event_objects(run_uid=reserved.run_uid)
        by_type = {event["event_type"]: event for event in events if event["event_type"] != "incident_opened"}
        assert reserved.event["event_sequence"] == 1
        assert attempt.event["event_sequence"] == 1
        assert heartbeat["event_sequence"] == 2
        run_level_incident = [event for event in events if event["event_type"] == "incident_opened"][0]
        assert run_level_incident["event_sequence"] == 2
        keys = {event["idempotency_key"] for event in events}
        assert len(keys) == len(events)
        return {
            "run_reserved": 1,
            "attempt_started": 1,
            "attempt_heartbeat": 2,
            "run_level_incident": 2,
            "incident_id": incident_id,
        }


def b4_duplicate_event_id_same() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = event_object(store)
        result = store.append_event(event)
        assert result.status == "duplicate"
        assert store.counts()["events"] == 1
        return {"status": result.status}


def b4_event_id_conflict_quarantine() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        original = event_object(store)
        candidate = json.loads(json.dumps(original))
        candidate["payload"]["stage"] = "settle"
        candidate["record_sha256"] = compute_record_sha256(candidate)
        result = store.append_event(candidate)
        assert result.status == "conflict"
        assert result.error_code == "OUTBOX_EVENT_ID_CONFLICT"
        assert store.counts()["quarantine"] == 1
        return {"quarantine": result.quarantine_id}


def b4_idempotency_conflict_quarantine() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        original = event_object(store)
        candidate = json.loads(json.dumps(original))
        candidate["event_id"] = new_event_id()
        candidate["payload"]["stage"] = "settle"
        candidate["prev_record_sha256"] = original["record_sha256"]
        candidate["record_sha256"] = compute_record_sha256(candidate)
        result = store.append_event(candidate)
        assert result.status == "conflict"
        assert result.error_code == "IDEMPOTENCY_CONFLICT"
        return {"quarantine": result.quarantine_id}


def b4_sequence_conflict() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        attempt = begin_attempt(store, reserved, pid=os.getpid(), command_sha256="a" * 64)
        candidate = store.build_event(
            run_uid=reserved.run_uid,
            attempt_uid=attempt.attempt_uid,
            event_type="attempt_heartbeat",
            event_sequence=1,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
            payload={"heartbeat_seq": 1, "elapsed_seconds": 1.0},
        )
        result = store.append_event(candidate)
        assert result.status == "conflict"
        assert result.error_code == "EVENT_SEQUENCE_CONFLICT"
        return {"quarantine": result.quarantine_id}


def b4_hash_chain() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        attempt = begin_attempt(store, reserved, pid=os.getpid(), command_sha256="a" * 64)
        store.record_heartbeat(
            run_uid=reserved.run_uid,
            attempt_uid=attempt.attempt_uid,
            heartbeat_seq=1,
            elapsed_seconds=1.0,
        )
        events = store.get_event_objects()
        validate_event_chain(events)
        tampered = json.loads(json.dumps(events[1]))
        tampered["record_sha256"] = "0" * 64
        expect_error(lambda: validate_event(tampered), "T14_RECORD_SHA256_MISMATCH")
        return {"events": len(events)}


def b4_finite_json_reject() -> dict:
    expect_error(lambda: canonical_event_bytes({"x": float("nan")}), "EVENT_NONFINITE_NUMBER")
    expect_error(lambda: canonical_event_bytes({"x": float("inf")}), "EVENT_NONFINITE_NUMBER")
    return {"rejected": ["NaN", "Infinity"]}


def b4_payload_validation_reject() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        base = dict(
            run_uid=reserved.run_uid,
            attempt_uid=None,
            event_type="artifact_recorded",
            event_sequence=2,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
        )
        expect_error(
            lambda: store.build_event(
                **base,
                payload={
                    "artifact_id": new_event_id(),
                    "kind": "hdf5",
                    "relative_path": "/absolute/snapshot.hdf5",
                    "sha256": "a" * 64,
                    "size_bytes": 1,
                    "storage_tier": "wsl",
                },
            ),
            "EVENT_RELATIVE_PATH_INVALID",
        )
        expect_error(
            lambda: store.build_event(
                **base,
                payload={
                    "artifact_id": new_event_id(),
                    "kind": "hdf5",
                    "relative_path": "snapshots/snapshot_0000.hdf5",
                    "sha256": "bad",
                    "size_bytes": 1,
                    "storage_tier": "wsl",
                },
            ),
            "EVENT_SHA256_INVALID",
        )
        expect_error(
            lambda: store.build_event(
                **base,
                payload={
                    "artifact_id": new_event_id(),
                    "kind": "hdf5",
                    "relative_path": "snapshots/snapshot_0000.hdf5",
                    "sha256": "a" * 64,
                    "size_bytes": -1,
                    "storage_tier": "wsl",
                },
            ),
            "EVENT_FIELD_INVALID",
        )
        wrong_scope = store.build_event(
            **{**base, "host_id": "host-other-01"},
            payload={
                "artifact_id": new_event_id(),
                "kind": "hdf5",
                "relative_path": "snapshots/snapshot_0000.hdf5",
                "sha256": "a" * 64,
                "size_bytes": 1,
                "storage_tier": "wsl",
            },
        )
        expect_error(lambda: store.append_event(wrong_scope), "EVENT_HOST_MISMATCH")
        return {"rejected": ["absolute_path", "bad_sha", "negative_size", "host_scope"]}


def b4_sync_state_reconstruct() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        conn = store._connect()
        try:
            conn.execute("DELETE FROM sync_state")
        finally:
            conn.close()
        result = store.reconstruct_sync_state()
        assert result["added_pending"] == 1
        assert store.counts()["sync_pending"] == 1
        return result


def b4_replay_parent_child() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        attempt = begin_attempt(store, reserved, pid=os.getpid(), command_sha256="a" * 64)
        events = store.get_event_objects()
        adapter = FakeSupabase()
        attempt_event = [event for event in events if event["event_type"] == "attempt_started"][0]
        try:
            adapter.ingest_event(attempt_event)
        except RemoteParentMissing:
            pass
        else:
            raise AssertionError("attempt_started was accepted before run_reserved")
        worker = SyncWorker(store, adapter)
        result = worker.sync_once()
        assert result["synced"] == 2
        assert result["remote"]["runs"] == 1
        assert result["remote"]["run_attempts"] == 1
        return result


def b4_live_pid_no_auto_kill() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        child_env = dict(os.environ)
        child_env["PYTHONPATH"] = str(REPO_ROOT / "GPT" / "scripts" / "t8")
        cmd = [
            sys.executable,
            str(FAULT_CHILD),
            "--db",
            str(profile.sqlite_path),
            "--host-id",
            profile.host_id,
            "--display",
            "swift0-impact-20261213-live",
            "--run-dir",
            "swift0-impact-20261213-live",
            "--mode",
            "live_attempt",
        ]
        proc = subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            env=child_env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            startup = json.loads(wait_line(proc))
            actions = store.recover_after_crash()["actions"]
            assert any(action["code"] == "LIVE_PROCESS_NOT_KILLED" for action in actions)
            assert proc.poll() is None
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        actions = store.recover_after_crash()["actions"]
        assert any(action["code"] == "RUN_INTERRUPTED" for action in actions)
        return {"startup": startup, "sealed_after_terminate": True}


def b4_before_start_vs_interrupted() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        before = run_child(
            profile.sqlite_path,
            profile.host_id,
            "swift0-impact-20261213-before",
            "swift0-impact-20261213-before",
            "commit_mkdir",
        )
        assert before.returncode == 137
        actions_before = store.recover_after_crash()["actions"]
        assert any(action["code"] == "PROCESS_NOT_STARTED" for action in actions_before)
        with tempfile.TemporaryDirectory() as tmp2:
            root2 = Path(tmp2)
            store2, profile2 = make_store(root2)
            started = run_child(
                profile2.sqlite_path,
                profile2.host_id,
                "swift0-impact-20261213-started",
                "swift0-impact-20261213-started",
                "start_attempt",
            )
            assert started.returncode == 137
            actions_started = store2.recover_after_crash()["actions"]
            assert any(action["code"] == "RUN_INTERRUPTED" for action in actions_started)
        return {"before_start": actions_before, "interrupted": actions_started}


def b4_runtime_failure_diagnostics() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        reserved = reserve(store, profile)
        attempt = begin_attempt(store, reserved, pid=os.getpid(), command_sha256="a" * 64)

        def fail(**kwargs):
            raise RuntimeError("simulated DB failure")

        store.open_incident = fail  # type: ignore[assignment]
        result = store.record_runtime_failure(
            run_uid=reserved.run_uid,
            attempt_uid=attempt.attempt_uid,
            code="OUTBOX_APPEND_FAILED",
            message="simulated append failure",
            diagnostics_dir=root / "diagnostics",
        )
        assert result["recorded"] is False
        assert result["auto_kill"] is False and result["auto_restart"] is False
        assert Path(result["diagnostics_path"]).is_file()
        assert attempt.attempt_uid in json.loads(Path(result["diagnostics_path"]).read_text())["attempt_uid"]
        return result


def b4_backup_restore_integrity() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        reserved = reserve(store, profile)
        attempt = begin_attempt(store, reserved, pid=os.getpid(), command_sha256="a" * 64)
        store.complete_attempt(
            run_uid=reserved.run_uid,
            attempt_uid=attempt.attempt_uid,
            exit_code=0,
            duration_seconds=1.0,
            snapshot_count=1,
            manifest_sha256="b" * 64,
            sha256sums_sha256="c" * 64,
        )
        assert store.integrity_check() == "ok"
        backup = store.backup_to(root / "backup.sqlite3")
        assert backup["integrity_check"] == "ok"
        restored = SqliteRegistryOutbox.restore_from(root / "backup.sqlite3", root / "restored.sqlite3")
        assert restored.integrity_check() == "ok"
        assert restored.counts() == store.counts()
        return {"backup": backup, "restored": restored.counts()}


def b4_legacy_jsonl_preserved() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, _ = make_store(root)
        source = root / "legacy_events.jsonl"
        if SAMPLE_JSONL.exists():
            source.write_bytes(SAMPLE_JSONL.read_bytes())
        else:
            source.write_bytes(b'{"legacy":true}\n')
        before = sha256_file(source)
        imported = store.import_legacy_jsonl(source)
        exported = store.export_legacy_jsonl(source)
        assert sha256_bytes(exported) == before
        assert imported["sha256"] == before
        again = store.import_legacy_jsonl(source)
        assert again["sha256"] == before
        changed = bytearray(source.read_bytes())
        changed[0] ^= 1
        source.write_bytes(bytes(changed))
        expect_error(lambda: store.import_legacy_jsonl(source), "LEGACY_JSONL_CONFLICT")
        return {"sha256": before, "lines": imported["lines"], "conflict_rejected": True}


def b4_legacy_registry_compatible() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, _ = make_store(root)
        legacy = {
            "schema_version": "1.0",
            "revision": 0,
            "updated_utc": "2026-12-13T00:00:00Z",
            "last_known_good_sha256": None,
            "runs": [
                {
                    "run_id": "swift0-impact-20261213-01",
                    "aliases": [],
                    "stage": "impact",
                    "body": "combined",
                    "legacy_dir": None,
                    "current_dir_content": None,
                    "run_dir": None,
                    "execution_status": "planned",
                    "data_status": "unknown",
                    "scientific_verdict": "unverified",
                    "manifest_scope": "planned_reservation",
                    "manifest_path": "/tmp/planned.json",
                    "manifest_sha256": None,
                    "sha256sums_path": None,
                    "primary_yaml": None,
                    "created_utc": "2026-12-13T00:00:00Z",
                    "status_history": [
                        {
                            "utc": "2026-12-13T00:00:00Z",
                            "status": "planned",
                            "by": "test",
                            "reason": "legacy fixture",
                        }
                    ],
                }
            ],
        }
        source = root / "legacy_registry.json"
        source.write_bytes((json.dumps(legacy, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode())
        before = sha256_file(source)
        imported = store.import_legacy_registry(source)
        exported = store.export_registry_json(legacy_compatible=True)
        assert sha256_bytes(exported) == before
        assert imported["sha256"] == before
        again = store.import_legacy_registry(source)
        assert again["sha256"] == before
        source.write_bytes(source.read_bytes() + b"\n")
        expect_error(lambda: store.import_legacy_registry(source), "LEGACY_REGISTRY_CONFLICT")
        return {"sha256": before, "runs": imported["runs"], "conflict_rejected": True}


def b4_export_jsonl_canonical() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        event = event_object(store)
        exported = store.export_jsonl()
        expected = event_line_bytes(event)
        assert exported == expected
        return {"bytes": len(exported), "sha256": sha256_bytes(exported)}


def b4_clock_regression() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        event = store.build_event(
            run_uid=reserved.run_uid,
            attempt_uid=None,
            event_type="incident_opened",
            event_sequence=2,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
            payload={
                "incident_id": new_event_id(),
                "severity": "warning",
                "code": "CLOCK_REGRESSION_TEST",
                "message": "occurred_utc is deliberately earlier",
                "evidence_relpath": "",
            },
            occurred_utc="2020-01-01T00:00:00Z",
        )
        result = store.append_event(event)
        assert result.status == "inserted"
        events = store.get_event_objects()
        assert events[0]["event_sequence"] == 1
        assert events[1]["event_sequence"] == 2
        assert events[1]["occurred_utc"] == "2020-01-01T00:00:00Z"
        return {"sequence_order": [events[0]["event_sequence"], events[1]["event_sequence"]]}


def b4_no_durable_before_commit() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        try:
            store.reserve_run(
                host_id=profile.host_id,
                display_run_id="swift0-impact-20261213-02",
                stage="impact",
                body="combined",
                run_dir_relpath="swift0-impact-20261213-02",
                fault="before_commit_fsync",
            )
        except OSError:
            pass
        else:
            raise AssertionError("expected injected commit failure")
        assert store.counts()["runs"] == 0
        assert store.counts()["events"] == 0
        return {"runs": 0, "events": 0}


def b4_idempotency_key_separation() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        attempt = begin_attempt(store, reserved, pid=os.getpid(), command_sha256="a" * 64)
        events = store.get_event_objects(run_uid=reserved.run_uid)
        run_event = [event for event in events if event["event_type"] == "run_reserved"][0]
        attempt_event = [event for event in events if event["event_type"] == "attempt_started"][0]
        assert run_event["attempt_uid"] is None
        assert attempt_event["attempt_uid"] == attempt.attempt_uid
        assert run_event["idempotency_key"] == (
            f"v1:{reserved.run_uid}:none:run_reserved:000001"
        )
        assert attempt_event["idempotency_key"] == (
            f"v1:{reserved.run_uid}:{attempt.attempt_uid}:attempt_started:000001"
        )
        assert run_event["idempotency_key"] != attempt_event["idempotency_key"]
        return {
            "run_key": run_event["idempotency_key"],
            "attempt_key": attempt_event["idempotency_key"],
        }


# ---------------------------------------------------------------------- faults
def f01_before_transaction_sigkill() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        result = run_child(
            profile.sqlite_path,
            profile.host_id,
            "swift0-impact-20261213-f01",
            "swift0-impact-20261213-f01",
            "before_transaction",
        )
        assert result.returncode == -9, result.stderr
        assert store.counts()["runs"] == 0
        return {"returncode": result.returncode, "runs": 0}


def f02_after_run_insert_sigkill() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        result = run_child(
            profile.sqlite_path,
            profile.host_id,
            "swift0-impact-20261213-f02",
            "swift0-impact-20261213-f02",
            "after_run_insert",
        )
        assert result.returncode == -9, result.stderr
        assert store.counts()["runs"] == 0
        assert store.counts()["events"] == 0
        return {"returncode": result.returncode}


def f03_after_event_insert_sigkill() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        result = run_child(
            profile.sqlite_path,
            profile.host_id,
            "swift0-impact-20261213-f03",
            "swift0-impact-20261213-f03",
            "after_event_insert",
        )
        assert result.returncode == -9, result.stderr
        assert store.counts()["runs"] == 0
        assert store.counts()["events"] == 0
        return {"returncode": result.returncode}


def f04_after_commit_before_run_dir() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        result = run_child(
            profile.sqlite_path,
            profile.host_id,
            "swift0-impact-20261213-f04",
            "swift0-impact-20261213-f04",
            "after_commit",
        )
        assert result.returncode == 137
        counts = store.counts()
        assert counts["runs"] == 1 and counts["events"] == 1
        actions = store.recover_after_crash()["actions"]
        assert any(action["code"] == "RESERVATION_NOT_COMMITTED" for action in actions)
        return {"returncode": result.returncode, "actions": actions}


def f05_run_dir_before_process_start() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        result = run_child(
            profile.sqlite_path,
            profile.host_id,
            "swift0-impact-20261213-f05",
            "swift0-impact-20261213-f05",
            "commit_mkdir",
        )
        assert result.returncode == 137
        assert (root / "control" / "runs" / "swift0-impact-20261213-f05").is_dir()
        actions = store.recover_after_crash()["actions"]
        assert any(action["code"] == "PROCESS_NOT_STARTED" for action in actions)
        return {"returncode": result.returncode, "actions": actions}


def f06_disk_full_fsync_failure() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        result = run_child(
            profile.sqlite_path,
            profile.host_id,
            "swift0-impact-20261213-f06",
            "swift0-impact-20261213-f06",
            "fsync_failure",
        )
        assert result.returncode == 42, result.stderr
        assert store.counts()["runs"] == 0
        return {"returncode": result.returncode, "runs": 0}


def f07_multi_writer_concurrent_reservation() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        child_env = dict(os.environ)
        child_env["PYTHONPATH"] = str(REPO_ROOT / "GPT" / "scripts" / "t8")
        procs = []
        for index in range(4):
            cmd = [
                sys.executable,
                str(FAULT_CHILD),
                "--db",
                str(profile.sqlite_path),
                "--host-id",
                profile.host_id,
                "--display",
                "swift0-impact-20261213-shared",
                "--run-dir",
                "swift0-impact-20261213-shared",
                "--mode",
                "reserve",
                "--run-uid",
                new_run_uid(),
            ]
            procs.append(
                subprocess.Popen(
                    cmd,
                    cwd=str(REPO_ROOT),
                    env=child_env,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            )
        outputs = []
        for proc in procs:
            out, err = proc.communicate(timeout=30)
            outputs.append({"returncode": proc.returncode, "stdout": out.strip(), "stderr": err.strip()})
        successes = [item for item in outputs if item["returncode"] == 0]
        conflicts = [item for item in outputs if item["returncode"] == 2]
        assert len(successes) == 1, outputs
        assert len(conflicts) == 3, outputs
        assert store.counts()["runs"] == 1
        return {"successes": len(successes), "conflicts": len(conflicts), "outputs": outputs}


def f08_uid_idempotency_collision() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        first = reserve(store, profile)
        duplicate = store.reserve_run(
            host_id=profile.host_id,
            display_run_id=first.run["display_run_id"],
            stage="impact",
            body="combined",
            run_dir_relpath=first.run["run_dir_relpath"],
            run_uid=first.run_uid,
        )
        assert duplicate.duplicate is True
        expect_error(
            lambda: store.reserve_run(
                host_id=profile.host_id,
                display_run_id="swift0-impact-20261213-other",
                stage="settle",
                body="combined",
                run_dir_relpath="swift0-impact-20261213-other",
                run_uid=first.run_uid,
            ),
            "RUN_UID_CONFLICT",
        )
        original = event_object(store)
        candidate = json.loads(json.dumps(original))
        candidate["payload"]["stage"] = "settle"
        candidate["record_sha256"] = compute_record_sha256(candidate)
        result = store.append_event(candidate)
        assert result.status == "conflict"
        return {"duplicate": duplicate.duplicate, "event_conflict": result.error_code}


def f09_sync_duplicate_send() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        adapter = FakeSupabase()
        event = event_object(store)
        first = adapter.ingest_event(event)
        second = adapter.ingest_event(event)
        assert first["event_id"] == second["event_id"]
        assert adapter.snapshot()["run_events"] == 1
        worker = SyncWorker(store, adapter)
        result = worker.sync_once()
        assert result["synced"] == 1
        assert adapter.snapshot()["run_events"] == 1
        return {"remote_events": 1, "sync": result}


def f10_network_failure_reconnect() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        adapter = FakeSupabase(available=False)
        worker = SyncWorker(store, adapter)
        failed = worker.sync_once()
        assert failed["retries"] == 1
        assert store.counts()["sync_pending"] == 1
        adapter.available = True
        recovered = worker.sync_once()
        assert recovered["synced"] == 1
        assert store.counts()["sync_pending"] == 0
        return {"failed": failed, "recovered": recovered}


def f11_wal_recovery_backup_restore() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        reserved = reserve(store, profile)
        attempt = begin_attempt(store, reserved, pid=os.getpid(), command_sha256="a" * 64)
        store.complete_attempt(
            run_uid=reserved.run_uid,
            attempt_uid=attempt.attempt_uid,
            exit_code=0,
            duration_seconds=2.0,
            snapshot_count=2,
            manifest_sha256="b" * 64,
            sha256sums_sha256="c" * 64,
        )
        backup = store.backup_to(root / "wal_backup.sqlite3")
        assert backup["integrity_check"] == "ok"
        restored = SqliteRegistryOutbox.restore_from(root / "wal_backup.sqlite3", root / "wal_restored.sqlite3")
        assert restored.counts() == store.counts()
        assert restored.export_jsonl() == store.export_jsonl()
        return {"backup": backup, "counts": restored.counts()}


def f12_host_profile_path_escape() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "control").mkdir()
        data = profile_dict(root, runs=root / "outside")
        expect_error(lambda: validate_profile_dict(data), "PROFILE_RUNS_ROOT_OUTSIDE_CONTROL")
        data2 = profile_dict(root, runs=root / "control" / ".." / "escape")
        expect_error(lambda: validate_profile_dict(data2), "PROFILE_PATH_TRAVERSAL")
        return {"rejected": ["outside", "traversal"]}


def f13_existing_science_original_protection() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        protected = root / "T4-2_DemoImpactRun4"
        protected.mkdir()
        original = protected / "snapshot_0000.hdf5"
        original.write_bytes(b"science-original")
        before = sha256_file(original)
        data = profile_dict(root, control=protected / "control")
        expect_error(
            lambda: validate_profile_dict(data, protected_roots=[protected]),
            "PROFILE_CONTROL_IN_PROTECTED",
        )
        assert sha256_file(original) == before
        return {"sha256_unchanged": before}


def f14_system_clock_regression() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserved = reserve(store, profile)
        event = store.build_event(
            run_uid=reserved.run_uid,
            attempt_uid=None,
            event_type="incident_opened",
            event_sequence=2,
            host_id=profile.host_id,
            display_run_id=reserved.run["display_run_id"],
            payload={
                "incident_id": new_event_id(),
                "severity": "warning",
                "code": "CLOCK_REGRESSION",
                "message": "clock moved backwards",
                "evidence_relpath": "",
            },
            occurred_utc="2019-01-01T00:00:00Z",
        )
        assert store.append_event(event).status == "inserted"
        events = store.get_event_objects()
        assert events[0]["event_sequence"] == 1
        assert events[1]["event_sequence"] == 2
        return {"sequence": [events[0]["event_sequence"], events[1]["event_sequence"]]}


def f15_remote_success_response_loss() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        reserve(store, profile)
        adapter = FakeSupabase(lose_next_response=True)
        worker = SyncWorker(store, adapter)
        lost = worker.sync_once()
        assert lost["retries"] == 1
        assert adapter.snapshot()["run_events"] == 1
        assert store.counts()["sync_pending"] == 1
        retried = worker.sync_once()
        assert retried["synced"] == 1
        assert adapter.snapshot()["run_events"] == 1
        return {"lost": lost, "retried": retried}


B3_TESTS = [
    ("B3-01", "UUIDv7 format", b3_uuid7_format),
    ("B3-02", "UUIDv7 uniqueness/time order", b3_uuid7_unique_and_order),
    ("B3-03", "UUIDv4/ULID rejection", b3_uuid7_rejects_non_v7),
    ("B3-04", "run/attempt/event/display separation", b3_identity_separation),
    ("B3-05", "Windows-WSL Host Profile", b3_profile_windows_valid),
    ("B3-06", "Linux Host Profile without Windows block", b3_profile_linux_without_windows),
    ("B3-07", "missing profile field", b3_profile_missing_field),
    ("B3-08", "profile path traversal", b3_profile_path_traversal),
    ("B3-09", "profile symlink component", b3_profile_symlink_component),
    ("B3-10", "control_root/RUNS_ROOT separation", b3_profile_control_runs_separation),
    ("B3-11", "registry/outbox outside RUNS_ROOT", b3_profile_control_paths_outside_runs),
    ("B3-12", "protected science root and RUN_DIR guard", b3_profile_protected_root_and_run_guard),
]

B4_TESTS = [
    ("B4-01", "host registration idempotent/conflict", b4_host_registration_idempotent),
    ("B4-02", "reservation and first event atomic", b4_reservation_event_atomic),
    ("B4-03", "reservation storage failure fail-closed", b4_reservation_fail_closed),
    ("B4-04", "event UPDATE blocked", b4_immutable_update),
    ("B4-05", "event DELETE blocked", b4_immutable_delete),
    ("B4-06", "run/attempt sequence scopes", b4_run_attempt_sequence_scopes),
    ("B4-07", "same event_id/same canonical payload duplicate", b4_duplicate_event_id_same),
    ("B4-08", "same event_id/different payload quarantine", b4_event_id_conflict_quarantine),
    ("B4-09", "idempotency conflict quarantine", b4_idempotency_conflict_quarantine),
    ("B4-10", "same scope+sequence different event_type rejection", b4_sequence_conflict),
    ("B4-11", "canonical bytes/hash chain", b4_hash_chain),
    ("B4-12", "non-finite JSON rejection", b4_finite_json_reject),
    ("B4-13", "payload path/SHA/range rejection", b4_payload_validation_reject),
    ("B4-14", "sync state reconstruction", b4_sync_state_reconstruct),
    ("B4-15", "replay parent-child ordering", b4_replay_parent_child),
    ("B4-16", "live PID left alone (no auto kill)", b4_live_pid_no_auto_kill),
    ("B4-17", "before-start vs interrupted distinction", b4_before_start_vs_interrupted),
    ("B4-18", "runtime storage failure diagnostics", b4_runtime_failure_diagnostics),
    ("B4-19", "backup/restore/integrity_check", b4_backup_restore_integrity),
    ("B4-20", "legacy JSONL bytes/SHA preservation", b4_legacy_jsonl_preserved),
    ("B4-21", "legacy JSON Registry compatibility", b4_legacy_registry_compatible),
    ("B4-22", "canonical JSONL export", b4_export_jsonl_canonical),
    ("B4-23", "clock regression does not reorder sequence", b4_clock_regression),
    ("B4-24", "no durable state before commit", b4_no_durable_before_commit),
    ("B4-25", "run-level and attempt-level idempotency keys", b4_idempotency_key_separation),
]

FAULT_TESTS = [
    ("F01", "SIGKILL before transaction", f01_before_transaction_sigkill),
    ("F02", "SIGKILL after Registry insert before event insert", f02_after_run_insert_sigkill),
    ("F03", "SIGKILL after event insert before commit", f03_after_event_insert_sigkill),
    ("F04", "SIGKILL after commit before RUN_DIR", f04_after_commit_before_run_dir),
    ("F05", "SIGKILL after RUN_DIR before process start", f05_run_dir_before_process_start),
    ("F06", "disk full/fsync failure", f06_disk_full_fsync_failure),
    ("F07", "multi-writer concurrent reservation", f07_multi_writer_concurrent_reservation),
    ("F08", "UID/idempotency collision", f08_uid_idempotency_collision),
    ("F09", "sync worker duplicate send", f09_sync_duplicate_send),
    ("F10", "network failure/reconnect", f10_network_failure_reconnect),
    ("F11", "WAL recovery/backup restore", f11_wal_recovery_backup_restore),
    ("F12", "Host Profile path escape", f12_host_profile_path_escape),
    ("F13", "existing science original protection", f13_existing_science_original_protection),
    ("F14", "system clock regression", f14_system_clock_regression),
    ("F15", "remote DB success + response loss", f15_remote_success_response_loss),
]


def run_group(group: str, tests: list[tuple[str, str, Callable[[], dict]]]) -> list[dict]:
    results = []
    for test_id, name, fn in tests:
        started = time.monotonic()
        try:
            details = fn()
            results.append(
                {
                    "id": test_id,
                    "name": name,
                    "status": "PASS",
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "details": details,
                }
            )
        except Exception as exc:  # noqa: BLE001 - evidence records failures
            results.append(
                {
                    "id": test_id,
                    "name": name,
                    "status": "FAIL",
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                }
            )
    return results


def summarize(group: str, results: list[dict]) -> dict:
    passed = sum(1 for result in results if result["status"] == "PASS")
    return {
        "group": group,
        "passed": passed,
        "total": len(results),
        "failed": len(results) - passed,
        "gate": passed == len(results),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, help="optional scratch directory")
    parser.add_argument("--report", type=Path, help="optional JSON report path")
    parser.add_argument("--only", choices=["b3", "b4", "fault"], help="run one group")
    args = parser.parse_args()

    scratch = (args.scratch or Path(tempfile.mkdtemp(prefix="t14-runtime-"))).resolve()
    scratch.mkdir(parents=True, exist_ok=True)

    groups: list[tuple[str, list[tuple[str, str, Callable[[], dict]]]]] = [
        ("b3", B3_TESTS),
        ("b4", B4_TESTS),
        ("fault", FAULT_TESTS),
    ]
    if args.only:
        groups = [group for group in groups if group[0] == args.only]

    all_results: dict[str, list[dict]] = {}
    summaries = []
    for group_name, tests in groups:
        results = run_group(group_name, tests)
        all_results[group_name] = results
        summaries.append(summarize(group_name, results))

    report = {
        "schema_version": "1.0",
        "suite": "t14-b3-b4-runtime-prototype",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repo_root": str(REPO_ROOT),
        "scratch": str(scratch),
        "python": sys.version,
        "groups": all_results,
        "summaries": summaries,
        "overall_pass": all(summary["gate"] for summary in summaries),
        "counts": {
            summary["group"]: {
                "passed": summary["passed"],
                "total": summary["total"],
                "failed": summary["failed"],
            }
            for summary in summaries
        },
    }
    report_path = args.report
    if report_path is None:
        report_path = scratch / "T14_RUNTIME_RESULTS.json"
    report_path = Path(report_path).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "overall_pass": report["overall_pass"],
                "summaries": summaries,
                "report": str(report_path),
                "scratch": str(scratch),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
