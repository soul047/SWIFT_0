#!/usr/bin/env python3
"""T8/T14 external-state runner fixture.

This module is the bridge between the existing T8 runner concepts and the
SQLite Registry+Outbox prototype.  It deliberately launches only a harmless
fake process (a short Python sleep), never SWIFT.

The durable order is:

    reservation + run_reserved event
      -> committed reservation
      -> new RUN_DIR (never an existing one)
      -> input + RUN_MANIFEST.json
      -> reservation.prepared_utc/manifest_sha256
      -> starting attempt row
      -> fake process launch
      -> PROCESS_STARTING.json evidence
      -> attempt_started + run running
      -> fake process exit
      -> RUN_SUMMARY/SHA256SUMS/artifacts + attempt_completed

Crash windows are explicit fault points.  Recovery never kills or restarts a
process; it either adopts a verified live process by appending the missing
attempt_started event, or lets the store seal provably dead/unknown work.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .ids import new_event_id, uuid7
from .profile import HostProfile, HostProfileError
from .sqlite_store import (
    SqliteRegistryOutbox,
    T14StoreError,
    _process_start_ticks,
    _process_state,
    _utc_now,
)


class RunnerFault(Exception):
    """Injected crash used by the B6 crash-window tests."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{uuid7()}")
    with tmp.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


@dataclass
class FakeProcessHandle:
    pid: int
    boot_id: str
    process_start_ticks: int
    command_sha256: str
    process: subprocess.Popen
    command: list[str] = field(default_factory=list)

    def is_alive(self) -> bool:
        return self.process.poll() is None and _process_state(
            self.pid, self.boot_id, self.process_start_ticks
        ) == "live"

    def terminate(self, timeout: float = 5.0) -> None:
        if self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=timeout)


