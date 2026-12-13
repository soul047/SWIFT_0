#!/usr/bin/env python3
"""T13 isolated filesystem semantics probe.

This script is intentionally conservative. It only writes inside a dedicated
`T13_SCRATCH` directory and refuses roots that look like project, registry,
RUN_DIR, or scientific-data locations. It does not run SWIFT, touch Supabase,
or modify existing RUN_DIRs.

The probe records filesystem behavior; it does not prove power-loss durability.
A successful fsync/flock/rename observation is not a hardware crash test.

Usage (do not run the write test on the user PC without separate approval):

  python3 GPT/scripts/t13/t13_fs_semantics.py \
      --root "$HOME/T13_SCRATCH" \
      --label ext4 \
      --output "$HOME/T13_reports/t13_fs_ext4.json"

  python3 GPT/scripts/t13/t13_fs_semantics.py \
      --root /mnt/d/SWIFT_DATA/T13_SCRATCH \
      --label drvfs \
      --output "$HOME/T13_reports/t13_fs_drvfs.json"
"""

from __future__ import annotations

import argparse
import ctypes
import errno
import fcntl
import hashlib
import json
import os
import platform
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = "t13.fs_semantics.v1"
MIB = 1024 * 1024
DEFAULT_PERF_MIB = 64
DEFAULT_MAX_TOTAL_MIB = 256
FIXED_OVERHEAD_MIB = 32
MIN_FREE_HEADROOM_MIB = 64
MAX_PERF_MIB = 224
MAX_ALLOWED_TOTAL_MIB = 512
CHILD_LOCK_TIMEOUT_SECONDS = 15

PROTECTED_COMPONENTS = {
    "SWIFT",
    "SWIFT_0",
    "RUNS_ROOT",
    "registry",
    "DemoImpactRun3",
    "DemoImpactRun4",
}
PROTECTED_PREFIXES = ("DemoImpactRun",)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def utc_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def errno_name(exc: BaseException) -> str | None:
    if isinstance(exc, OSError) and exc.errno is not None:
        return errno.errorcode.get(exc.errno, str(exc.errno))
    return None


def json_safe(value):
    if isinstance(value, Path):
        return value.name
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    return value


def write_new_file(path: Path, data: bytes, mode: int = 0o600) -> None:
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
    try:
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError(errno.EIO, "short write")
            view = view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)


def read_bytes(path: Path) -> bytes:
    with path.open("rb") as fh:
        return fh.read()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(MIB), b""):
            h.update(chunk)
    return h.hexdigest()


