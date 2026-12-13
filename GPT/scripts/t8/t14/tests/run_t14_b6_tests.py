#!/usr/bin/env python3
"""T14 B6 runner external-state and crash-window tests.

The fake process is a harmless Python sleep.  No SWIFT binary is invoked.
All paths are temporary directories; operational Registry/RUNS_ROOT data is
never touched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Callable

from t14.ids import new_event_id
from t14.profile import HostProfile, load_profile_fixture
from t14.runner import (
    FakeProcessLauncher,
    PreparedRun,
    Runner,
    RunnerFault,
    RunningRun,
)
from t14.sqlite_store import SqliteRegistryOutbox
from t14.sync import FakeSupabase, SyncWorker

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


def crash_hook(point: str) -> None:
    raise RunnerFault(f"injected crash at {point}")


def runner_for(store, profile, **kwargs) -> Runner:
    return Runner(store, profile, **kwargs)


def expect_runner_fault(fn: Callable[[], Any], point: str) -> RunnerFault:
    try:
        fn()
    except RunnerFault as exc:
        assert point in str(exc), f"expected fault {point!r}, got {exc}"
        return exc
    raise AssertionError(f"expected RunnerFault at {point!r}")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------ B6 cases
def b6_01_happy_path_and_evidence() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(store, profile)
        try:
            running = runner.start_run(display_run_id="b6-happy")
            run = store.get_runs()[0]
            attempt = store.get_attempts()[0]
            assert run["status"] == "running"
            assert attempt["status"] == "running"
            assert running.handle.is_alive()
            assert (running.prepared.run_dir / "RUN_MANIFEST.json").is_file()
            assert (running.prepared.run_dir / "inputs" / "input.json").is_file()
            assert (running.prepared.run_dir / "PROCESS_STARTING.json").is_file()

            outcome = runner.finish_run(running, snapshot_count=0)
            assert store.get_runs()[0]["status"] == "completed"
            assert store.get_attempts()[0]["status"] == "completed"
            assert not running.handle.is_alive()
            assert (outcome.run_dir / "SHA256SUMS").is_file()
            assert (outcome.run_dir / "RUN_SUMMARY.json").is_file()
            summary = json.loads((outcome.run_dir / "RUN_SUMMARY.json").read_text(encoding="utf-8"))
            assert summary["status"] == "completed"
            assert summary["completed_event_id"] == outcome.completed_event_id
            assert len(outcome.artifact_event_ids) == 4
            assert sha256_file(outcome.run_dir / "RUN_MANIFEST.json") == outcome.manifest_sha256
            assert sha256_file(outcome.run_dir / "SHA256SUMS") == outcome.sha256sums_sha256

            adapter = FakeSupabase()
            sync = SyncWorker(store, adapter).sync_once()
            assert adapter.runs[outcome.run_uid]["status"] == "completed"
            assert adapter.run_attempts[outcome.attempt_uid]["status"] == "completed"
            assert adapter.snapshot()["artifacts"] == 4
            return {
                "run": "completed",
                "attempt": "completed",
                "artifacts": 4,
                "synced": sync["synced"],
            }
        finally:
            runner.close()


def b6_02_crash_after_reservation_before_run_dir() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(
            store,
            profile,
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=crash_hook,
        )
        try:
            expect_runner_fault(lambda: runner.prepare_run(display_run_id="b6-crash-1"), "after_reservation")
            run_dir = profile.runs_root / "b6-crash-1"
            assert not run_dir.exists()
            recovery = runner.recover()
            assert store.get_runs()[0]["status"] == "abandoned"
            assert not run_dir.exists()
            return {"run": "abandoned", "run_dir_created": False, "actions": recovery["recovery"]["actions"]}
        finally:
            runner.close()


def b6_03_crash_after_run_dir_before_manifest() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(
            store,
            profile,
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point)
            if point == "after_run_dir"
            else None,
        )
        try:
            expect_runner_fault(lambda: runner.prepare_run(display_run_id="b6-crash-2"), "after_run_dir")
            run_dir = profile.runs_root / "b6-crash-2"
            assert run_dir.is_dir()
            assert not (run_dir / "RUN_MANIFEST.json").exists()
            runner.recover()
            assert store.get_runs()[0]["status"] == "failed_before_start"
            assert run_dir.is_dir(), "recovery must not delete a RUN_DIR"
            return {"run": "failed_before_start", "run_dir_preserved": True}
        finally:
            runner.close()


def b6_04_crash_after_prepare_before_process() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(
            store,
            profile,
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point)
            if point == "after_prepare"
            else None,
        )
        try:
            expect_runner_fault(lambda: runner.prepare_run(display_run_id="b6-crash-3"), "after_prepare")
            run_dir = profile.runs_root / "b6-crash-3"
            assert (run_dir / "RUN_MANIFEST.json").is_file()
            assert store.get_attempts()[0]["status"] == "starting"
            runner.recover()
            assert store.get_runs()[0]["status"] == "failed_before_start"
            assert store.get_attempts()[0]["status"] == "failed_before_start"
            assert (run_dir / "RUN_MANIFEST.json").is_file()
            return {"run": "failed_before_start", "manifest_preserved": True}
        finally:
            runner.close()


def b6_05_crash_after_process_start_adopts_live() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(
            store,
            profile,
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point)
            if point == "after_process_start"
            else None,
        )
        try:
            prepared = runner.prepare_run(display_run_id="b6-crash-4")
            # Remove the hook only for the faulted launch, then re-add it.
            expect_runner_fault(lambda: runner.launch_prepared(prepared), "after_process_start")
            handle = runner.handles[prepared.run_uid]
            assert handle.is_alive()
            recovery = runner.recover()
            assert handle.is_alive(), "recovery must not kill a live process"
            assert store.get_runs()[0]["status"] == "running"
            assert store.get_attempts()[0]["status"] == "running"
            events = store.get_event_objects()
            assert any(event["event_type"] == "attempt_started" for event in events)
            # Finish through the recovered running handle.
            outcome = runner.finish_run(RunningRun(prepared=prepared, handle=handle))
            assert outcome.status == "completed"
            return {
                "recovered": "adopted_live_process",
                "run": "completed",
                "actions": recovery["reconciled"],
            }
        finally:
            runner.close()


def b6_06_crash_after_process_start_dead_is_interrupted() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(
            store,
            profile,
            owner_pid=999999,
            owner_process_start_ticks=0,
            lease_seconds=0,
            fault_hook=lambda point: crash_hook(point)
            if point == "after_process_start"
            else None,
        )
        try:
            prepared = runner.prepare_run(display_run_id="b6-crash-5")
            expect_runner_fault(lambda: runner.launch_prepared(prepared), "after_process_start")
            handle = runner.handles[prepared.run_uid]
            handle.terminate()
            assert not handle.is_alive()
            recovery = runner.recover()
            assert store.get_runs()[0]["status"] == "interrupted"
            assert store.get_attempts()[0]["status"] == "interrupted"
            assert any(
                action["action"] == "evidence_dead" for action in recovery["reconciled"]
            )
            return {
                "run": "interrupted",
                "attempt": "interrupted",
                "actions": recovery["reconciled"],
            }
        finally:
            runner.close()


def b6_07_running_crash_before_finish() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(store, profile)
        try:
            running = runner.start_run(display_run_id="b6-crash-6")
            # Inject a crash only for the finish path.
            runner.fault_hook = crash_hook
            expect_runner_fault(lambda: runner.finish_run(running), "before_finish")
            assert store.get_runs()[0]["status"] == "running"
            assert running.handle.is_alive()
            recovery = runner.recover()
            assert running.handle.is_alive(), "normal live running process must not be killed"
            assert any(
                action["action"] == "left_live" for action in recovery["recovery"]["actions"]
            )
            runner.abort_run(running)
            assert store.get_runs()[0]["status"] == "aborted"
            return {"recovered": "left_live", "final": "aborted"}
        finally:
            runner.close()


def b6_08_normal_preparation_recovery_guard() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(store, profile, owner_pid=os.getpid(), lease_seconds=60)
        try:
            prepared = runner.prepare_run(display_run_id="b6-prepare-live")
            recovery = runner.recover()
            assert any(
                action["action"] == "left_owner_alive" for action in recovery["recovery"]["actions"]
            )
            assert store.get_runs()[0]["status"] == "reserved"
            assert store.get_attempts()[0]["status"] == "starting"
            running = runner.launch_prepared(prepared)
            assert store.get_runs()[0]["status"] == "running"
            runner.finish_run(running)
            assert store.get_runs()[0]["status"] == "completed"
            return {"guard": "left_owner_alive", "final": "completed"}
        finally:
            runner.close()


def b6_09_abort_path() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(store, profile)
        try:
            running = runner.start_run(display_run_id="b6-abort")
            event = runner.abort_run(running, reason_code="USER_ABORT")
            assert store.get_runs()[0]["status"] == "aborted"
            assert store.get_attempts()[0]["status"] == "aborted"
            assert not running.handle.is_alive()
            adapter = FakeSupabase()
            SyncWorker(store, adapter).sync_once()
            assert adapter.runs[running.prepared.run_uid]["status"] == "aborted"
            assert adapter.run_attempts[running.prepared.attempt_uid]["status"] == "aborted"
            return {"event": event["event_type"], "run": "aborted"}
        finally:
            runner.close()


def b6_10_existing_run_dir_and_science_original_protected() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store, profile = make_store(root)
        science = root / "T4-2_DemoImpactRun4"
        science.mkdir()
        original = science / "snapshot_0000.hdf5"
        original.write_bytes(b"science-original")
        before = sha256_file(original)
        existing = profile.runs_root / "b6-existing"
        existing.mkdir()
        marker = existing / "old.txt"
        marker.write_text("do not overwrite", encoding="utf-8")
        runner = runner_for(store, profile, protected_roots=(science,))
        try:
            try:
                runner.prepare_run(display_run_id="b6-existing")
            except Exception as exc:  # noqa: BLE001
                assert getattr(exc, "code", None) == "RUN_DIR_EXISTS"
            else:
                raise AssertionError("existing RUN_DIR was accepted")
            assert store.counts()["runs"] == 0
            assert marker.read_text(encoding="utf-8") == "do not overwrite"
            assert sha256_file(original) == before
            return {"run_dir_rejected": "RUN_DIR_EXISTS", "science_unchanged": before}
        finally:
            runner.close()


def b6_11_fake_process_identity_mismatch_no_kill() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(store, profile, owner_pid=999999, lease_seconds=0)
        try:
            prepared = runner.prepare_run(display_run_id="b6-bad-ticks")
            handle = runner.launcher.launch()
            runner.handles[prepared.run_uid] = handle
            # Write evidence with a deliberately wrong start tick, then attempt
            # the durable transition.  It must fail; recovery must not kill.
            evidence = {
                "schema_version": "1.0",
                "run_uid": prepared.run_uid,
                "attempt_uid": prepared.attempt_uid,
                "attempt_no": prepared.attempt_no,
                "token": prepared.token,
                "pid": handle.pid,
                "boot_id": handle.boot_id,
                "process_start_ticks": 0,
                "command_sha256": handle.command_sha256,
                "command": handle.command,
                "recorded_utc": "2026-12-13T00:00:00Z",
                "launcher": "fake_runner_sleep",
            }
            (prepared.run_dir / "PROCESS_STARTING.json").write_text(
                json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            try:
                store.start_prepared_attempt(
                    run_uid=prepared.run_uid,
                    attempt_uid=prepared.attempt_uid,
                    token=prepared.token,
                    pid=handle.pid,
                    command_sha256=handle.command_sha256,
                    boot_id=handle.boot_id,
                    process_start_ticks=0,
                )
            except Exception as exc:  # noqa: BLE001
                assert getattr(exc, "code", None) == "PROCESS_NOT_LIVE"
            else:
                raise AssertionError("wrong process ticks were accepted")
            recovery = runner.recover()
            assert handle.is_alive(), "recovery must not kill the fake process"
            # The evidence's wrong tick is treated as dead, so recovery seals
            # interrupted and never starts a replacement.
            assert store.get_runs()[0]["status"] == "interrupted"
            assert len(runner.handles) == 1
            return {"run": "interrupted", "replacement_started": False, "actions": recovery["reconciled"]}
        finally:
            runner.close()


def b6_12_crash_after_complete_preserves_artifacts() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store, profile = make_store(Path(tmp))
        runner = runner_for(store, profile)
        try:
            running = runner.start_run(display_run_id="b6-crash-complete")
            runner.fault_hook = lambda point: crash_hook(point) if point == "after_complete" else None
            expect_runner_fault(lambda: runner.finish_run(running), "after_complete")
            assert store.get_runs()[0]["status"] == "completed"
            assert store.get_attempts()[0]["status"] == "completed"
            events = store.get_event_objects()
            assert sum(1 for event in events if event["event_type"] == "artifact_recorded") == 4
            assert sum(1 for event in events if event["event_type"] == "attempt_completed") == 1
            summary = json.loads(
                (running.prepared.run_dir / "RUN_SUMMARY.json").read_text(encoding="utf-8")
            )
            # The crash happened after the durable completion event but before
            # the final summary rewrite.  The intent record must not claim a
            # completion that was not committed.
            assert summary["status"] == "completion_pending"
            adapter = FakeSupabase()
            SyncWorker(store, adapter).sync_once()
            assert adapter.runs[running.prepared.run_uid]["status"] == "completed"
            assert adapter.snapshot()["artifacts"] == 4
            return {
                "run": "completed",
                "attempt": "completed",
                "artifacts": 4,
                "summary": "completion_pending",
            }
        finally:
            runner.close()


B6_TESTS = [
    ("B6-01", "happy path and artifact evidence", b6_01_happy_path_and_evidence),
    ("B6-02", "crash after reservation before RUN_DIR", b6_02_crash_after_reservation_before_run_dir),
    ("B6-03", "crash after RUN_DIR before manifest", b6_03_crash_after_run_dir_before_manifest),
    ("B6-04", "crash after prepare before process", b6_04_crash_after_prepare_before_process),
    ("B6-05", "crash after process start adopts live process", b6_05_crash_after_process_start_adopts_live),
    ("B6-06", "crash after process start dead is interrupted", b6_06_crash_after_process_start_dead_is_interrupted),
    ("B6-07", "running crash before finish leaves live process", b6_07_running_crash_before_finish),
    ("B6-08", "normal preparation recovery guard", b6_08_normal_preparation_recovery_guard),
    ("B6-09", "abort path", b6_09_abort_path),
    ("B6-10", "existing RUN_DIR and science original protection", b6_10_existing_run_dir_and_science_original_protected),
    ("B6-11", "fake process identity mismatch without kill", b6_11_fake_process_identity_mismatch_no_kill),
    (
        "B6-12",
        "crash after completion preserves artifact evidence",
        b6_12_crash_after_complete_preserves_artifacts,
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
    for test_id, title, fn in B6_TESTS:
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
        "overall_pass": passed == len(B6_TESTS),
        "group": "b6",
        "passed": passed,
        "total": len(B6_TESTS),
        "failed": len(B6_TESTS) - passed,
        "gate": passed == len(B6_TESTS),
        "tests": results,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("overall_pass", "passed", "total", "failed", "gate")}, indent=2))
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
