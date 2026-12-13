#!/usr/bin/env python3
"""T14 B7 launch-ambiguity acceptance tests.

No SWIFT binary is invoked.  Every run directory is temporary.  The tests
distinguish three crash mechanisms:

* injected Python exception (``RunnerFault``),
* real SIGKILL of a runner subprocess,
* normal process exit.

The historical B5-09 fixture intentionally does not record a launch intent and
therefore still expects ``failed_before_start``.  B7 tests cover the new
durable-intent boundary separately.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from t14.ids import uuid7
from t14.profile import HostProfile, load_profile_fixture
from t14.runner import (
    FakeProcessLauncher,
    PreparedRun,
    Runner,
    RunnerFault,
    RunningRun,
    _create_gate_once,
    terminate_verified_process,
)
from t14.sqlite_store import SqliteRegistryOutbox, _process_start_ticks
from t14.sync import FakeSupabase, SyncWorker

REPO_ROOT = Path(__file__).resolve().parents[5]


def profile_dict(root: Path) -> dict:
    control = root / "control"
    return {
        "schema_version": "1.0",
        "host_id": "host-b7-01",
        "host_label": "B7 Test Host",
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


def crash_hook(point: str) -> None:
    raise RunnerFault(f"injected crash at {point}")


def expect_fault(fn: Callable[[], Any], point: str) -> RunnerFault:
    try:
        fn()
    except RunnerFault as exc:
        assert point in str(exc), f"expected fault {point!r}, got {exc}"
        return exc
    raise AssertionError(f"expected RunnerFault at {point!r}")


def recovery_runner(store: SqliteRegistryOutbox, profile: HostProfile) -> Runner:
    return Runner(
        store,
        profile,
        owner_pid=999999,
        owner_process_start_ticks=0,
        lease_seconds=0,
    )


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record_intent(store: SqliteRegistryOutbox, prepared: PreparedRun) -> str:
    attempt = next(
        row for row in store.get_attempts() if row["attempt_uid"] == prepared.attempt_uid
    )
    nonce = uuid7()
    intent = {
        "schema_version": "1.0",
        "run_uid": prepared.run_uid,
        "attempt_uid": prepared.attempt_uid,
        "attempt_no": prepared.attempt_no,
        "launch_nonce": nonce,
        "command_sha256": attempt["command_sha256"],
        "recorded_utc": "2026-12-13T00:00:00Z",
        "launcher": "b7_fixture",
    }
    data = json.dumps(intent, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    (prepared.run_dir / "LAUNCH_INTENT.json").write_bytes(data)
    store.record_launch_intent(
        run_uid=prepared.run_uid,
        attempt_uid=prepared.attempt_uid,
        token=prepared.token,
        command_sha256=attempt["command_sha256"],
        launch_intent_sha256=hashlib.sha256(data).hexdigest(),
        launch_nonce=nonce,
    )
    return nonce


class PlainLiveLauncher(FakeProcessLauncher):
    """Starts a live child without the registration/gate handshake."""

    def launch(self, **kwargs: Any):
        return super().launch()


class FailBeforeProcessLauncher(FakeProcessLauncher):
    """Fails after durable intent but before Popen creates a child."""

    def launch(self, **kwargs: Any):
        raise RunnerFault("injected failure before process creation")


# ------------------------------------------------------------------ B7 cases
def b7_01_crash_before_launch_intent() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "after_prepare" else None,
        )
        try:
            expect_fault(lambda: runner.prepare_run(display_run_id="b7-before-intent"), "after_prepare")
            run_dir = profile.runs_root / "b7-before-intent"
            assert not (run_dir / "LAUNCH_INTENT.json").exists()
            recovery = recovery_runner(store, profile).recover()
            assert store.get_runs()[0]["status"] == "failed_before_start"
            assert store.get_attempts()[0]["status"] == "failed_before_start"
            assert any(a["action"] == "sealed_before_start" for a in recovery["recovery"]["actions"])
            return {
                "run": "failed_before_start",
                "intent": False,
                "action": "sealed_before_start",
            }
        finally:
            runner.close()


def b7_02_crash_after_intent_before_process() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FailBeforeProcessLauncher(),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "after_launch_intent" else None,
        )
        try:
            prepared = runner.prepare_run(display_run_id="b7-after-intent")
            expect_fault(lambda: runner.launch_prepared(prepared), "after_launch_intent")
            assert (prepared.run_dir / "LAUNCH_INTENT.json").is_file()
            assert not (prepared.run_dir / "PROCESS_STARTING.json").exists()
            assert not (prepared.run_dir / "PROCESS_REGISTRATION.json").exists()
            recovery = recovery_runner(store, profile).recover()
            run = store.get_runs()[0]
            attempt = store.get_attempts()[0]
            assert run["status"] == "quarantined", run
            assert attempt["status"] == "unknown", attempt
            assert attempt["failure_code"] == "PROCESS_LAUNCH_AMBIGUOUS"
            assert any(
                a["action"] == "quarantined_launch_ambiguous"
                for a in recovery["recovery"]["actions"]
            )
            assert not (prepared.run_dir / "PROCESS_STARTING.json").exists()
            return {
                "run": "quarantined",
                "attempt": "unknown",
                "code": attempt["failure_code"],
                "intent_preserved": True,
            }
        finally:
            runner.close()


def b7_03_crash_after_process_create_before_evidence() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=PlainLiveLauncher(),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "after_process_create" else None,
        )
        handle = None
        try:
            prepared = runner.prepare_run(display_run_id="b7-after-create")
            expect_fault(lambda: runner.launch_prepared(prepared), "after_process_create")
            handle = runner.handles[prepared.run_uid]
            assert handle.is_alive()
            assert not (prepared.run_dir / "PROCESS_STARTING.json").exists()
            assert not (prepared.run_dir / "PROCESS_REGISTRATION.json").exists()
            recovery = recovery_runner(store, profile).recover()
            assert store.get_runs()[0]["status"] == "quarantined"
            assert store.get_attempts()[0]["status"] == "unknown"
            assert handle.is_alive(), "recovery must never kill a live unregistered process"
            assert any(
                a["action"] == "quarantined_launch_ambiguous"
                for a in recovery["recovery"]["actions"]
            )
            return {
                "run": "quarantined",
                "attempt": "unknown",
                "child_alive": True,
                "auto_kill": recovery["auto_kill"],
            }
        finally:
            if handle is not None:
                handle.terminate()
            runner.close()


def b7_04_handshake_registration_before_evidence_adopts_live() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FakeProcessLauncher(sleep_seconds=30),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "after_process_create" else None,
        )
        handle = None
        try:
            prepared = runner.prepare_run(display_run_id="b7-handshake-adopt")
            expect_fault(lambda: runner.launch_prepared(prepared), "after_process_create")
            handle = runner.handles[prepared.run_uid]
            registration = handle.wait_for_registration()
            assert registration["run_uid"] == prepared.run_uid
            recovery = recovery_runner(store, profile).recover()
            assert store.get_runs()[0]["status"] == "running"
            assert store.get_attempts()[0]["status"] == "running"
            assert (prepared.run_dir / "LAUNCH_GO").is_file()
            assert handle.is_alive(), "adopted handshake child must remain alive"
            assert any(
                a["action"] == "adopted_live_process"
                for a in recovery["reconciled"]
            )
            outcome = runner.finish_run(RunningRun(prepared=prepared, handle=handle))
            assert outcome.status == "completed"
            return {
                "recovered": "adopted_live_process",
                "evidence": "PROCESS_REGISTRATION.json",
                "final": "completed",
            }
        finally:
            if handle is not None:
                handle.terminate()
            runner.close()


def b7_05_crash_after_evidence_before_sqlite_commit() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FakeProcessLauncher(sleep_seconds=30),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "before_attempt_started" else None,
        )
        handle = None
        try:
            prepared = runner.prepare_run(display_run_id="b7-evidence-before-commit")
            expect_fault(lambda: runner.launch_prepared(prepared), "before_attempt_started")
            handle = runner.handles[prepared.run_uid]
            assert (prepared.run_dir / "PROCESS_STARTING.json").is_file()
            assert store.get_attempts()[0]["status"] == "starting"
            recovery = recovery_runner(store, profile).recover()
            assert store.get_runs()[0]["status"] == "running"
            assert store.get_attempts()[0]["status"] == "running"
            started = [
                event for event in store.get_event_objects() if event["event_type"] == "attempt_started"
            ]
            assert len(started) == 1, started
            assert any(a["action"] == "adopted_live_process" for a in recovery["reconciled"])
            outcome = runner.finish_run(RunningRun(prepared=prepared, handle=handle))
            assert outcome.status == "completed"
            return {
                "recovered": "adopted_live_process",
                "attempt_started_events": 1,
                "final": "completed",
            }
        finally:
            if handle is not None:
                handle.terminate()
            runner.close()


def b7_06_live_unregistered_process_found_by_scan() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FakeProcessLauncher(sleep_seconds=30),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "after_process_create" else None,
        )
        handle = None
        try:
            prepared = runner.prepare_run(display_run_id="b7-unregistered")
            expect_fault(lambda: runner.launch_prepared(prepared), "after_process_create")
            handle = runner.handles[prepared.run_uid]
            handle.wait_for_registration()
            (prepared.run_dir / "PROCESS_REGISTRATION.json").unlink()
            assert not (prepared.run_dir / "PROCESS_REGISTRATION.json").exists()
            recovery = recovery_runner(store, profile).recover()
            assert store.get_runs()[0]["status"] == "running"
            assert store.get_attempts()[0]["status"] == "running"
            assert handle.is_alive()
            actions = recovery["reconciled"]
            assert any(
                a["action"] == "adopted_live_process" and a.get("evidence") == "proc_scan"
                for a in actions
            ), actions
            outcome = runner.finish_run(RunningRun(prepared=prepared, handle=handle))
            assert outcome.status == "completed"
            return {
                "recovered": "proc_scan",
                "child_alive": True,
                "final": "completed",
            }
        finally:
            if handle is not None:
                handle.terminate()
            runner.close()


def b7_07_pid_unidentifiable_is_quarantined() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(store, profile, owner_pid=999999, owner_process_start_ticks=0, lease_seconds=0)
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            prepared = runner.prepare_run(display_run_id="b7-pid-unknown")
            record_intent(store, prepared)
            store.attach_process_evidence(
                run_uid=prepared.run_uid,
                attempt_uid=prepared.attempt_uid,
                pid=child.pid,
                boot_id="unknown",
                process_start_ticks=0,
                mark_running=False,
            )
            recovery = recovery_runner(store, profile).recover()
            assert store.get_runs()[0]["status"] == "quarantined"
            assert store.get_attempts()[0]["status"] == "unknown"
            assert any(
                a["action"] == "quarantined_unknown"
                for a in recovery["recovery"]["actions"]
            )
            assert child.poll() is None, "unknown PID identity must not trigger a kill"
            return {"run": "quarantined", "attempt": "unknown", "child_alive": True}
        finally:
            child.kill()
            child.wait(timeout=5)
            runner.close()


def b7_08_concurrent_attempt_and_recovery_are_blocked() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FailBeforeProcessLauncher(),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "after_launch_intent" else None,
        )
        try:
            prepared = runner.prepare_run(display_run_id="b7-concurrent")
            expect_fault(lambda: runner.launch_prepared(prepared), "after_launch_intent")
            barrier = threading.Barrier(2)
            errors: list[str] = []
            recovery_result: dict[str, Any] = {}

            def recover_worker() -> None:
                barrier.wait()
                recovery_result.update(recovery_runner(store, profile).recover())

            def attempt_worker() -> None:
                barrier.wait()
                try:
                    store.prepare_attempt(
                        run_uid=prepared.run_uid,
                        token=prepared.token,
                        command_sha256="b" * 64,
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(getattr(exc, "code", type(exc).__name__))
                else:
                    errors.append("UNEXPECTED_ACCEPT")

            threads = [threading.Thread(target=recover_worker), threading.Thread(target=attempt_worker)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=20)
            assert not any(thread.is_alive() for thread in threads)
            assert errors and errors[0] in {"ACTIVE_ATTEMPT_EXISTS", "INVALID_TRANSITION"}, errors
            assert store.get_runs()[0]["status"] == "quarantined"
            assert store.get_attempts()[0]["status"] == "unknown"
            assert len(store.get_attempts()) == 1
            try:
                store.reserve_run(
                    host_id=profile.host_id,
                    display_run_id="b7-concurrent",
                    stage="impact",
                    body="combined",
                    run_dir_relpath="b7-concurrent",
                    run_uid=prepared.run_uid,
                )
            except Exception as exc:  # noqa: BLE001
                reserve_code = getattr(exc, "code", type(exc).__name__)
            else:
                raise AssertionError("quarantined run was re-reserved")
            assert reserve_code == "RUN_NOT_RESERVABLE", reserve_code
            return {
                "attempt_error": errors[0],
                "reserve_error": reserve_code,
                "attempts": 1,
                "run": "quarantined",
            }
        finally:
            runner.close()


def b7_09_repeated_recovery_is_idempotent() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FailBeforeProcessLauncher(),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "after_launch_intent" else None,
        )
        try:
            prepared = runner.prepare_run(display_run_id="b7-idempotent")
            expect_fault(lambda: runner.launch_prepared(prepared), "after_launch_intent")
            first = recovery_runner(store, profile).recover()
            events_after_first = len(store.get_event_objects())
            second = recovery_runner(store, profile).recover()
            assert len(store.get_event_objects()) == events_after_first
            assert store.get_runs()[0]["status"] == "quarantined"
            assert store.get_attempts()[0]["status"] == "unknown"
            assert not any(
                a["action"] == "quarantined_launch_ambiguous"
                for a in second["recovery"]["actions"]
            )
            return {
                "first_actions": len(first["recovery"]["actions"]),
                "second_actions": len(second["recovery"]["actions"]),
                "events": events_after_first,
            }
        finally:
            runner.close()


def b7_10_remote_projection_preserves_unknown_quarantined() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FailBeforeProcessLauncher(),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "after_launch_intent" else None,
        )
        try:
            prepared = runner.prepare_run(display_run_id="b7-remote")
            expect_fault(lambda: runner.launch_prepared(prepared), "after_launch_intent")
            recovery_runner(store, profile).recover()
            adapter = FakeSupabase()
            sync = SyncWorker(store, adapter).sync_once()
            assert adapter.runs[prepared.run_uid]["status"] == "quarantined"
            assert adapter.run_attempts[prepared.attempt_uid]["status"] == "unknown"
            assert adapter.run_attempts[prepared.attempt_uid]["status"] != "failed_before_start"
            failure_events = [
                event
                for event in adapter.run_events.values()
                if event["event_type"] == "attempt_failed"
            ]
            assert failure_events[-1]["payload"]["failure_code"] == "PROCESS_LAUNCH_AMBIGUOUS"
            assert len(adapter.incidents) == 1
            incident = next(iter(adapter.incidents.values()))
            assert incident["attempt_uid"] == prepared.attempt_uid
            assert incident["code"] == "PROCESS_LAUNCH_AMBIGUOUS"
            return {
                "remote_run": "quarantined",
                "remote_attempt": "unknown",
                "remote_incident": 1,
                "synced": sync["synced"],
            }
        finally:
            runner.close()


def b7_11_real_sigkill_runner_process() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        child_code = r"""
import json
import os
import signal
import sys
from pathlib import Path