def deterministic_bytes(size: int, seed: bytes = b"t13-fs-semantics") -> bytes:
    block = hashlib.sha256(seed).digest() * 32
    return (block * ((size + len(block) - 1) // len(block)))[:size]


def child_flock_test(lock_path: Path, use_lockf: bool = False) -> dict:
    code = r"""
import errno
import fcntl
import json
import os
import sys

path = sys.argv[1]
use_lockf = sys.argv[2] == "1"
fd = os.open(path, os.O_RDWR)
try:
    op = fcntl.LOCK_EX | fcntl.LOCK_NB
    if use_lockf:
        fcntl.lockf(fd, op)
    else:
        fcntl.flock(fd, op)
    print(json.dumps({"locked": True, "errno": None, "errno_name": None}))
except OSError as exc:
    print(json.dumps({
        "locked": False,
        "errno": exc.errno,
        "errno_name": errno.errorcode.get(exc.errno, str(exc.errno)),
    }))
finally:
    os.close(fd)
"""
    proc = subprocess.Popen(
        [sys.executable, "-c", code, str(lock_path), "1" if use_lockf else "0"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=CHILD_LOCK_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        stdout, stderr = proc.communicate()
    finally:
        if proc.poll() is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            proc.wait()

    if timed_out:
        return {
            "locked": None,
            "errno": None,
            "errno_name": None,
            "timeout": True,
            "timeout_seconds": CHILD_LOCK_TIMEOUT_SECONDS,
            "child_returncode": proc.returncode,
            "child_stderr": stderr.strip()[-500:],
        }
    if proc.returncode != 0:
        return {
            "locked": None,
            "errno": None,
            "errno_name": None,
            "timeout": False,
            "child_returncode": proc.returncode,
            "child_stderr": stderr.strip()[-500:],
        }
    lines = [line for line in stdout.splitlines() if line.strip()]
    if not lines:
        return {"locked": None, "errno": None, "errno_name": None, "timeout": False, "child_stdout": ""}
    try:
        result = json.loads(lines[-1])
        result["timeout"] = False
        return result
    except json.JSONDecodeError:
        return {
            "locked": None,
            "errno": None,
            "errno_name": None,
            "timeout": False,
            "child_stdout": lines[-1][-500:],
        }


def mount_info(root: Path) -> dict:
    try:
        out = subprocess.check_output(
            ["findmnt", "-T", str(root), "-n", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        ).strip()
        parts = out.split(None, 3)
        if len(parts) >= 4:
            return {
                "target": parts[0],
                "source": parts[1],
                "fstype": parts[2],
                "options": parts[3],
                "method": "findmnt",
            }
        return {"raw": out, "method": "findmnt"}
    except Exception as exc:  # noqa: BLE001 - diagnostic fallback
        return {"method": "unavailable", "error": str(exc), "errno_name": errno_name(exc)}


def statvfs_info(path: Path) -> dict:
    st = os.statvfs(path)
    return {
        "fragment_size": st.f_frsize,
        "blocks": st.f_blocks,
        "blocks_free": st.f_bfree,
        "blocks_available": st.f_bavail,
        "bytes_total": st.f_blocks * st.f_frsize,
        "bytes_free": st.f_bfree * st.f_frsize,
        "bytes_available": st.f_bavail * st.f_frsize,
    }


def tree_bytes(path: Path) -> int:
    """Sum regular-file bytes without following symlinks."""
    total = 0
    try:
        entries = os.scandir(path)
    except OSError:
        return total
    with entries:
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    total += tree_bytes(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue
    return total


def root_identity(root: Path) -> tuple[int, int]:
    st = root.stat()
    return (st.st_dev, st.st_ino)


def validate_root_identity(root: Path, expected: tuple[int, int]) -> None:
    if root.is_symlink():
        raise ValueError("root became a symlink")
    if root.resolve(strict=True) != root:
        raise ValueError("root canonical path changed")
    st = root.stat()
    if (st.st_dev, st.st_ino) != expected:
        raise ValueError("root device/inode changed")


def validate_output_path(raw_output: str, root: Path) -> Path:
    raw = Path(raw_output).expanduser()
    if raw.is_symlink():
        raise ValueError("output must not be a symlink")
    parent = raw.parent
    if not parent.exists() or not parent.is_dir():
        raise ValueError(f"output parent does not exist: {parent}")
    parent = parent.resolve(strict=True)
    output = parent / raw.name
    if output.exists() or output.is_symlink():
        raise ValueError(f"output already exists: {output}")
    if output.parent == root or root in output.parents:
        raise ValueError("output must be outside the T13 scratch root")
    for part in output.parts:
        if part in PROTECTED_COMPONENTS or part.startswith(PROTECTED_PREFIXES):
            raise ValueError(f"output contains protected path component: {part}")
    return output


def write_json_atomic(path: Path, data: dict, run_id: str, *, allow_replace: bool = False) -> None:
    if path.is_symlink() or path.is_dir():
        raise FileExistsError(f"output is not a regular file: {path}")
    if not allow_replace and path.exists():
        raise FileExistsError(f"output already exists: {path}")
    tmp = path.with_name(f".{path.name}.{run_id}.tmp")
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(json_safe(data), fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        if path.is_symlink() or path.is_dir():
            raise FileExistsError(f"output became a non-regular path: {path}")
        if not allow_replace and path.exists():
            raise FileExistsError(f"output appeared before replace: {path}")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def validate_cleanup_target(
    root: Path,
    scratch: Path,
    run_id: str,
    expected_identity: tuple[int, int],
) -> Path:
    validate_root_identity(root, expected_identity)
    if scratch.is_symlink():
        raise ValueError("scratch became a symlink")
    resolved = scratch.resolve(strict=True)
    if resolved != scratch:
        raise ValueError("scratch canonical path changed")
    if resolved == root or resolved.parent != root:
        raise ValueError("scratch is not a direct child of the validated root")
    st = resolved.stat()
    if st.st_uid != os.getuid():
        raise ValueError("scratch owner changed")
    marker = resolved / ".t13_owner.json"
    if marker.is_symlink() or not marker.is_file():
        raise ValueError("owner marker is missing or not a regular file")
    marker_st = marker.stat()
    if marker_st.st_uid != os.getuid():
        raise ValueError("owner marker owner changed")
    marker_data = json.loads(marker.read_text(encoding="utf-8"))
    if marker_data.get("run_id") != run_id or marker_data.get("owner") != "t13_fs_semantics.py":
        raise ValueError("owner marker does not match this run")
    return resolved


def renameat2_noreplace(src: Path, dst: Path) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    func = getattr(libc, "renameat2", None)
    if func is None:
        raise NotImplementedError("renameat2 not exposed by libc")
    func.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    func.restype = ctypes.c_int
    at_fdcwd = -100
    rename_noreplace = 1
    ret = func(at_fdcwd, os.fsencode(src), at_fdcwd, os.fsencode(dst), rename_noreplace)
    if ret != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def validate_root(raw_root: str) -> Path:
    root = Path(raw_root).expanduser()
    if root.is_symlink():
        raise ValueError("root must not be a symlink")
    if not root.exists():
        raise ValueError(f"root does not exist: {root}")
    if not root.is_dir():
        raise ValueError(f"root is not a directory: {root}")
    root = root.resolve(strict=True)
    if root == Path("/") or len(root.parts) < 2:
        raise ValueError("root is too broad")
    if root.name != "T13_SCRATCH" and not root.name.startswith("T13_SCRATCH_"):
        raise ValueError("root basename must be T13_SCRATCH or start with T13_SCRATCH_")
    for part in root.parts:
        if part in PROTECTED_COMPONENTS or part.startswith(PROTECTED_PREFIXES):
            raise ValueError(f"root contains protected path component: {part}")
    return root


def make_marker(scratch: Path, run_id: str, label: str) -> None:
    marker = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "root_label": label,
        "created_utc": utc_now(),
        "owner": "t13_fs_semantics.py",
    }
    write_new_file(
        scratch / ".t13_owner.json",
        json.dumps(marker, sort_keys=True).encode("utf-8"),
        0o600,
    )


def main() -> int:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="T13 isolated filesystem semantics probe")
    parser.add_argument("--root", required=True, help="dedicated T13_SCRATCH directory")
    parser.add_argument("--label", required=True, help="environment label, e.g. ext4 or drvfs")
    parser.add_argument("--output", required=True, help="new JSON output path; must not exist")
    parser.add_argument("--perf-mib", type=int, default=DEFAULT_PERF_MIB)
    parser.add_argument("--max-total-mib", type=int, default=DEFAULT_MAX_TOTAL_MIB)
    parser.add_argument(
        "--host-free-bytes",
        type=int,
        default=None,
        help="actual Windows host free bytes; required for a real PC write test",
    )
    parser.add_argument("--cleanup", action="store_true", help="remove only this run's scratch directory")
    parser.add_argument("--plan", action="store_true", help="validate and print the plan without writing")
    args = parser.parse_args()

    try:
        root = validate_root(args.root)
        root_stat = root_identity(root)
    except Exception as exc:  # noqa: BLE001 - CLI diagnostic
        print(f"T13_ABORT: unsafe or invalid root: {exc}", file=sys.stderr)
        return 2

    if args.perf_mib < 1 or args.perf_mib > MAX_PERF_MIB:
        print(f"T13_ABORT: --perf-mib must be 1..{MAX_PERF_MIB}", file=sys.stderr)
        return 2
    if args.max_total_mib < FIXED_OVERHEAD_MIB + 1 or args.max_total_mib > MAX_ALLOWED_TOTAL_MIB:
        print(
            f"T13_ABORT: --max-total-mib must be {FIXED_OVERHEAD_MIB + 1}..{MAX_ALLOWED_TOTAL_MIB}",
            file=sys.stderr,
        )
        return 2
    estimated_mib = args.perf_mib + FIXED_OVERHEAD_MIB
    if estimated_mib > args.max_total_mib:
        print(
            f"T13_ABORT: estimated {estimated_mib} MiB exceeds --max-total-mib {args.max_total_mib}",
            file=sys.stderr,
        )
        return 2
    estimated_bytes = estimated_mib * MIB
    free_headroom = MIN_FREE_HEADROOM_MIB * MIB
    if args.host_free_bytes is not None:
        if args.host_free_bytes < 0:
            print("T13_ABORT: --host-free-bytes must be non-negative", file=sys.stderr)
            return 2
        if args.host_free_bytes < estimated_bytes + free_headroom:
            print(
                "T13_ABORT: insufficient Windows host free space: "
                f"available={args.host_free_bytes} estimated={estimated_bytes} headroom={free_headroom}",
                file=sys.stderr,
            )
            return 2

    try:
        output = validate_output_path(args.output, root)
    except Exception as exc:  # noqa: BLE001 - CLI diagnostic
        print(f"T13_ABORT: unsafe or invalid output path: {exc}", file=sys.stderr)
        return 2

    vfs = statvfs_info(root)
    if vfs["bytes_available"] < estimated_bytes + free_headroom:
        print(
            "T13_ABORT: insufficient free space: "
            f"available={vfs['bytes_available']} estimated={estimated_bytes} headroom={free_headroom}",
            file=sys.stderr,
        )
        return 2

    plan = {
        "schema_version": SCHEMA_VERSION,
        "status": "PLAN_ONLY" if args.plan else "READY",
        "root_label": args.label,
        "root_basename": root.name,
        "estimated_max_bytes": estimated_bytes,
        "max_total_bytes": args.max_total_mib * MIB,
        "perf_mib": args.perf_mib,
        "available_bytes_before": vfs["bytes_available"],
        "host_free_bytes": args.host_free_bytes,
        "host_free_status": "RECORDED" if args.host_free_bytes is not None else "UNVERIFIED",
        "mount": mount_info(root),
    }
    if args.plan:
        print(json.dumps(json_safe(plan), indent=2, sort_keys=True))
        return 0

    if args.host_free_bytes is None:
        print(
            "T13_WARN: --host-free-bytes not supplied; Windows host free space is UNVERIFIED",
            file=sys.stderr,
        )

    run_id = f"{utc_compact()}-{secrets.token_hex(4)}"
    scratch = Path(tempfile.mkdtemp(prefix=f"run-{run_id}-", dir=root))
    try:
        validate_root_identity(root, root_stat)
        if scratch.parent.resolve(strict=True) != root:
            raise ValueError("scratch parent is not the validated root")
    except Exception as exc:  # noqa: BLE001
        print(f"T13_ABORT: scratch root changed after validation: {exc}", file=sys.stderr)
        return 2
    make_marker(scratch, run_id, args.label)

    tests: list[dict] = []
    notes = [
        "fsync success is not proof of power-loss durability.",
        "Rename atomicity is observed at API level, not proven under power loss.",
        "DrvFs/9p unsupported optional features are recorded as UNSUPPORTED, not silently ignored.",
        "Host free bytes are supplied separately with --host-free-bytes; guest statvfs is not Windows host free space.",
    ]

    def add(
        test_id: str,
        outcome: str,
        detail: str,
        *,
        err: BaseException | None = None,
        extra: dict | None = None,
    ) -> None:
        item = {
            "id": test_id,
            "outcome": outcome,
            "detail": detail,
            "errno": err.errno if isinstance(err, OSError) else None,
            "errno_name": errno_name(err) if err else None,
        }
        if extra:
            item.update(json_safe(extra))
        tests.append(item)

    try:
        # 1. Exclusive create: the second O_CREAT|O_EXCL must not succeed.
        p = scratch / "exclusive_create.txt"
        write_new_file(p, b"exclusive")
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            add("exclusive_create", "PASS", "second O_CREAT|O_EXCL rejected", err=exc)
        else:
            os.close(fd)
            add("exclusive_create", "FAIL", "second O_CREAT|O_EXCL unexpectedly succeeded")
    except Exception as exc:  # noqa: BLE001 - per-test diagnostic
        add("exclusive_create", "ERROR", "unexpected exception", err=exc)

    # 2. Rename to a new path.
    try:
        src = scratch / "rename_new_src.bin"
        dst = scratch / "rename_new_dst.bin"
        payload = deterministic_bytes(1 * MIB)
        write_new_file(src, payload)
        os.rename(src, dst)
        ok = not src.exists() and dst.exists() and read_bytes(dst) == payload
        add(
            "rename_new_path",
            "PASS" if ok else "FAIL",
            "rename to new path preserved bytes" if ok else "rename result was missing or corrupt",
            extra={"sha256": hashlib.sha256(payload).hexdigest()},
        )
    except Exception as exc:  # noqa: BLE001
        add("rename_new_path", "ERROR", "rename to new path failed", err=exc)

    # 3. os.replace over an existing target: record whether overwrite happened.
    try:
        src = scratch / "replace_src.bin"
        dst = scratch / "replace_dst.bin"
        new_payload = deterministic_bytes(1 * MIB, b"replace-new")
        old_payload = b"old-target"
        write_new_file(src, new_payload)
        write_new_file(dst, old_payload)
        os.replace(src, dst)
        after = read_bytes(dst)
        if after == new_payload:
            add("replace_existing", "OBSERVED", "os.replace overwrote existing target", extra={"overwrote_existing": True})
        elif after == old_payload:
            add("replace_existing", "OBSERVED", "os.replace did not replace existing target", extra={"overwrote_existing": False})
        else:
            add("replace_existing", "FAIL", "os.replace produced unexpected bytes")
    except Exception as exc:  # noqa: BLE001
        add("replace_existing", "OBSERVED", "os.replace over existing target raised", err=exc, extra={"overwrote_existing": None})

    # 4. Hardlink and renameat2 no-replace overwrite protection.
    try:
        src = scratch / "protect_src.txt"
        existing = scratch / "protect_existing.txt"
        write_new_file(src, b"new")
        write_new_file(existing, b"keep")
        try:
            os.link(src, existing)
        except FileExistsError as exc:
            add("hardlink_overwrite_protection", "PASS", "hardlink refused existing target", err=exc)
        except OSError as exc:
            if exc.errno in {errno.EPERM, errno.EACCES, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP, errno.EXDEV}:
                add("hardlink_overwrite_protection", "UNSUPPORTED", "hardlink unavailable", err=exc)
            else:
                add("hardlink_overwrite_protection", "ERROR", "hardlink overwrite test failed", err=exc)
        else:
            add("hardlink_overwrite_protection", "FAIL", "hardlink unexpectedly accepted existing target")
    except Exception as exc:  # noqa: BLE001
        add("hardlink_overwrite_protection", "ERROR", "hardlink overwrite test failed", err=exc)

    try:
        src = scratch / "noreplace_src.txt"
        existing = scratch / "noreplace_existing.txt"
        write_new_file(src, b"new")
        write_new_file(existing, b"keep")
        try:
            renameat2_noreplace(src, existing)
        except FileExistsError as exc:
            add("renameat2_noreplace_existing", "PASS", "RENAME_NOREPLACE rejected existing target", err=exc)
        except OSError as exc:
            if exc.errno in {errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP}:
                add("renameat2_noreplace_existing", "UNSUPPORTED", "RENAME_NOREPLACE unavailable", err=exc)
            else:
                add("renameat2_noreplace_existing", "OBSERVED", "RENAME_NOREPLACE raised", err=exc)
        else:
            add("renameat2_noreplace_existing", "FAIL", "RENAME_NOREPLACE unexpectedly overwrote existing target")
    except Exception as exc:  # noqa: BLE001
        add("renameat2_noreplace_existing", "ERROR", "renameat2 test failed", err=exc)

    try:
        src = scratch / "noreplace_new_src.txt"
        dst = scratch / "noreplace_new_dst.txt"
        payload = b"new-target"
        write_new_file(src, payload)
        try:
            renameat2_noreplace(src, dst)
        except OSError as exc:
            if exc.errno in {errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP}:
                add("renameat2_noreplace_new", "UNSUPPORTED", "RENAME_NOREPLACE unavailable", err=exc)
            else:
                add("renameat2_noreplace_new", "ERROR", "RENAME_NOREPLACE new-target failed", err=exc)
        else:
            ok = not src.exists() and dst.exists() and read_bytes(dst) == payload
            add("renameat2_noreplace_new", "PASS" if ok else "FAIL", "RENAME_NOREPLACE new-target result")
    except Exception as exc:  # noqa: BLE001
        add("renameat2_noreplace_new", "ERROR", "renameat2 new-target test failed", err=exc)

    # 5. flock and lockf across a child process.
    for test_id, use_lockf in (("flock_process_lock", False), ("lockf_process_lock", True)):
        try:
            lock_path = scratch / f"{test_id}.lock"
            write_new_file(lock_path, b"")
            fd = os.open(lock_path, os.O_RDWR)
            try:
                op = fcntl.LOCK_EX | fcntl.LOCK_NB
                if use_lockf:
                    fcntl.lockf(fd, op)
                else:
                    fcntl.flock(fd, op)
                blocked = child_flock_test(lock_path, use_lockf=use_lockf)
                if use_lockf:
                    fcntl.lockf(fd, fcntl.LOCK_UN)
                else:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                after_release = child_flock_test(lock_path, use_lockf=use_lockf)
            finally:
                os.close(fd)

            if blocked.get("locked") is True:
                outcome = "FAIL"
                detail = "child acquired lock while parent held it"
            elif blocked.get("locked") is False:
                outcome = "PASS" if after_release.get("locked") is True else "FAIL"
                detail = "child was blocked while parent held lock; release acquisition checked"
            else:
                outcome = "UNSUPPORTED" if blocked.get("errno_name") in {"ENOSYS", "EOPNOTSUPP", "ENOTSUP"} else "ERROR"
                detail = "child lock result was inconclusive"
            add(test_id, outcome, detail, extra={"blocked": blocked, "after_release": after_release})
        except Exception as exc:  # noqa: BLE001
            add(test_id, "ERROR", "process lock test failed", err=exc)

    # 6. File fsync and directory fsync.
    try:
        p = scratch / "fsync_file.txt"
        write_new_file(p, b"fsync" * 1024)
        add("fsync_file", "PASS", "file fsync returned success")
    except OSError as exc:
        if exc.errno in {errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP}:
            add("fsync_file", "UNSUPPORTED", "file fsync unavailable", err=exc)
        else:
            add("fsync_file", "ERROR", "file fsync failed", err=exc)
    except Exception as exc:  # noqa: BLE001
        add("fsync_file", "ERROR", "file fsync failed", err=exc)

    try:
        dfd = os.open(scratch, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dfd)
            add("fsync_directory", "PASS", "directory fsync returned success")
        finally:
            os.close(dfd)
    except OSError as exc:
        if exc.errno in {errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP, errno.EBADF}:
            add("fsync_directory", "UNSUPPORTED", "directory fsync unavailable", err=exc)
        else:
            add("fsync_directory", "ERROR", "directory fsync failed", err=exc)
    except Exception as exc:  # noqa: BLE001
        add("fsync_directory", "ERROR", "directory fsync test failed", err=exc)

    # 7. Symlink and hardlink.
    try:
        target = scratch / "link_target.txt"
        symlink = scratch / "link_sym.txt"
        write_new_file(target, b"link-target")
        os.symlink(target.name, symlink)
        followed = os.stat(symlink)
        link_stat = os.lstat(symlink)
        add(
            "symlink",
            "PASS",
            "symlink created and resolved",
            extra={
                "readlink": os.readlink(symlink),
                "is_symlink": os.path.islink(symlink),
                "followed_size": followed.st_size,
                "lstat_is_symlink": stat.S_ISLNK(link_stat.st_mode),
            },
        )
    except OSError as exc:
        if exc.errno in {errno.EPERM, errno.EACCES, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP}:
            add("symlink", "UNSUPPORTED", "symlink unavailable", err=exc)
        else:
            add("symlink", "ERROR", "symlink test failed", err=exc)
    except Exception as exc:  # noqa: BLE001
        add("symlink", "ERROR", "symlink test failed", err=exc)

    try:
        target = scratch / "hardlink_target.txt"
        hard = scratch / "hardlink_copy.txt"
        write_new_file(target, b"hardlink-target")
        os.link(target, hard)
        a = os.stat(target)
        b = os.stat(hard)
        hard.write_bytes(b"hardlink-updated")
        add(
            "hardlink",
            "PASS" if a.st_ino == b.st_ino and target.read_bytes() == b"hardlink-updated" else "FAIL",
            "hardlink inode and shared content checked",
            extra={"same_inode": a.st_ino == b.st_ino, "nlink": b.st_nlink},
        )
    except OSError as exc:
        if exc.errno in {errno.EPERM, errno.EACCES, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP, errno.EXDEV}:
            add("hardlink", "UNSUPPORTED", "hardlink unavailable", err=exc)
        else:
            add("hardlink", "ERROR", "hardlink test failed", err=exc)
    except Exception as exc:  # noqa: BLE001
        add("hardlink", "ERROR", "hardlink test failed", err=exc)

    # 8. Permission mode behavior.
    try:
        p = scratch / "permissions.txt"
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        initial = stat.S_IMODE(os.stat(p).st_mode)
        os.chmod(p, 0o640)
        after = stat.S_IMODE(os.stat(p).st_mode)
        effective = initial == 0o600 and after == 0o640
        add(
            "permissions",
            "PASS" if effective else "OBSERVED",
            "mode bits observed" if effective else "mode bits are virtualized or altered",
            extra={"initial_mode": oct(initial), "after_chmod": oct(after), "effective": effective},
        )
    except OSError as exc:
        if exc.errno in {errno.EPERM, errno.EACCES, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP, errno.EINVAL}:
            add("permissions", "UNSUPPORTED", "permission mode changes unavailable", err=exc)
        else:
            add("permissions", "ERROR", "permission test failed", err=exc)
    except Exception as exc:  # noqa: BLE001
        add("permissions", "ERROR", "permission test failed", err=exc)

    # 9. Case sensitivity.
    try:
        lower = scratch / "caseprobe.txt"
        upper = scratch / "CaseProbe.txt"
        write_new_file(lower, b"lower")
        try:
            write_new_file(upper, b"upper")
            case_sensitive = True
            same_file = False
            detail = "both case variants exist independently"
        except FileExistsError as exc:
            case_sensitive = False
            same_file = os.path.exists(upper) and os.path.samefile(lower, upper)
            detail = "second case variant collided with existing path"
        add(
            "case_sensitivity",
            "OBSERVED",
            detail,
            extra={"case_sensitive": case_sensitive, "same_file": same_file},
        )
    except Exception as exc:  # noqa: BLE001
        add("case_sensitivity", "ERROR", "case sensitivity test failed", err=exc)

    # 10. SHA-256 through write, read, copy, and rename.
    try:
        src = scratch / "sha_source.bin"
        copy_path = scratch / "sha_copy.bin"
        renamed = scratch / "sha_renamed.bin"
        payload = deterministic_bytes(8 * MIB, b"sha-integrity")
        expected = hashlib.sha256(payload).hexdigest()
        write_new_file(src, payload)
        h1 = sha256_file(src)
        shutil.copyfile(src, copy_path)
        h2 = sha256_file(copy_path)
        os.replace(copy_path, renamed)
        h3 = sha256_file(renamed)
        ok = h1 == h2 == h3 == expected
        add(
            "sha256_integrity",
            "PASS" if ok else "FAIL",
            "write/read/copy/rename SHA-256 equality",
            extra={"expected": expected, "source": h1, "copy": h2, "renamed": h3},
        )
    except Exception as exc:  # noqa: BLE001
        add("sha256_integrity", "ERROR", "SHA-256 integrity test failed", err=exc)

    # 11. Bounded sequential write/read performance.
    try:
        p = scratch / "sequential_io.bin"
        size = args.perf_mib * MIB
        block = deterministic_bytes(MIB, b"sequential-io")
        write_hash = hashlib.sha256()
        start = time.perf_counter()
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        try:
            remaining = size
            while remaining:
                chunk = block[: min(MIB, remaining)]
                view = memoryview(chunk)
                while view:
                    written = os.write(fd, view)
                    if written <= 0:
                        raise OSError(errno.EIO, "short sequential write")
                    view = view[written:]
                write_hash.update(chunk)
                remaining -= len(chunk)
            os.fsync(fd)
        finally:
            os.close(fd)
        write_seconds = time.perf_counter() - start

        read_hash = hashlib.sha256()
        start = time.perf_counter()
        with p.open("rb") as fh:
            for chunk in iter(lambda: fh.read(MIB), b""):
                read_hash.update(chunk)
        read_seconds = time.perf_counter() - start
        sha_match = write_hash.hexdigest() == read_hash.hexdigest()
        add(
            "sequential_io",
            "PASS" if sha_match else "FAIL",
            "bounded sequential write including fsync, then read",
            extra={
                "perf_mib": args.perf_mib,
                "write_seconds": round(write_seconds, 6),
                "write_mib_s": round(args.perf_mib / write_seconds, 3) if write_seconds else None,
                "read_seconds": round(read_seconds, 6),
                "read_mib_s": round(args.perf_mib / read_seconds, 3) if read_seconds else None,
                "sha256": read_hash.hexdigest(),
                "sha_match": sha_match,
            },
        )
    except Exception as exc:  # noqa: BLE001
        add("sequential_io", "ERROR", "sequential I/O test failed", err=exc)

    summary: dict[str, int] = {}
    for item in tests:
        summary[item["outcome"]] = summary.get(item["outcome"], 0) + 1

    vfs_after = statvfs_info(root)
    actual_bytes = tree_bytes(scratch)
    capacity_limit_bytes = args.max_total_mib * MIB
    capacity_exceeded = actual_bytes > capacity_limit_bytes
    result = {
        "schema_version": SCHEMA_VERSION,
        "status": "ABORTED_CAPACITY" if capacity_exceeded else "COMPLETE",
        "run_id": run_id,
        "created_utc": utc_now(),
        "root_label": args.label,
        "root_basename": root.name,
        "scratch_dir_name": scratch.name,
        "environment": {
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "machine": platform.machine(),
            "system": platform.system(),
            "release": platform.release(),
        },
        "mount": mount_info(root),
        "statvfs_before": vfs,
        "statvfs_after": vfs_after,
        "limits": {
            "perf_mib": args.perf_mib,
            "fixed_overhead_mib": FIXED_OVERHEAD_MIB,
            "estimated_max_bytes": estimated_bytes,
            "max_total_bytes": capacity_limit_bytes,
            "actual_scratch_bytes": actual_bytes,
            "capacity_limit_exceeded": capacity_exceeded,
            "host_free_bytes": args.host_free_bytes,
            "host_free_status": "RECORDED" if args.host_free_bytes is not None else "UNVERIFIED",
        },
        "tests": tests,
        "summary": summary,
        "notes": notes,
        "cleanup": {
            "requested": args.cleanup,
            "performed": False,
            "verified": False,
            "reason": None,
            "scratch_dir_name": scratch.name,
        },
    }

    try:
        write_json_atomic(output, result, run_id)
    except Exception as exc:  # noqa: BLE001 - output diagnostic
        print(f"T13_ABORT: could not write output atomically: {exc}", file=sys.stderr)
        return 3

    if capacity_exceeded:
        print(
            f"T13_ABORT: actual scratch bytes {actual_bytes} exceed max_total_bytes {capacity_limit_bytes}",
            file=sys.stderr,
        )
        return 3

    if args.cleanup:
        try:
            validate_cleanup_target(root, scratch, run_id, root_stat)
            shutil.rmtree(scratch)
            result["cleanup"]["performed"] = True
            result["cleanup"]["verified"] = True
        except Exception as exc:  # noqa: BLE001 - cleanup diagnostic
            result["cleanup"]["reason"] = f"{type(exc).__name__}: cleanup validation failed"
            print(f"T13_WARN: cleanup refused: {type(exc).__name__}", file=sys.stderr)
        try:
            write_json_atomic(output, result, run_id, allow_replace=True)
        except Exception as exc:  # noqa: BLE001 - output diagnostic
            print(f"T13_ABORT: could not update output after cleanup: {exc}", file=sys.stderr)
            return 3

    print(
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "status": result["status"],
                "run_id": run_id,
                "root_label": args.label,
                "scratch_dir_name": scratch.name,
                "output": output.name,
                "summary": summary,
                "actual_scratch_bytes": actual_bytes,
                "host_free_status": result["limits"]["host_free_status"],
                "cleanup_performed": result["cleanup"]["performed"],
                "cleanup_verified": result["cleanup"]["verified"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