class FakeProcessLauncher:
    """A harmless local process used in place of SWIFT."""

    def __init__(self, *, sleep_seconds: int = 300) -> None:
        self.sleep_seconds = int(sleep_seconds)

    def command(self) -> list[str]:
        return [sys.executable, "-c", f"import time; time.sleep({self.sleep_seconds})"]

    def launch(self) -> FakeProcessHandle:
        command = self.command()
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
        ticks = _process_start_ticks(process.pid)
        if ticks is None:
            process.kill()
            process.wait(timeout=5)
            raise RunnerFault("fake process start ticks could not be read")
        return FakeProcessHandle(
            pid=process.pid,
            boot_id=boot_id,
            process_start_ticks=ticks,
            command_sha256=_sha256_bytes(
                json.dumps(command, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ),
            process=process,
            command=command,
        )


@dataclass
class PreparedRun:
    run_uid: str
    display_run_id: str
    token: str
    run_dir: Path
    manifest_sha256: str
    input_sha256: str
    attempt_uid: str
    attempt_no: int


@dataclass
class RunningRun:
    prepared: PreparedRun
    handle: FakeProcessHandle


@dataclass
class RunOutcome:
    run_uid: str
    attempt_uid: str
    status: str
    run_dir: Path
    manifest_sha256: str
    sha256sums_sha256: str
    artifact_event_ids: list[str]
    completed_event_id: str


class Runner:
    """External-state runner fixture with explicit crash windows."""

    def __init__(
        self,
        store: SqliteRegistryOutbox,
        profile: HostProfile,
        *,
        launcher: FakeProcessLauncher | None = None,
        fault_hook: Callable[[str], None] | None = None,
        owner_pid: int | None = None,
        owner_boot_id: str | None = None,
        owner_process_start_ticks: int | None = None,
        lease_seconds: int = 60,
        protected_roots: tuple[Path, ...] = (),
    ) -> None:
        self.store = store
        self.profile = profile
        self.launcher = launcher or FakeProcessLauncher()
        self.fault_hook = fault_hook
        self.owner_pid = int(owner_pid if owner_pid is not None else os.getpid())
        self.owner_boot_id = owner_boot_id or Path(
            "/proc/sys/kernel/random/boot_id"
        ).read_text(encoding="utf-8").strip()
        self.owner_process_start_ticks = (
            owner_process_start_ticks
            if owner_process_start_ticks is not None
            else _process_start_ticks(self.owner_pid)
        )
        self.lease_seconds = int(lease_seconds)
        self.protected_roots = tuple(Path(p) for p in protected_roots)
        self.handles: dict[str, FakeProcessHandle] = {}

    # ------------------------------------------------------------------ fault
    def _fault(self, point: str) -> None:
        if self.fault_hook is not None:
            self.fault_hook(point)

    # --------------------------------------------------------------- prepare
    def prepare_run(
        self,
        *,
        display_run_id: str,
        stage: str = "impact",
        body: str | None = "combined",
        run_dir_relpath: str | None = None,
    ) -> PreparedRun:
        run_dir_relpath = run_dir_relpath or display_run_id
        run_dir = self.profile.runs_root / run_dir_relpath
        self.profile.assert_run_dir_new(run_dir, protected_roots=self.protected_roots)
        reservation = self.store.reserve_run(
            host_id=self.profile.host_id,
            display_run_id=display_run_id,
            stage=stage,
            body=body,
            run_dir_relpath=run_dir_relpath,
            owner_pid=self.owner_pid,
            owner_boot_id=self.owner_boot_id,
            owner_process_start_ticks=self.owner_process_start_ticks,
            lease_seconds=self.lease_seconds,
        )
        self._fault("after_reservation")
        self.store.commit_reservation(reservation.run_uid, reservation.token)
        self._fault("after_commit")

        run_dir.mkdir(parents=False, exist_ok=False)
        self._fault("after_run_dir")
        input_path = run_dir / "inputs" / "input.json"
        input_bytes = json.dumps(
            {
                "fixture": "fake-impact-input",
                "run_uid": reservation.run_uid,
                "display_run_id": display_run_id,
                "stage": stage,
                "body": body,
                "created_utc": _utc_now(),
            },
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ).encode("utf-8") + b"\n"
        _atomic_write(input_path, input_bytes)
        manifest = {
            "schema_version": "1.0",
            "run_uid": reservation.run_uid,
            "display_run_id": display_run_id,
            "host_id": self.profile.host_id,
            "stage": stage,
            "body": body,
            "run_dir_relpath": run_dir_relpath,
            "inputs": [
                {
                    "relative_path": "inputs/input.json",
                    "sha256": _sha256_bytes(input_bytes),
                }
            ],
            "command_label": "fake_runner_sleep",
            "command": self.launcher.command(),
        }
        manifest_bytes = json.dumps(
            manifest, ensure_ascii=False, sort_keys=True, indent=2
        ).encode("utf-8") + b"\n"
        manifest_path = run_dir / "RUN_MANIFEST.json"
        _atomic_write(manifest_path, manifest_bytes)
        manifest_sha = _sha256_file(manifest_path)
        self._fault("after_manifest")
        self.store.mark_reservation_preparing(
            reservation.run_uid,
            reservation.token,
            manifest_sha256=manifest_sha,
            owner_pid=self.owner_pid,
            owner_boot_id=self.owner_boot_id,
            owner_process_start_ticks=self.owner_process_start_ticks,
            lease_seconds=self.lease_seconds,
        )
        attempt = self.store.prepare_attempt(
            run_uid=reservation.run_uid,
            token=reservation.token,
            command_sha256=self.launcher.command_sha256()
            if hasattr(self.launcher, "command_sha256")
            else _sha256_bytes(
                json.dumps(self.launcher.command(), ensure_ascii=False, separators=(",", ":")).encode(
                    "utf-8"
                )
            ),
        )
        self._fault("after_prepare")
        return PreparedRun(
            run_uid=reservation.run_uid,
            display_run_id=display_run_id,
            token=reservation.token,
            run_dir=run_dir,
            manifest_sha256=manifest_sha,
            input_sha256=_sha256_bytes(input_bytes),
            attempt_uid=attempt.attempt_uid,
            attempt_no=attempt.attempt_no,
        )

    # ---------------------------------------------------------------- launch
    def launch_prepared(self, prepared: PreparedRun) -> RunningRun:
        handle = self.launcher.launch()
        self.handles[prepared.run_uid] = handle
        evidence = {
            "schema_version": "1.0",
            "run_uid": prepared.run_uid,
            "attempt_uid": prepared.attempt_uid,
            "attempt_no": prepared.attempt_no,
            "token": prepared.token,
            "pid": handle.pid,
            "boot_id": handle.boot_id,
            "process_start_ticks": handle.process_start_ticks,
            "command_sha256": handle.command_sha256,
            "command": handle.command,
            "recorded_utc": _utc_now(),
            "launcher": "fake_runner_sleep",
        }
        _atomic_write(
            prepared.run_dir / "PROCESS_STARTING.json",
            json.dumps(evidence, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
            + b"\n",
        )
        self._fault("after_process_start")
        self._fault("before_attempt_started")
        self.store.start_prepared_attempt(
            run_uid=prepared.run_uid,
            attempt_uid=prepared.attempt_uid,
            token=prepared.token,
            pid=handle.pid,
            command_sha256=handle.command_sha256,
            boot_id=handle.boot_id,
            process_start_ticks=handle.process_start_ticks,
        )
        self._fault("after_running")
        return RunningRun(prepared=prepared, handle=handle)

    def start_run(
        self,
        *,
        display_run_id: str,
        stage: str = "impact",
        body: str | None = "combined",
        run_dir_relpath: str | None = None,
    ) -> RunningRun:
        return self.launch_prepared(
            self.prepare_run(
                display_run_id=display_run_id,
                stage=stage,
                body=body,
                run_dir_relpath=run_dir_relpath,
            )
        )

    # ---------------------------------------------------------------- finish
    def finish_run(self, running: RunningRun, *, snapshot_count: int = 0) -> RunOutcome:
        prepared = running.prepared
        self._fault("before_finish")
        running.handle.terminate()
        artifacts_dir = prepared.run_dir / "artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=False)
        output_path = artifacts_dir / "fake_output.txt"
        _atomic_write(output_path, b"fake impact output; no SWIFT computation\n")
        files = {
            "RUN_MANIFEST.json": prepared.run_dir / "RUN_MANIFEST.json",
            "inputs/input.json": prepared.run_dir / "inputs" / "input.json",
            "artifacts/fake_output.txt": output_path,
        }
        sums_text = "".join(f"{_sha256_file(path)}  {rel}\n" for rel, path in files.items())
        sums_path = prepared.run_dir / "SHA256SUMS"
        _atomic_write(sums_path, sums_text.encode("utf-8"))
        summary = {
            "schema_version": "1.0",
            "run_uid": prepared.run_uid,
            "attempt_uid": prepared.attempt_uid,
            "status": "completed",
            "manifest_sha256": prepared.manifest_sha256,
            "sha256sums_sha256": _sha256_file(sums_path),
            "snapshot_count": snapshot_count,
            "scientific_computation": False,
        }
        # Write an intent record before the durable completion event.  It is
        # deliberately not labelled completed yet: a crash before the event
        # must not leave a file claiming a completion that the Registry never
        # accepted.
        summary["status"] = "completion_pending"
        summary_path = prepared.run_dir / "RUN_SUMMARY.json"
        _atomic_write(
            summary_path,
            json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
            + b"\n",
        )
        self._fault("before_artifact")
        artifact_events = []
        for rel, path in files.items():
            event = self.store.record_artifact(
                run_uid=prepared.run_uid,
                attempt_uid=prepared.attempt_uid,
                artifact_id=new_event_id(),
                kind="manifest" if rel.endswith("MANIFEST.json") else "file",
                relative_path=rel,
                sha256=_sha256_file(path),
                size_bytes=path.stat().st_size,
                storage_tier="wsl",
            )
            artifact_events.append(event)
        sums_event = self.store.record_artifact(
            run_uid=prepared.run_uid,
            attempt_uid=prepared.attempt_uid,
            artifact_id=new_event_id(),
            kind="sha256sums",
            relative_path="SHA256SUMS",
            sha256=_sha256_file(sums_path),
            size_bytes=sums_path.stat().st_size,
            storage_tier="wsl",
        )
        artifact_events.append(sums_event)
        self._fault("after_artifact")
        # Artifact evidence must be durable before the completion event.  A
        # crash after this point leaves a completed attempt with its artifact
        # records already present, rather than a completed attempt with no
        # artifact evidence.
        completed = self.store.complete_attempt(
            run_uid=prepared.run_uid,
            attempt_uid=prepared.attempt_uid,
            exit_code=0,
            duration_seconds=0.1,
            snapshot_count=snapshot_count,
            manifest_sha256=prepared.manifest_sha256,
            sha256sums_sha256=_sha256_file(sums_path),
        )
        self._fault("after_complete")
        summary["status"] = "completed"
        summary["completed_event_id"] = completed["event_id"]
        _atomic_write(
            summary_path,
            json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
            + b"\n",
        )
        return RunOutcome(
            run_uid=prepared.run_uid,
            attempt_uid=prepared.attempt_uid,
            status="completed",
            run_dir=prepared.run_dir,
            manifest_sha256=prepared.manifest_sha256,
            sha256sums_sha256=_sha256_file(sums_path),
            artifact_event_ids=[event["event_id"] for event in artifact_events],
            completed_event_id=completed["event_id"],
        )

    def abort_run(self, running: RunningRun, *, reason_code: str = "USER_ABORT") -> dict:
        running.handle.terminate()
        return self.store.abort_attempt(
            run_uid=running.prepared.run_uid,
            attempt_uid=running.prepared.attempt_uid,
            reason_code=reason_code,
            signal=None,
            requested_by="runner_fixture",
            duration_seconds=0.1,
        )

    # --------------------------------------------------------------- recovery
    def _reconcile_evidence(self) -> list[dict]:
        actions: list[dict] = []
        runs = {run["run_uid"]: run for run in self.store.get_runs()}
        reservations = {row["run_uid"]: row for row in self.store.get_reservations()}
        for attempt in self.store.get_attempts():
            if attempt["status"] != "starting":
                continue
            run = runs.get(attempt["run_uid"])
            if run is None or run["status"] not in {"reserved", "running"}:
                continue
            evidence_path = Path(run["run_dir_relpath"])
            if not evidence_path.is_absolute():
                evidence_path = self.profile.runs_root / evidence_path
            evidence_path = evidence_path / "PROCESS_STARTING.json"
            if not evidence_path.exists():
                continue
            try:
                evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
                pid = int(evidence["pid"])
                boot_id = str(evidence["boot_id"])
                ticks = int(evidence["process_start_ticks"])
                command_sha = str(evidence["command_sha256"])
                token = str(evidence["token"])
                if evidence.get("run_uid") != run["run_uid"] or evidence.get(
                    "attempt_uid"
                ) != attempt["attempt_uid"]:
                    raise ValueError("process evidence scope mismatch")
            except Exception as exc:  # noqa: BLE001
                self.store.record_runtime_failure(
                    run_uid=run["run_uid"],
                    attempt_uid=attempt["attempt_uid"],
                    code="PROCESS_EVIDENCE_INVALID",
                    message=f"could not parse PROCESS_STARTING.json: {exc}",
                    diagnostics_dir=self.profile.control_root / "runtime_failures",
                )
                actions.append(
                    {
                        "run_uid": run["run_uid"],
                        "attempt_uid": attempt["attempt_uid"],
                        "action": "evidence_invalid",
                        "code": "PROCESS_EVIDENCE_INVALID",
                    }
                )
                continue

            state = _process_state(pid, boot_id, ticks)
            if state == "live":
                try:
                    self.store.attach_process_evidence(
                        run_uid=run["run_uid"],
                        attempt_uid=attempt["attempt_uid"],
                        pid=pid,
                        boot_id=boot_id,
                        process_start_ticks=ticks,
                        mark_running=False,
                    )
                    self.store.start_prepared_attempt(
                        run_uid=run["run_uid"],
                        attempt_uid=attempt["attempt_uid"],
                        token=token,
                        pid=pid,
                        command_sha256=command_sha,
                        boot_id=boot_id,
                        process_start_ticks=ticks,
                    )
                    actions.append(
                        {
                            "run_uid": run["run_uid"],
                            "attempt_uid": attempt["attempt_uid"],
                            "action": "adopted_live_process",
                            "code": "LIVE_PROCESS_NOT_KILLED",
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    self.store.record_runtime_failure(
                        run_uid=run["run_uid"],
                        attempt_uid=attempt["attempt_uid"],
                        code="LIVE_PROCESS_ADOPT_FAILED",
                        message=str(exc),
                        diagnostics_dir=self.profile.control_root / "runtime_failures",
                    )
                    actions.append(
                        {
                            "run_uid": run["run_uid"],
                            "attempt_uid": attempt["attempt_uid"],
                            "action": "adopt_failed",
                            "code": "LIVE_PROCESS_ADOPT_FAILED",
                        }
                    )
            elif state == "dead":
                # The evidence proves a process was launched even though the
                # attempt_started transaction did not commit.  Mark it running
                # so store recovery classifies it as interrupted, not
                # failed_before_start.
                self.store.attach_process_evidence(
                    run_uid=run["run_uid"],
                    attempt_uid=attempt["attempt_uid"],
                    pid=pid,
                    boot_id=boot_id,
                    process_start_ticks=ticks,
                    mark_running=True,
                )
                actions.append(
                    {
                        "run_uid": run["run_uid"],
                        "attempt_uid": attempt["attempt_uid"],
                        "action": "evidence_dead",
                        "code": "RUN_INTERRUPTED",
                    }
                )
            else:
                self.store.attach_process_evidence(
                    run_uid=run["run_uid"],
                    attempt_uid=attempt["attempt_uid"],
                    pid=pid,
                    boot_id=boot_id,
                    process_start_ticks=ticks,
                    mark_running=True,
                )
                actions.append(
                    {
                        "run_uid": run["run_uid"],
                        "attempt_uid": attempt["attempt_uid"],
                        "action": "evidence_unknown",
                        "code": "PROCESS_STATE_UNKNOWN",
                    }
                )
        return actions

    def recover(self) -> dict:
        reconciled = self._reconcile_evidence()
        recovery = self.store.recover_after_crash()
        return {
            "reconciled": reconciled,
            "recovery": recovery,
            "auto_kill": False,
            "auto_restart": False,
        }

    def close(self) -> None:
        for handle in list(self.handles.values()):
            handle.terminate()
        self.handles.clear()
