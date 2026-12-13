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
import signal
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


# The child registers its PID identity and then waits at a gate.  The parent
# can therefore record durable evidence before the child enters computation.
# This is deliberately self-contained: it imports no project modules.
_HANDSHAKE_CHILD_CODE = r"""
import json
import os
import sys
import time

reg_path, go_path, timeout_s, sleep_s = (
    sys.argv[1],
    sys.argv[2],
    float(sys.argv[3]),
    float(sys.argv[4]),
)
pid = os.getpid()
try:
    raw = open("/proc/%d/stat" % pid, encoding="utf-8").read()
    ticks = int(raw.rsplit(")", 1)[1].split()[19])
except Exception:
    ticks = -1
try:
    boot_id = open("/proc/sys/kernel/random/boot_id", encoding="utf-8").read().strip()
except Exception:
    boot_id = "unknown"
payload = {
    "schema_version": "1.0",
    "run_uid": os.environ["T14_RUN_UID"],
    "attempt_uid": os.environ["T14_ATTEMPT_UID"],
    "launch_nonce": os.environ["T14_LAUNCH_NONCE"],
    "token_sha256": os.environ["T14_TOKEN_SHA256"],
    "command_sha256": os.environ["T14_COMMAND_SHA256"],
    "pid": pid,
    "boot_id": boot_id,
    "process_start_ticks": ticks,
    "registered_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
}
tmp_path = reg_path + ".tmp-" + str(pid)
with open(tmp_path, "w", encoding="utf-8") as handle:
    json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
    handle.write("\n")
    handle.flush()
    os.fsync(handle.fileno())
os.replace(tmp_path, reg_path)
dirfd = os.open(os.path.dirname(reg_path), os.O_RDONLY)
try:
    os.fsync(dirfd)
finally:
    os.close(dirfd)
deadline = time.time() + timeout_s
while not os.path.exists(go_path):
    if time.time() > deadline:
        sys.exit(75)
    time.sleep(0.01)
time.sleep(sleep_s)
"""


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