from t14.profile import load_profile_fixture
from t14.runner import FakeProcessLauncher, Runner
from t14.sqlite_store import SqliteRegistryOutbox

root = Path(sys.argv[1])
profile = load_profile_fixture(json.loads(sys.argv[2]), require_filesystem=True)
store = SqliteRegistryOutbox(profile.sqlite_path)
store.initialize()
store.register_host(profile)
runner = Runner(
    store,
    profile,
    launcher=FakeProcessLauncher(sleep_seconds=1),
    owner_pid=999999,
    owner_process_start_ticks=0,
    lease_seconds=0,
    fault_hook=lambda point: os.kill(os.getpid(), signal.SIGKILL)
    if point == "after_process_create"
    else None,
)
prepared = runner.prepare_run(display_run_id="b7-sigkill")
runner.launch_prepared(prepared)
"""
        env = os.environ.copy()
        env["PYTHONPATH"] = str(REPO_ROOT / "GPT" / "scripts" / "t8")
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                child_code,
                str(root),
                json.dumps(profile_dict(root)),
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert completed.returncode == -signal.SIGKILL, (
            completed.returncode,
            completed.stdout,
            completed.stderr,
        )
        prepared = store.get_attempts()[0]
        recovery = recovery_runner(store, profile).recover()
        assert store.get_runs()[0]["status"] == "running"
        assert store.get_attempts()[0]["status"] == "running"
        assert any(a["action"] == "adopted_live_process" for a in recovery["reconciled"])
        attempt = store.get_attempts()[0]
        reservation = store.get_reservations()[0]
        cleanup = terminate_verified_process(
            pid=attempt["pid"],
            boot_id=attempt["boot_id"],
            process_start_ticks=attempt["process_start_ticks"],
            run_uid=attempt["run_uid"],
            attempt_uid=attempt["attempt_uid"],
            launch_nonce=attempt["launch_nonce"],
            token_sha256=hashlib.sha256(reservation["token"].encode("utf-8")).hexdigest(),
            command_sha256=attempt["command_sha256"],
        )
        assert cleanup.get("terminated") or cleanup.get("identity_reason") == "process_not_live", (
            cleanup
        )
        return {
            "runner_returncode": completed.returncode,
            "mechanism": "SIGKILL",
            "recovered": "adopted_live_process",
            "attempt": prepared["attempt_uid"],
            "cleanup": cleanup,
        }


def b7_12_normal_child_exit_is_interrupted_not_before_start() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FakeProcessLauncher(sleep_seconds=0),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "after_process_create" else None,
        )
        handle = None
        try:
            prepared = runner.prepare_run(display_run_id="b7-normal-exit")
            expect_fault(lambda: runner.launch_prepared(prepared), "after_process_create")
            handle = runner.handles[prepared.run_uid]
            handle.wait_for_registration()
            handle.release_launch_gate()
            deadline = time.time() + 10
            while handle.process.poll() is None and time.time() < deadline:
                time.sleep(0.02)
            assert handle.process.returncode == 0, handle.process.returncode
            recovery = recovery_runner(store, profile).recover()
            assert store.get_runs()[0]["status"] == "interrupted"
            assert store.get_attempts()[0]["status"] == "interrupted"
            assert store.get_attempts()[0]["failure_code"] == "RUN_INTERRUPTED"
            assert any(a["action"] == "evidence_dead" for a in recovery["reconciled"])
            return {
                "child_returncode": 0,
                "run": "interrupted",
                "attempt": "interrupted",
                "not": "failed_before_start",
            }
        finally:
            if handle is not None:
                handle.terminate()
            runner.close()


def b7_13_pidfd_cleanup_refuses_unverified_pid() -> dict:
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
        ticks = _process_start_ticks(child.pid)
        assert ticks is not None
        result = terminate_verified_process(
            pid=child.pid,
            boot_id=boot_id,
            process_start_ticks=ticks,
            run_uid=str(uuid7()),
            attempt_uid=str(uuid7()),
            launch_nonce=str(uuid7()),
            token_sha256="0" * 64,
            command_sha256="1" * 64,
        )
        assert result["terminated"] is False, result
        assert result["identity_verified"] is False, result
        assert child.poll() is None, "unverified PID must not receive a signal"
        return {"terminated": False, "identity_verified": False, "reason": result["reason"]}
    finally:
        child.kill()
        child.wait(timeout=5)


def b7_14_running_without_gate_is_released_after_verification() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FakeProcessLauncher(sleep_seconds=30),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "before_launch_go" else None,
        )
        handle = None
        try:
            prepared = runner.prepare_run(display_run_id="b7-running-no-gate")
            expect_fault(lambda: runner.launch_prepared(prepared), "before_launch_go")
            handle = runner.handles[prepared.run_uid]
            attempt = store.get_attempts()[0]
            assert attempt["status"] == "running", attempt
            assert not (prepared.run_dir / "LAUNCH_GO").exists()
            recovery = recovery_runner(store, profile).recover()
            assert (prepared.run_dir / "LAUNCH_GO").is_file()
            assert any(
                action["action"] == "released_gate_for_running"
                for action in recovery["reconciled"]
            ), recovery
            events_after_first = len(store.get_event_objects())
            second = recovery_runner(store, profile).recover()
            assert len(store.get_event_objects()) == events_after_first
            assert not any(
                action["action"] == "released_gate_for_running"
                for action in second["reconciled"]
            )
            assert handle.is_alive(), "gate release must not kill the running child"
            started = [
                event
                for event in store.get_event_objects()
                if event["event_type"] == "attempt_started"
            ]
            assert len(started) == 1, started
            return {
                "run": "running",
                "gate": "released",
                "duplicate_attempt_started": 0,
                "second_recovery_events": 0,
            }
        finally:
            if handle is not None:
                handle.terminate()
            runner.close()


def b7_15_unverified_running_process_is_quarantined_without_gate() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = Runner(
            store,
            profile,
            launcher=FakeProcessLauncher(sleep_seconds=30),
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point) if point == "before_launch_go" else None,
        )
        handle = None
        try:
            prepared = runner.prepare_run(display_run_id="b7-running-unverified")
            expect_fault(lambda: runner.launch_prepared(prepared), "before_launch_go")
            handle = runner.handles[prepared.run_uid]
            conn = sqlite3.connect(str(profile.sqlite_path))
            try:
                conn.execute(
                    "UPDATE run_attempts SET launch_nonce=? WHERE attempt_uid=?",
                    (str(uuid7()), prepared.attempt_uid),
                )
                conn.commit()
            finally:
                conn.close()
            recovery = recovery_runner(store, profile).recover()
            run = store.get_runs()[0]
            attempt = store.get_attempts()[0]
            assert run["status"] == "quarantined", run
            assert attempt["status"] == "unknown", attempt
            assert attempt["failure_code"] == "PROCESS_IDENTITY_UNVERIFIED", attempt
            assert not (prepared.run_dir / "LAUNCH_GO").exists()
            assert handle.is_alive(), "quarantine must not kill an unverified live process"
            assert any(
                action["action"] == "quarantined_running_identity"
                for action in recovery["reconciled"]
            ), recovery
            return {
                "run": "quarantined",
                "attempt": "unknown",
                "gate": False,
                "child_alive": True,
            }
        finally:
            if handle is not None:
                handle.terminate()
            runner.close()


def b7_16_multiple_proc_matches_are_quarantined() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        runner = Runner(
            store,
            profile,
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
        )
        launcher = FakeProcessLauncher(sleep_seconds=30)
        handles = []
        try:
            prepared = runner.prepare_run(display_run_id="b7-multiple-proc")
            nonce = record_intent(store, prepared)
            attempt = store.get_attempts()[0]
            token_sha = hashlib.sha256(prepared.token.encode("utf-8")).hexdigest()
            for index in (1, 2):
                handshake_dir = root / f"handshake-{index}"
                handshake_dir.mkdir()
                handles.append(
                    launcher.launch(
                        registration_path=handshake_dir / "PROCESS_REGISTRATION.json",
                        go_path=handshake_dir / "LAUNCH_GO",
                        launch_nonce=nonce,
                        run_uid=prepared.run_uid,
                        attempt_uid=prepared.attempt_uid,
                        token_sha256=token_sha,
                        command_sha256=attempt["command_sha256"],
                    )
                )
            for handle in handles:
                handle.wait_for_registration()
            recovery = recovery_runner(store, profile).recover()
            run = store.get_runs()[0]
            recovered_attempt = store.get_attempts()[0]
            assert run["status"] == "quarantined", run
            assert recovered_attempt["status"] == "unknown", recovered_attempt
            assert recovered_attempt["failure_code"] == "PROCESS_LAUNCH_AMBIGUOUS_MULTIPLE"
            assert not (prepared.run_dir / "LAUNCH_GO").exists()
            assert all(handle.is_alive() for handle in handles)
            match_action = next(
                action
                for action in recovery["reconciled"]
                if action["action"] == "quarantined_multiple_proc_matches"
            )
            assert match_action["match_count"] >= 2, match_action
            events_after_first = len(store.get_event_objects())
            second = recovery_runner(store, profile).recover()
            assert len(store.get_event_objects()) == events_after_first
            assert not any(
                action["action"] == "quarantined_multiple_proc_matches"
                for action in second["reconciled"]
            )
            return {
                "run": "quarantined",
                "attempt": "unknown",
                "matches": match_action["match_count"],
                "children_alive": len(handles),
                "gate": False,
            }
        finally:
            for handle in handles:
                handle.terminate()
            runner.close()


def b7_17_exclusive_gate_is_idempotent() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        gate = Path(tmp) / "LAUNCH_GO"
        assert _create_gate_once(gate) is True
        assert gate.read_bytes() == b"go\n"
        assert _create_gate_once(gate) is False
        assert gate.read_bytes() == b"go\n"
        leftovers = list(gate.parent.glob(f".{gate.name}.tmp-*"))
        assert not leftovers, leftovers
        return {"first_create": True, "second_create": False, "content": "go"}


B7_TESTS = [
    ("B7-01", "crash before launch intent", b7_01_crash_before_launch_intent),
    ("B7-02", "crash after intent before process creation", b7_02_crash_after_intent_before_process),
    (
        "B7-03",
        "crash after process creation before evidence",
        b7_03_crash_after_process_create_before_evidence,
    ),
    (
        "B7-04",
        "handshake registration before evidence adopts live",
        b7_04_handshake_registration_before_evidence_adopts_live,
    ),
    (
        "B7-05",
        "crash after evidence before SQLite commit",
        b7_05_crash_after_evidence_before_sqlite_commit,
    ),
    (
        "B7-06",
        "live unregistered process found by scan",
        b7_06_live_unregistered_process_found_by_scan,
    ),
    ("B7-07", "PID unidentifiable is quarantined", b7_07_pid_unidentifiable_is_quarantined),
    (
        "B7-08",
        "concurrent attempt and recovery are blocked",
        b7_08_concurrent_attempt_and_recovery_are_blocked,
    ),
    ("B7-09", "repeated recovery is idempotent", b7_09_repeated_recovery_is_idempotent),
    (
        "B7-10",
        "remote projection preserves unknown/quarantined",
        b7_10_remote_projection_preserves_unknown_quarantined,
    ),
    ("B7-11", "real SIGKILL runner process", b7_11_real_sigkill_runner_process),
    (
        "B7-12",
        "normal child exit is interrupted, not failed_before_start",
        b7_12_normal_child_exit_is_interrupted_not_before_start,
    ),
    (
        "B7-13",
        "pidfd cleanup refuses an unverified PID",
        b7_13_pidfd_cleanup_refuses_unverified_pid,
    ),
    (
        "B7-14",
        "running attempt without LAUNCH_GO is released after verification",
        b7_14_running_without_gate_is_released_after_verification,
    ),
    (
        "B7-15",
        "unverified running process is quarantined without a gate",
        b7_15_unverified_running_process_is_quarantined_without_gate,
    ),
    (
        "B7-16",
        "multiple /proc matches are quarantined, not first-adopted",
        b7_16_multiple_proc_matches_are_quarantined,
    ),
    ("B7-17", "exclusive gate publication is idempotent", b7_17_exclusive_gate_is_idempotent),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument(
        "--only",
        default=None,
        help="comma-separated test IDs; used to rerun the historical B7 subset",
    )
    args = parser.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=True)
    selected = B7_TESTS
    if args.only:
        wanted = {part.strip() for part in args.only.split(",") if part.strip()}
        selected = [test for test in B7_TESTS if test[0] in wanted]
        missing = wanted - {test[0] for test in selected}
        if missing:
            raise SystemExit(f"unknown test IDs: {sorted(missing)}")
    results = []
    passed = 0
    for test_id, title, fn in selected:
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
        "overall_pass": passed == len(selected),
        "group": "b7",
        "passed": passed,
        "total": len(selected),
        "failed": len(selected) - passed,
        "gate": passed == len(selected),
        "tests": results,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("overall_pass", "passed", "total", "failed", "gate")}, indent=2))
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
