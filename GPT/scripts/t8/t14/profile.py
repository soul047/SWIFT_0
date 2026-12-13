#!/usr/bin/env python3
"""T14 Host Profile loader and path-separation guard.

The loader never creates a profile or an operational directory.  It validates
fixtures and existing paths only.  Profile schema v1.0 remains readable; v1.1
adds an explicit Linux branch where the Windows block is optional.
"""

from __future__ import annotations

import hashlib
import json
import ntpath
import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Iterable

from .ids import is_host_id

HOST_ID_RE = re.compile(r"^host-[a-z0-9][a-z0-9-]{2,62}$")
WINDOWS_ABS_RE = re.compile(r"^[A-Za-z]:[\\/]")
SCHEMA_VERSIONS = {"1.0", "1.1"}
ROLES = {"education", "operations", "render", "analysis"}
OS_KINDS = {"windows-wsl2", "linux"}
RENDER_BACKENDS = {"cpu", "cuda", "rocm", "metal"}


class HostProfileError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _err(code: str, message: str) -> HostProfileError:
    return HostProfileError(code, message)


def _is_posix_abs(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("/") and "\x00" not in value and "\\" not in value


def _is_windows_abs(value: Any) -> bool:
    return isinstance(value, str) and bool(WINDOWS_ABS_RE.match(value)) and "\x00" not in value


def _reject_dotdot(value: str, *, label: str) -> None:
    parts = PurePosixPath(value).parts if value.startswith("/") else PureWindowsPath(value).parts
    if ".." in parts:
        raise _err("PROFILE_PATH_TRAVERSAL", f"{label} contains '..': {value!r}")


def _check_symlink_components(value: str, *, label: str) -> None:
    """Reject a symlink in any existing component of an absolute path."""
    path = Path(value)
    if not path.is_absolute():
        raise _err("PROFILE_PATH_NOT_ABSOLUTE", f"{label} must be absolute: {value!r}")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            st = os.lstat(current)
        except FileNotFoundError:
            # Remaining components do not exist yet; no symlink can be checked
            # there, and creation will happen under the checked parent.
            return
        except OSError as exc:
            raise _err("PROFILE_PATH_UNREADABLE", f"{label} cannot be inspected: {current}: {exc}") from exc
        if stat.S_ISLNK(st.st_mode):
            raise _err("PROFILE_PATH_SYMLINK", f"{label} contains a symlink component: {current}")


def _real(value: str) -> str:
    return os.path.realpath(value)


def _is_within(child: str, parent: str) -> bool:
    child_real = _real(child)
    parent_real = _real(parent)
    try:
        common = os.path.commonpath([child_real, parent_real])
    except ValueError:
        return False
    return common == parent_real


def _strictly_within(child: str, parent: str) -> bool:
    return _real(child) != _real(parent) and _is_within(child, parent)


def _windows_strictly_within(child: str, parent: str) -> bool:
    """Compare Windows drive paths without resolving them on the Linux host."""
    child_norm = ntpath.normpath(child)
    parent_norm = ntpath.normpath(parent)
    try:
        common = ntpath.commonpath([child_norm, parent_norm])
    except ValueError:
        return False
    return ntpath.normcase(common) == ntpath.normcase(parent_norm) and ntpath.normcase(
        child_norm
    ) != ntpath.normcase(parent_norm)


def _require_abs_posix(value: Any, *, label: str, check_symlink: bool = True) -> str:
    if not _is_posix_abs(value):
        raise _err("PROFILE_PATH_NOT_ABSOLUTE", f"{label} must be an absolute POSIX path: {value!r}")
    _reject_dotdot(value, label=label)
    if check_symlink:
        _check_symlink_components(value, label=label)
    return value


def _require_abs_windows(value: Any, *, label: str) -> str:
    if not _is_windows_abs(value):
        raise _err("PROFILE_WINDOWS_PATH_INVALID", f"{label} must be an absolute Windows drive path: {value!r}")
    _reject_dotdot(value, label=label)
    return value


def _require_object(value: Any, *, label: str, keys: Iterable[str]) -> dict:
    if not isinstance(value, dict):
        raise _err("PROFILE_OBJECT_REQUIRED", f"{label} must be an object")
    missing = [key for key in keys if key not in value]
    if missing:
        raise _err("PROFILE_FIELD_MISSING", f"{label} is missing fields: {missing}")
    extra = sorted(set(value) - set(keys))
    if extra:
        raise _err("PROFILE_FIELD_UNEXPECTED", f"{label} has unexpected fields: {extra}")
    return value


def _require_str(value: Any, *, label: str, min_length: int = 1) -> str:
    if not isinstance(value, str) or len(value.strip()) < min_length:
        raise _err("PROFILE_FIELD_INVALID", f"{label} must be a non-empty string")
    return value


def _require_int(value: Any, *, label: str, minimum: int, maximum: int | None = None) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise _err("PROFILE_FIELD_INVALID", f"{label} must be an integer >= {minimum}")
    if maximum is not None and value > maximum:
        raise _err("PROFILE_FIELD_INVALID", f"{label} must be <= {maximum}")
    return value


def _canonical_profile_bytes(profile: dict) -> bytes:
    return (
        json.dumps(profile, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


@dataclass(frozen=True)
class HostProfile:
    raw: dict
    source_path: Path | None
    profile_sha256: str

    @property
    def schema_version(self) -> str:
        return self.raw["schema_version"]

    @property
    def host_id(self) -> str:
        return self.raw["host_id"]

    @property
    def host_label(self) -> str:
        return self.raw["host_label"]

    @property
    def role(self) -> str:
        return self.raw["role"]

    @property
    def os_kind(self) -> str:
        return self.raw["os"]

    @property
    def control_root(self) -> Path:
        return Path(self.raw["wsl"]["control_root"])

    @property
    def runs_root(self) -> Path:
        return Path(self.raw["wsl"]["runs_root"])

    @property
    def registry_path(self) -> Path:
        return Path(self.raw["wsl"]["registry_path"])

    @property
    def outbox_path(self) -> Path:
        return Path(self.raw["wsl"]["outbox_path"])

    @property
    def registry_dir(self) -> Path:
        return self.registry_path.parent

    @property
    def outbox_dir(self) -> Path:
        return self.outbox_path.parent

    @property
    def sqlite_path(self) -> Path:
        """Prototype database location, separate from the legacy JSON registry."""
        return self.registry_dir / "T14_RUNTIME.sqlite3"

    def windows_value(self, key: str) -> str | None:
        windows = self.raw.get("windows")
        if not isinstance(windows, dict):
            return None
        return windows.get(key)

    def to_wsl_path(self, windows_path: str) -> str:
        """Convert a validated Windows drive path to its WSL mount form."""
        if not _is_windows_abs(windows_path):
            raise _err("PROFILE_WINDOWS_PATH_INVALID", f"not a Windows drive path: {windows_path!r}")
        drive = windows_path[0].lower()
        rest = windows_path[2:].replace("\\", "/").lstrip("/")
        return f"/mnt/{drive}/{rest}"

    def assert_run_dir_new(
        self,
        run_dir: Path,
        *,
        protected_roots: Iterable[Path] = (),
        forbidden_names: Iterable[str] = (),
    ) -> None:
        run_dir = Path(run_dir)
        if not run_dir.is_absolute():
            raise _err("RUN_DIR_NOT_ABSOLUTE", f"RUN_DIR must be absolute: {run_dir}")
        if run_dir.name in set(forbidden_names):
            raise _err("RUN_DIR_FORBIDDEN_NAME", f"RUN_DIR name is reserved: {run_dir.name}")
        if ".." in PurePosixPath(str(run_dir)).parts:
            raise _err("RUN_DIR_TRAVERSAL", f"RUN_DIR contains '..': {run_dir}")
        _check_symlink_components(str(run_dir.parent), label="RUN_DIR parent")
        if _real(str(run_dir.parent)) != _real(str(self.runs_root)):
            raise _err("RUN_DIR_NOT_DIRECT_CHILD", f"RUN_DIR must be a direct child of RUNS_ROOT: {run_dir}")
        if os.path.lexists(run_dir):
            if os.path.islink(run_dir):
                raise _err("RUN_DIR_SYMLINK", f"RUN_DIR is a symlink: {run_dir}")
            raise _err("RUN_DIR_EXISTS", f"RUN_DIR already exists: {run_dir}")
        for protected in protected_roots:
            protected = Path(protected)
            if _is_within(str(run_dir), str(protected)) or _is_within(str(protected), str(run_dir)):
                raise _err("RUN_DIR_PROTECTED", f"RUN_DIR overlaps protected root: {protected}")

    def assert_sqlite_location(self) -> None:
        """The prototype DB must stay in the control plane, never RUNS_ROOT."""
        _require_abs_posix(str(self.sqlite_path), label="sqlite_path")
        if _is_within(str(self.sqlite_path), str(self.runs_root)):
            raise _err("SQLITE_INSIDE_RUNS_ROOT", "SQLite DB must not be inside RUNS_ROOT")
        if not _strictly_within(str(self.sqlite_path), str(self.control_root)):
            raise _err("SQLITE_OUTSIDE_CONTROL_ROOT", "SQLite DB must be inside control_root")


def _validate_wsl(wsl: Any) -> dict:
    wsl = _require_object(
        wsl,
        label="wsl",
        keys=("distro", "control_root", "runs_root", "registry_path", "outbox_path"),
    )
    _require_str(wsl["distro"], label="wsl.distro")
    control = _require_abs_posix(wsl["control_root"], label="wsl.control_root")
    runs = _require_abs_posix(wsl["runs_root"], label="wsl.runs_root")
    registry = _require_abs_posix(wsl["registry_path"], label="wsl.registry_path")
    outbox = _require_abs_posix(wsl["outbox_path"], label="wsl.outbox_path")
    if not _strictly_within(runs, control):
        raise _err("PROFILE_RUNS_ROOT_OUTSIDE_CONTROL", "runs_root must be strictly inside control_root")
    if _is_within(control, runs):
        raise _err("PROFILE_CONTROL_INSIDE_RUNS", "control_root must not be inside runs_root")
    for label, value in (("registry_path", registry), ("outbox_path", outbox)):
        if not _strictly_within(value, control):
            raise _err("PROFILE_CONTROL_PATH_OUTSIDE", f"{label} must be inside control_root")
        if _is_within(value, runs):
            raise _err("PROFILE_CONTROL_PATH_IN_RUNS", f"{label} must not be inside runs_root")
    if _real(registry) == _real(outbox):
        raise _err("PROFILE_CONTROL_PATH_COLLISION", "registry_path and outbox_path must differ")
    return {
        "distro": wsl["distro"],
        "control_root": control,
        "runs_root": runs,
        "registry_path": registry,
        "outbox_path": outbox,
    }


def _validate_windows(windows: Any, *, required: bool) -> dict | None:
    if windows is None:
        if required:
            raise _err("PROFILE_FIELD_MISSING", "windows block is required for windows-wsl2")
        return None
    windows = _require_object(
        windows,
        label="windows",
        keys=("data_root", "render_root", "final_video_root"),
    )
    for key in ("data_root", "render_root", "final_video_root"):
        _require_abs_windows(windows[key], label=f"windows.{key}")
    for key in ("render_root", "final_video_root"):
        if not _windows_strictly_within(windows[key], windows["data_root"]):
            raise _err(
                "PROFILE_WINDOWS_ROOT_OUTSIDE",
                f"windows.{key} must be a strict child of windows.data_root",
            )
    return dict(windows)


def _validate_swift(swift: Any) -> dict:
    swift = _require_object(
        swift,
        label="swift",
        keys=("impact_binary", "settling_binary", "python", "eos_path"),
    )
    result = {}
    for key in ("impact_binary", "settling_binary", "python", "eos_path"):
        result[key] = _require_abs_posix(swift[key], label=f"swift.{key}")
    return result


def _validate_resources(resources: Any) -> dict:
    resources = _require_object(
        resources,
        label="resources",
        keys=("cpu_threads", "memory_limit_gib", "viewer_port"),
    )
    return {
        "cpu_threads": _require_int(resources["cpu_threads"], label="resources.cpu_threads", minimum=1),
        "memory_limit_gib": _require_int(
            resources["memory_limit_gib"], label="resources.memory_limit_gib", minimum=1
        ),
        "viewer_port": _require_int(
            resources["viewer_port"], label="resources.viewer_port", minimum=1, maximum=65535
        ),
    }


def _validate_render(render: Any) -> dict:
    render = _require_object(
        render,
        label="render",
        keys=("backend", "gpu_device", "width", "height", "fps"),
    )
    if render["backend"] not in RENDER_BACKENDS:
        raise _err("PROFILE_FIELD_INVALID", "render.backend is invalid")
    gpu_device = render["gpu_device"]
    if gpu_device is not None and not isinstance(gpu_device, str):
        raise _err("PROFILE_FIELD_INVALID", "render.gpu_device must be string or null")
    return {
        "backend": render["backend"],
        "gpu_device": gpu_device,
        "width": _require_int(render["width"], label="render.width", minimum=1),
        "height": _require_int(render["height"], label="render.height", minimum=1),
        "fps": _require_int(render["fps"], label="render.fps", minimum=1),
    }


def _validate_gpu(gpu: Any) -> dict:
    gpu = _require_object(
        gpu,
        label="gpu",
        keys=("physics_device", "render_device", "shared"),
    )
    for key in ("physics_device", "render_device"):
        if gpu[key] is not None and not isinstance(gpu[key], str):
            raise _err("PROFILE_FIELD_INVALID", f"gpu.{key} must be string or null")
    if not isinstance(gpu["shared"], bool):
        raise _err("PROFILE_FIELD_INVALID", "gpu.shared must be boolean")
    return dict(gpu)


def validate_profile_dict(
    raw: Any,
    *,
    source_path: Path | None = None,
    protected_roots: Iterable[Path] = (),
    require_filesystem: bool = False,
) -> HostProfile:
    """Validate a profile object without creating anything on disk."""
    if not isinstance(raw, dict):
        raise _err("PROFILE_NOT_OBJECT", "Host Profile must be a JSON object")
    required = (
        "schema_version",
        "host_id",
        "host_label",
        "role",
        "os",
        "wsl",
        "swift",
        "resources",
        "render",
        "gpu",
    )
    missing = [key for key in required if key not in raw]
    if missing:
        raise _err("PROFILE_FIELD_MISSING", f"Host Profile is missing fields: {missing}")
    allowed = set(required) | {"windows"}
    extra = sorted(set(raw) - allowed)
    if extra:
        raise _err("PROFILE_FIELD_UNEXPECTED", f"Host Profile has unexpected fields: {extra}")
    if raw["schema_version"] not in SCHEMA_VERSIONS:
        raise _err("PROFILE_SCHEMA_VERSION", f"schema_version must be one of {sorted(SCHEMA_VERSIONS)}")
    if not is_host_id(raw["host_id"]):
        raise _err("PROFILE_HOST_ID_INVALID", f"host_id is invalid: {raw['host_id']!r}")
    _require_str(raw["host_label"], label="host_label")
    if raw["role"] not in ROLES:
        raise _err("PROFILE_FIELD_INVALID", f"role is invalid: {raw['role']!r}")
    if raw["os"] not in OS_KINDS:
        raise _err("PROFILE_FIELD_INVALID", f"os is invalid: {raw['os']!r}")

    wsl = _validate_wsl(raw["wsl"])
    windows_required = raw["os"] == "windows-wsl2"
    windows = _validate_windows(raw.get("windows"), required=windows_required)
    swift = _validate_swift(raw["swift"])
    resources = _validate_resources(raw["resources"])
    render = _validate_render(raw["render"])
    gpu = _validate_gpu(raw["gpu"])

    normalized = {
        "schema_version": raw["schema_version"],
        "host_id": raw["host_id"],
        "host_label": raw["host_label"],
        "role": raw["role"],
        "os": raw["os"],
        "wsl": wsl,
        "swift": swift,
        "resources": resources,
        "render": render,
        "gpu": gpu,
    }
    if windows is not None:
        normalized["windows"] = windows
    # Preserve unknown extra data? No: additionalProperties=false is intentional.

    control = Path(wsl["control_root"])
    runs = Path(wsl["runs_root"])
    for protected in protected_roots:
        protected = Path(protected)
        if not protected.is_absolute():
            raise _err("PROTECTED_ROOT_NOT_ABSOLUTE", f"protected root must be absolute: {protected}")
        _check_symlink_components(str(protected), label="protected root")
        if _is_within(str(control), str(protected)):
            raise _err("PROFILE_CONTROL_IN_PROTECTED", f"control_root overlaps protected root: {protected}")
        if _is_within(str(runs), str(protected)):
            raise _err("PROFILE_RUNS_IN_PROTECTED", f"runs_root overlaps protected root: {protected}")

    if require_filesystem:
        for label, value in (
            ("control_root", control),
            ("runs_root", runs),
            ("registry parent", Path(wsl["registry_path"]).parent),
            ("outbox parent", Path(wsl["outbox_path"]).parent),
        ):
            if not value.is_dir():
                raise _err("PROFILE_FILESYSTEM_MISSING", f"{label} must be an existing directory: {value}")
            if value.is_symlink():
                raise _err("PROFILE_PATH_SYMLINK", f"{label} is a symlink: {value}")

    profile = HostProfile(
        raw=normalized,
        source_path=source_path,
        profile_sha256=hashlib.sha256(_canonical_profile_bytes(normalized)).hexdigest(),
    )
    profile.assert_sqlite_location()
    return profile


def load_host_profile(
    path: Path,
    *,
    protected_roots: Iterable[Path] = (),
    require_filesystem: bool = False,
) -> HostProfile:
    path = Path(path)
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise _err("PROFILE_READ_FAILED", f"cannot read Host Profile: {path}: {exc}") from exc
    try:
        raw = json.loads(
            raw_bytes.decode("utf-8"),
            parse_constant=lambda token: (_ for _ in ()).throw(
                _err("PROFILE_NONFINITE_NUMBER", f"non-finite JSON number is forbidden: {token}")
            ),
        )
    except HostProfileError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise _err("PROFILE_JSON_INVALID", f"invalid Host Profile JSON: {exc}") from exc
    return validate_profile_dict(
        raw,
        source_path=path,
        protected_roots=protected_roots,
        require_filesystem=require_filesystem,
    )


def load_profile_fixture(
    raw: dict,
    *,
    source_path: Path | None = None,
    protected_roots: Iterable[Path] = (),
    require_filesystem: bool = False,
) -> HostProfile:
    """Test-only helper that never writes a profile file."""
    return validate_profile_dict(
        raw,
        source_path=source_path,
        protected_roots=protected_roots,
        require_filesystem=require_filesystem,
    )


def profile_summary(profile: HostProfile) -> dict:
    return {
        "host_id": profile.host_id,
        "host_label": profile.host_label,
        "role": profile.role,
        "os": profile.os_kind,
        "schema_version": profile.schema_version,
        "profile_sha256": profile.profile_sha256,
        "control_root": str(profile.control_root),
        "runs_root": str(profile.runs_root),
        "registry_path": str(profile.registry_path),
        "outbox_path": str(profile.outbox_path),
        "sqlite_path": str(profile.sqlite_path),
    }