def _create_gate_once(path: Path) -> bool:
    """Publish a launch gate without ever replacing an existing one.

    A plain ``os.replace`` can overwrite a gate that another recovery process
    already published.  The hard-link step is atomic and exclusive: exactly one
    caller can make the gate visible, and every other caller observes the
    existing file.  The gate content is durable before it becomes visible.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{uuid7()}")
    try:
        with tmp.open("wb") as handle:
            handle.write(b"go\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:
            return False
        dirfd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
        return True
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


def _read_proc_cmdline(pid: int) -> list[str] | None:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return None
    return [part.decode("utf-8", errors="replace") for part in raw.split(b"\0") if part]


def _read_proc_environ(pid: int) -> dict[str, str] | None:
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return None
    values: dict[str, str] = {}
    for part in raw.split(b"\0"):
        if not part or b"=" not in part:
            continue
        key, value = part.split(b"=", 1)
        values[key.decode("utf-8", errors="replace")] = value.decode(
            "utf-8", errors="replace"
        )
    return values


def _verify_process_identity(
    *,
    pid: int | None,
    boot_id: str | None,
    process_start_ticks: int | None,
    run_uid: str | None = None,
    attempt_uid: str | None = None,
    launch_nonce: str | None = None,
    token_sha256: str | None = None,
    command_sha256: str | None = None,
    expected_command: list[str] | tuple[str, ...] | None = None,
) -> tuple[bool, str]:
    """Verify a PID against durable boot/start/launch identity.

    A PID number alone is never evidence.  For a handshake child, the run UID,
    attempt UID and launch nonce must all be present in argv and the launch
    environment must match the durable token/command hashes.  For a plain
    fixture child, the complete expected argv is compared instead.
    """
    if _process_state(pid, boot_id, process_start_ticks) != "live":
        return False, "process_not_live"
    assert isinstance(pid, int)
    args = _read_proc_cmdline(pid)
    if args is None:
        return False, "cmdline_unreadable"
    if expected_command is not None and args != list(expected_command):
        return False, "command_mismatch"
    launch_values = (run_uid, attempt_uid, launch_nonce)
    if any(value is not None for value in launch_values):
        if not all(isinstance(value, str) and value for value in launch_values):
            return False, "launch_identity_incomplete"
        if not all(value in args for value in launch_values):
            return False, "launch_identity_mismatch"
        environment = _read_proc_environ(pid)
        if environment is None:
            return False, "environ_unreadable"
        expected_environment = {
            "T14_RUN_UID": run_uid,
            "T14_ATTEMPT_UID": attempt_uid,
            "T14_LAUNCH_NONCE": launch_nonce,
        }
        if token_sha256 is not None:
            expected_environment["T14_TOKEN_SHA256"] = token_sha256
        if command_sha256 is not None:
            expected_environment["T14_COMMAND_SHA256"] = command_sha256
        for key, expected in expected_environment.items():
            if environment.get(key) != expected:
                return False, f"launch_environment_mismatch:{key}"
    return True, "verified"


def terminate_verified_process(
    *,
    pid: int | None,
    boot_id: str | None,
    process_start_ticks: int | None,
    run_uid: str | None = None,
    attempt_uid: str | None = None,
    launch_nonce: str | None = None,
    token_sha256: str | None = None,
    command_sha256: str | None = None,
    expected_command: list[str] | tuple[str, ...] | None = None,
    grace_seconds: float = 1.0,
    kill_seconds: float = 2.0,
) -> dict:
    """Terminate only a fully verified process, using a pidfd when available.

    If identity cannot be verified, or pidfd support is unavailable, no signal
    is sent by this helper.  Callers that own a direct ``Popen`` child may make
    a separate, explicit fallback decision after inspecting this result.
    """
    if not isinstance(pid, int) or pid <= 0:
        return {"terminated": False, "reason": "missing_pid", "identity_verified": False}
    if not hasattr(os, "pidfd_open") or not hasattr(signal, "pidfd_send_signal"):
        verified, reason = _verify_process_identity(
            pid=pid,
            boot_id=boot_id,
            process_start_ticks=process_start_ticks,
            run_uid=run_uid,
            attempt_uid=attempt_uid,
            launch_nonce=launch_nonce,
            token_sha256=token_sha256,
            command_sha256=command_sha256,
            expected_command=expected_command,
        )
        return {
            "terminated": False,
            "reason": "pidfd_unavailable",
            "identity_verified": verified,
            "identity_reason": reason,
        }
    try:
        pidfd = os.pidfd_open(pid, 0)
    except AttributeError:
        verified, reason = _verify_process_identity(
            pid=pid,
            boot_id=boot_id,
            process_start_ticks=process_start_ticks,
            run_uid=run_uid,
            attempt_uid=attempt_uid,
            launch_nonce=launch_nonce,
            token_sha256=token_sha256,
            command_sha256=command_sha256,
            expected_command=expected_command,
        )
        return {
            "terminated": False,
            "reason": "pidfd_unavailable",
            "identity_verified": verified,
            "identity_reason": reason,
        }
    except OSError as exc:
        verified, reason = _verify_process_identity(
            pid=pid,
            boot_id=boot_id,
            process_start_ticks=process_start_ticks,
            run_uid=run_uid,
            attempt_uid=attempt_uid,
            launch_nonce=launch_nonce,
            token_sha256=token_sha256,
            command_sha256=command_sha256,
            expected_command=expected_command,
        )
        return {
            "terminated": False,
            "reason": f"pidfd_open_failed:{exc.errno}",
            "identity_verified": verified,
            "identity_reason": reason,
        }
    try:
        verified, reason = _verify_process_identity(
            pid=pid,
            boot_id=boot_id,
            process_start_ticks=process_start_ticks,
            run_uid=run_uid,
            attempt_uid=attempt_uid,
            launch_nonce=launch_nonce,
            token_sha256=token_sha256,
            command_sha256=command_sha256,
            expected_command=expected_command,
        )
        if not verified:
            return {
                "terminated": False,
                "reason": reason,
                "identity_verified": False,
            }
        try:
            signal.pidfd_send_signal(pidfd, signal.SIGTERM)
        except ProcessLookupError:
            return {
                "terminated": True,
                "signal": "already_gone",
                "identity_verified": True,
            }
        deadline = time.monotonic() + max(0.0, float(grace_seconds))
        while time.monotonic() < deadline:
            if _process_state(pid, boot_id, process_start_ticks) != "live":
                return {
                    "terminated": True,
                    "signal": "SIGTERM",
                    "identity_verified": True,
                }
            time.sleep(0.02)
        try:
            signal.pidfd_send_signal(pidfd, signal.SIGKILL)
        except ProcessLookupError:
            return {
                "terminated": True,
                "signal": "SIGKILL_after_exit",
                "identity_verified": True,
            }
        deadline = time.monotonic() + max(0.0, float(kill_seconds))
        while time.monotonic() < deadline:
            if _process_state(pid, boot_id, process_start_ticks) != "live":
                return {
                    "terminated": True,
                    "signal": "SIGKILL",
                    "identity_verified": True,
                }
            time.sleep(0.02)
        return {
            "terminated": False,
            "reason": "still_live_after_sigkill",
            "identity_verified": True,
        }
    finally:
        os.close(pidfd)


@dataclass
class FakeProcessHandle:
    pid: int
    boot_id: str
    process_start_ticks: int
    command_sha256: str
    process: subprocess.Popen
    command: list[str] = field(default_factory=list)
    registration_path: Path | None = None
    go_path: Path | None = None
    launch_nonce: str | None = None
    run_uid: str | None = None
    attempt_uid: str | None = None
    token_sha256: str | None = None

    def is_alive(self) -> bool:
        return self.process.poll() is None and _process_state(
            self.pid, self.boot_id, self.process_start_ticks
        ) == "live"

    def terminate(self, timeout: float = 5.0) -> None:
        if self.process.poll() is not None:
            return
        result = terminate_verified_process(
            pid=self.pid,
            boot_id=self.boot_id,
            process_start_ticks=self.process_start_ticks,
            run_uid=self.run_uid,
            attempt_uid=self.attempt_uid,
            launch_nonce=self.launch_nonce,
            token_sha256=self.token_sha256,
            command_sha256=self.command_sha256,
            expected_command=None if self.launch_nonce else self.command,
            grace_seconds=min(1.0, float(timeout)),
            kill_seconds=min(2.0, float(timeout)),
        )
        if result.get("terminated"):
            try:
                self.process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                pass
            return
        # A direct Popen child cannot have its PID reused before it is reaped.
        # This fallback is therefore only used when pidfd is unavailable and
        # the full identity check already succeeded.
        if result.get("reason") == "pidfd_unavailable" and result.get("identity_verified"):
            try:
                self.process.terminate()
            except ProcessLookupError:
                return
        try:
            self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if result.get("reason") == "pidfd_unavailable" and result.get("identity_verified"):
                self.process.kill()
                self.process.wait(timeout=timeout)

    def wait_for_registration(self, timeout: float = 5.0) -> dict:
        if self.registration_path is None:
            raise RunnerFault("handshake registration path is missing")
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.registration_path.is_file():
                try:
                    payload = json.loads(self.registration_path.read_text(encoding="utf-8"))
                except Exception as exc:  # noqa: BLE001
                    raise RunnerFault(f"could not parse launch registration: {exc}") from exc
                if payload.get("launch_nonce") != self.launch_nonce:
                    raise RunnerFault("launch registration nonce mismatch")
                return payload
            if self.process.poll() is not None:
                raise RunnerFault("child exited before writing launch registration")
            time.sleep(0.01)
        raise RunnerFault("timed out waiting for launch registration")

    def release_launch_gate(self) -> None:
        if self.go_path is not None:
            _create_gate_once(self.go_path)


class FakeProcessLauncher:
    """A harmless local process used in place of SWIFT."""

    def __init__(self, *, sleep_seconds: int = 300) -> None:
        self.sleep_seconds = int(sleep_seconds)

    def command(self) -> list[str]:
        return [sys.executable, "-c", f"import time; time.sleep({self.sleep_seconds})"]

    def launch(
        self,
        *,
        registration_path: Path | None = None,
        go_path: Path | None = None,
        launch_nonce: str | None = None,
        run_uid: str | None = None,
        attempt_uid: str | None = None,
        token_sha256: str | None = None,
        command_sha256: str | None = None,
        handshake_timeout_seconds: float = 30.0,
    ) -> FakeProcessHandle:
        command = self.command()
        if registration_path is not None and go_path is not None and launch_nonce is not None:
            if (
                run_uid is None
                or attempt_uid is None
                or token_sha256 is None
                or command_sha256 is None
            ):
                raise RunnerFault(
                    "handshake launch requires run_uid, attempt_uid, token_sha256, "
                    "and command_sha256"
                )
            env = os.environ.copy()
            env.update(
                {
                    "T14_RUN_UID": run_uid,
                    "T14_ATTEMPT_UID": attempt_uid,
                    "T14_LAUNCH_NONCE": launch_nonce,
                    "T14_TOKEN_SHA256": token_sha256,
                    "T14_COMMAND_SHA256": command_sha256,
                }
            )
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    _HANDSHAKE_CHILD_CODE,
                    str(registration_path),
                    str(go_path),
                    str(float(handshake_timeout_seconds)),
                    str(float(self.sleep_seconds)),
                    run_uid,
                    attempt_uid,
                    launch_nonce,
                ],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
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
            registration_path=registration_path,
            go_path=go_path,
            launch_nonce=launch_nonce,
            run_uid=run_uid,
            attempt_uid=attempt_uid,
            token_sha256=token_sha256,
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
            return
        mode = os.environ.get("T14_RUNNER_FAULT_MODE")
        if mode == "kill":
            os.kill(os.getpid(), signal.SIGKILL)
        if mode == "exit":
            os._exit(137)
        if mode == "raise":
            raise RunnerFault(f"injected runner fault at {point}")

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
        command = self.launcher.command()
        command_sha = _sha256_bytes(
            json.dumps(command, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
        launch_nonce = uuid7()
        intent = {
            "schema_version": "1.0",
            "run_uid": prepared.run_uid,
            "attempt_uid": prepared.attempt_uid,
            "attempt_no": prepared.attempt_no,
            "launch_nonce": launch_nonce,
            "command_sha256": command_sha,
            "recorded_utc": _utc_now(),
            "launcher": "fake_runner_sleep",
        }
        intent_bytes = (
            json.dumps(intent, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
            + b"\n"
        )
        _atomic_write(prepared.run_dir / "LAUNCH_INTENT.json", intent_bytes)
        self.store.record_launch_intent(
            run_uid=prepared.run_uid,
            attempt_uid=prepared.attempt_uid,
            token=prepared.token,
            command_sha256=command_sha,
            launch_intent_sha256=_sha256_bytes(intent_bytes),
            launch_nonce=launch_nonce,
        )
        self._fault("after_launch_intent")
        handle = self.launcher.launch(
            registration_path=prepared.run_dir / "PROCESS_REGISTRATION.json",
            go_path=prepared.run_dir / "LAUNCH_GO",
            launch_nonce=launch_nonce,
            run_uid=prepared.run_uid,
            attempt_uid=prepared.attempt_uid,
            token_sha256=_sha256_bytes(prepared.token.encode("utf-8")),
            command_sha256=command_sha,
        )
        self.handles[prepared.run_uid] = handle
        self._fault("after_process_create")
        pid = handle.pid
        boot_id = handle.boot_id
        process_start_ticks = handle.process_start_ticks
        if handle.registration_path is not None:
            registration = handle.wait_for_registration()
            if (
                registration.get("run_uid") != prepared.run_uid
                or registration.get("attempt_uid") != prepared.attempt_uid
                or registration.get("command_sha256") != command_sha
                or int(registration.get("pid", -1)) != handle.pid
            ):
                raise RunnerFault("launch registration scope mismatch")
            pid = int(registration["pid"])
            boot_id = str(registration["boot_id"])
            process_start_ticks = int(registration["process_start_ticks"])
        evidence = {
            "schema_version": "1.0",
            "run_uid": prepared.run_uid,
            "attempt_uid": prepared.attempt_uid,
            "attempt_no": prepared.attempt_no,
            "token": prepared.token,
            "pid": pid,
            "boot_id": boot_id,
            "process_start_ticks": process_start_ticks,
            "command_sha256": command_sha,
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
            pid=pid,
            command_sha256=command_sha,
            boot_id=boot_id,
            process_start_ticks=process_start_ticks,
        )
        self._fault("before_launch_go")
        handle.release_launch_gate()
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
    def _discover_launch_process(
        self, *, run_uid: str, attempt_uid: str, launch_nonce: str
    ) -> dict:
        """Find a live handshake child when its registration file is missing.

        The child carries the run/attempt/nonce in argv specifically so a
        crash between process creation and evidence write does not make the
        launch invisible.  Matching all three values is deliberate; a bare PID
        is never trusted.  Multiple matches are reported as ambiguous and must
        never be reduced to the first PID encountered.
        """
        proc = Path("/proc")
        if not proc.is_dir():
            return {"status": "unavailable", "matches": []}
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
        matches: list[dict] = []
        for entry in proc.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                raw = (entry / "cmdline").read_bytes()
            except OSError:
                continue
            args = [part.decode("utf-8", errors="replace") for part in raw.split(b"\0") if part]
            if run_uid not in args or attempt_uid not in args or launch_nonce not in args:
                continue
            pid = int(entry.name)
            ticks = _process_start_ticks(pid)
            if ticks is None or _process_state(pid, boot_id, ticks) != "live":
                continue
            matches.append(
                {
                    "pid": pid,
                    "boot_id": boot_id,
                    "process_start_ticks": ticks,
                    "command_sha256": None,
                }
            )
            if len(matches) > 1:
                return {
                    "status": "ambiguous",
                    "matches": matches,
                    "reason": "multiple_proc_matches",
                }
        if not matches:
            return {"status": "none", "matches": []}
        return {
            "status": "unique",
            "pid": matches[0]["pid"],
            "boot_id": matches[0]["boot_id"],
            "process_start_ticks": matches[0]["process_start_ticks"],
            "command_sha256": None,
            "matches": matches,
        }

    def _reconcile_running_attempt(
        self,
        *,
        attempt: dict,
        run: dict,
        reservation: dict | None,
        run_dir: Path,
        gate_path: Path,
    ) -> list[dict]:
        """Release a missing gate only for a fully verified running process.

        The SQLite running commit can succeed immediately before ``LAUNCH_GO``
        is created.  Recovery may close that window only after re-checking the
        durable PID, boot ID, start ticks, argv launch identity, and launch
        environment.  A live but unverified process is quarantined without a
        gate, kill, or replacement attempt.
        """
        actions: list[dict] = []

        def quarantine(code: str, message: str) -> None:
            result = self.store.quarantine_attempt(
                run_uid=run["run_uid"],
                attempt_uid=attempt["attempt_uid"],
                code=code,
                message=message,
            )
            actions.append(
                {
                    "run_uid": run["run_uid"],
                    "attempt_uid": attempt["attempt_uid"],
                    "action": "quarantined_running_identity",
                    "code": code,
                    "changed": bool(result.get("changed")),
                }
            )

        if reservation is None:
            quarantine(
                "PROCESS_RESERVATION_MISSING",
                "running attempt has no reservation; gate cannot be verified",
            )
            return actions
        pid = attempt["pid"]
        boot_id = attempt["boot_id"]
        ticks = attempt["process_start_ticks"]
        if not isinstance(pid, int) or pid <= 0 or not boot_id or ticks is None:
            quarantine(
                "PROCESS_IDENTITY_MISSING",
                "running attempt lacks durable PID, boot ID, or start ticks",
            )
            return actions
        state = _process_state(pid, boot_id, ticks)
        if state != "live":
            actions.append(
                {
                    "run_uid": run["run_uid"],
                    "attempt_uid": attempt["attempt_uid"],
                    "action": "running_process_not_live",
                    "code": "RUN_INTERRUPTED" if state == "dead" else "PROCESS_STATE_UNKNOWN",
                }
            )
            return actions

        token = reservation["token"]
        token_sha256 = _sha256_bytes(str(token).encode("utf-8"))
        evidence_error: Exception | None = None
        for filename in ("PROCESS_STARTING.json", "PROCESS_REGISTRATION.json"):
            candidate = run_dir / filename
            if not candidate.exists():
                continue
            try:
                payload = json.loads(candidate.read_text(encoding="utf-8"))
                if payload.get("run_uid") != run["run_uid"] or payload.get(
                    "attempt_uid"
                ) != attempt["attempt_uid"]:
                    raise ValueError("process evidence scope mismatch")
                if str(payload.get("command_sha256")) != str(attempt["command_sha256"]):
                    raise ValueError("process evidence command_sha256 mismatch")
                if int(payload.get("pid", -1)) != pid:
                    raise ValueError("process evidence PID mismatch")
                if str(payload.get("boot_id")) != str(boot_id):
                    raise ValueError("process evidence boot ID mismatch")
                if int(payload.get("process_start_ticks", -1)) != int(ticks):
                    raise ValueError("process evidence start ticks mismatch")
                if filename == "PROCESS_STARTING.json":
                    if str(payload.get("token")) != str(token):
                        raise ValueError("process evidence reservation token mismatch")
                else:
                    if payload.get("token_sha256") != token_sha256:
                        raise ValueError("registration token hash mismatch")
                    if attempt.get("launch_nonce") != payload.get("launch_nonce"):
                        raise ValueError("registration launch nonce mismatch")
            except Exception as exc:  # noqa: BLE001
                evidence_error = exc
            break
        if evidence_error is not None:
            quarantine(
                "PROCESS_EVIDENCE_INVALID",
                f"running attempt evidence is not trustworthy: {evidence_error}",
            )
            return actions

        verified, reason = _verify_process_identity(
            pid=pid,
            boot_id=boot_id,
            process_start_ticks=ticks,
            run_uid=run["run_uid"],
            attempt_uid=attempt["attempt_uid"],
            launch_nonce=attempt.get("launch_nonce"),
            token_sha256=token_sha256,
            command_sha256=attempt["command_sha256"],
        )
        if not verified:
            quarantine(
                "PROCESS_IDENTITY_UNVERIFIED",
                f"running process identity could not be verified: {reason}",
            )
            return actions
        created = _create_gate_once(gate_path)
        actions.append(
            {
                "run_uid": run["run_uid"],
                "attempt_uid": attempt["attempt_uid"],
                "action": "released_gate_for_running",
                "code": "LIVE_PROCESS_NOT_KILLED",
                "gate_created": created,
                "identity": reason,
            }
        )
        return actions

    def _reconcile_evidence(self) -> list[dict]:
        actions: list[dict] = []
        runs = {run["run_uid"]: run for run in self.store.get_runs()}
        reservations = {row["run_uid"]: row for row in self.store.get_reservations()}
        for attempt in self.store.get_attempts():
            if attempt["status"] not in {"starting", "running"}:
                continue
            run = runs.get(attempt["run_uid"])
            if run is None or run["status"] not in {"reserved", "running"}:
                continue
            run_dir = Path(run["run_dir_relpath"])
            if not run_dir.is_absolute():
                run_dir = self.profile.runs_root / run_dir
            reservation = reservations.get(run["run_uid"])
            token = reservation["token"] if reservation is not None else None
            gate_path = run_dir / "LAUNCH_GO"
            if attempt["status"] == "running":
                if gate_path.exists():
                    # The normal launch path already released this gate.  Do
                    # not re-open it; store recovery owns the live/dead result.
                    continue
                actions.extend(
                    self._reconcile_running_attempt(
                        attempt=attempt,
                        run=run,
                        reservation=reservation,
                        run_dir=run_dir,
                        gate_path=gate_path,
                    )
                )
                continue
            evidence = None
            evidence_source = None
            evidence_error = None
            for filename in ("PROCESS_STARTING.json", "PROCESS_REGISTRATION.json"):
                candidate = run_dir / filename
                if not candidate.exists():
                    continue
                try:
                    payload = json.loads(candidate.read_text(encoding="utf-8"))
                    pid = int(payload["pid"])
                    boot_id = str(payload["boot_id"])
                    ticks = int(payload["process_start_ticks"])
                    command_sha = str(
                        payload.get("command_sha256") or attempt["command_sha256"]
                    )
                    if payload.get("run_uid") != run["run_uid"] or payload.get(
                        "attempt_uid"
                    ) != attempt["attempt_uid"]:
                        raise ValueError("process evidence scope mismatch")
                    if command_sha != attempt["command_sha256"]:
                        raise ValueError("process evidence command_sha256 mismatch")
                    if filename == "PROCESS_STARTING.json":
                        if reservation is None or str(payload["token"]) != token:
                            raise ValueError("process evidence reservation token mismatch")
                    else:
                        if reservation is None:
                            raise ValueError("registration has no reservation")
                        expected_token_sha = _sha256_bytes(reservation["token"].encode("utf-8"))
                        if payload.get("token_sha256") != expected_token_sha:
                            raise ValueError("registration token hash mismatch")
                        if attempt.get("launch_nonce") != payload.get("launch_nonce"):
                            raise ValueError("registration launch nonce mismatch")
                    evidence = payload
                    evidence_source = filename
                    break
                except Exception as exc:  # noqa: BLE001
                    evidence_error = exc
            if evidence is None:
                if attempt["launch_intent_utc"] is not None and attempt.get("launch_nonce"):
                    discovered = self._discover_launch_process(
                        run_uid=run["run_uid"],
                        attempt_uid=attempt["attempt_uid"],
                        launch_nonce=str(attempt["launch_nonce"]),
                    )
                    if discovered.get("status") == "ambiguous":
                        self.store.quarantine_attempt(
                            run_uid=run["run_uid"],
                            attempt_uid=attempt["attempt_uid"],
                            code="PROCESS_LAUNCH_AMBIGUOUS_MULTIPLE",
                            message=(
                                "multiple live processes matched the durable launch "
                                "identity; no PID was adopted and no gate was released"
                            ),
                        )
                        actions.append(
                            {
                                "run_uid": run["run_uid"],
                                "attempt_uid": attempt["attempt_uid"],
                                "action": "quarantined_multiple_proc_matches",
                                "code": "PROCESS_LAUNCH_AMBIGUOUS_MULTIPLE",
                                "match_count": len(discovered.get("matches", [])),
                            }
                        )
                        continue
                    if discovered.get("status") == "unique":
                        evidence = discovered
                        evidence_source = "proc_scan"
                        pid = int(discovered["pid"])
                        boot_id = str(discovered["boot_id"])
                        ticks = int(discovered["process_start_ticks"])
                        command_sha = attempt["command_sha256"]
                if evidence_error is not None:
                    self.store.record_runtime_failure(
                        run_uid=run["run_uid"],
                        attempt_uid=attempt["attempt_uid"],
                        code="PROCESS_EVIDENCE_INVALID",
                        message=f"could not parse launch evidence: {evidence_error}",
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
                if evidence is None:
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
                    # A handshaken child is waiting before computation.  After
                    # durable adoption, release it; otherwise the adopted child
                    # would remain gated forever.
                    gate_path = run_dir / "LAUNCH_GO"
                    _create_gate_once(gate_path)
                    actions.append(
                        {
                            "run_uid": run["run_uid"],
                            "attempt_uid": attempt["attempt_uid"],
                            "action": "adopted_live_process",
                            "code": "LIVE_PROCESS_NOT_KILLED",
                            "evidence": evidence_source,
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
