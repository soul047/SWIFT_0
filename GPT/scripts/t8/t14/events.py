#!/usr/bin/env python3
"""T14 outbox event validation and canonical encoding.

The JSONL contract remains the normative v1.0 envelope.  The SQLite prototype
stores the same canonical bytes so exports are byte-stable and the existing
JSONL evidence can be preserved without rewriting it.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

from .ids import UUID7_RE, is_host_id, is_uuid7

SCHEMA_VERSION = "1.0"
MAX_EVENT_BYTES = 64 * 1024
EVENT_TYPES = {
    "run_reserved",
    "attempt_started",
    "attempt_heartbeat",
    "attempt_completed",
    "attempt_failed",
    "attempt_aborted",
    "incident_opened",
    "incident_closed",
    "artifact_recorded",
    "render_job_queued",
    "render_job_completed",
    "render_job_failed",
    "sync_conflict",
    "registry_recovered",
    "outbox_recovered",
    "scientific_original_verified",
    "path_guard_rejected",
}
SEVERITIES = {"info", "warning", "error", "critical"}
STORAGE_TIERS = {"wsl", "windows", "render", "archive"}
STAGES = {"ic", "settle", "impact", "analysis"}
BODIES = {None, "target", "impactor", "combined"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
PRODUCER_RE = re.compile(r"^[a-z][a-z0-9_.-]{2,63}$")
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+([.-][A-Za-z0-9]+)*$")
UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")

# ``None`` is a meaningful expected value (the first record must have a null
# prev hash).  A separate sentinel keeps "not specified" distinct from it.
UNSPECIFIED = object()


class EventValidationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _err(code: str, message: str) -> EventValidationError:
    return EventValidationError(code, message)


def _is_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def _require_str(value: Any, *, label: str, min_length: int = 1, max_length: int | None = None) -> str:
    if not isinstance(value, str) or len(value) < min_length:
        raise _err("EVENT_FIELD_INVALID", f"{label} must be a string of length >= {min_length}")
    if max_length is not None and len(value) > max_length:
        raise _err("EVENT_FIELD_INVALID", f"{label} must be at most {max_length} characters")
    if "\x00" in value:
        raise _err("EVENT_FIELD_INVALID", f"{label} contains NUL")
    return value


def _require_int(value: Any, *, label: str, minimum: int, maximum: int | None = None) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise _err("EVENT_FIELD_INVALID", f"{label} must be an integer >= {minimum}")
    if maximum is not None and value > maximum:
        raise _err("EVENT_FIELD_INVALID", f"{label} must be <= {maximum}")
    return value


def _require_number(value: Any, *, label: str, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _err("EVENT_FIELD_INVALID", f"{label} must be numeric")
    if not math.isfinite(float(value)) or float(value) < minimum:
        raise _err("EVENT_FIELD_INVALID", f"{label} must be finite and >= {minimum}")
    return float(value)


def _require_bool(value: Any, *, label: str) -> bool:
    if not isinstance(value, bool):
        raise _err("EVENT_FIELD_INVALID", f"{label} must be boolean")
    return value


def _require_sha(value: Any, *, label: str) -> str:
    if not _is_sha(value):
        raise _err("EVENT_SHA256_INVALID", f"{label} must be 64 lowercase hex characters")
    return value


def _require_relative_path(value: Any, *, label: str, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise _err("EVENT_RELATIVE_PATH_INVALID", f"{label} must be a string")
    if allow_empty and value == "":
        return value
    if not value or "\x00" in value:
        raise _err("EVENT_RELATIVE_PATH_INVALID", f"{label} is empty or contains NUL")
    if value.startswith("/") or value.startswith("\\"):
        raise _err("EVENT_RELATIVE_PATH_INVALID", f"{label} must be relative: {value!r}")
    if re.match(r"^[A-Za-z]:[\\/]", value):
        raise _err("EVENT_RELATIVE_PATH_INVALID", f"{label} must not be a Windows drive path: {value!r}")
    if "\\" in value:
        raise _err("EVENT_RELATIVE_PATH_INVALID", f"{label} must use POSIX separators: {value!r}")
    path = PurePosixPath(value)
    if ".." in path.parts:
        raise _err("EVENT_RELATIVE_PATH_INVALID", f"{label} contains '..': {value!r}")
    if any(part in {"", "."} for part in path.parts):
        raise _err("EVENT_RELATIVE_PATH_INVALID", f"{label} contains an empty or '.' component: {value!r}")
    return value


def _check_finite(value: Any, *, label: str = "payload") -> None:
    if isinstance(value, float):
        if not math.isfinite(value):
            raise _err("EVENT_NONFINITE_NUMBER", f"{label} contains a non-finite number")
    elif isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise _err("EVENT_JSON_KEY_INVALID", f"{label} has a non-string key")
            _check_finite(item, label=f"{label}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _check_finite(item, label=f"{label}[{index}]")
    elif isinstance(value, int) and not isinstance(value, bool):
        if abs(value) > 2**63 - 1:
            raise _err("EVENT_INTEGER_RANGE", f"{label} integer is outside signed 64-bit range")
    elif value is not None and not isinstance(value, (str, bool)):
        raise _err("EVENT_JSON_TYPE_INVALID", f"{label} has an unsupported JSON type: {type(value).__name__}")


def canonical_event_bytes(event: dict) -> bytes:
    """Canonical bytes excluding record_sha256; the event line adds one newline."""
    if not isinstance(event, dict):
        raise _err("EVENT_NOT_OBJECT", "event must be an object")
    _check_finite(event)
    try:
        text = json.dumps(
            {k: v for k, v in event.items() if k != "record_sha256"},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise _err("EVENT_CANONICALIZATION_FAILED", f"cannot canonicalize event: {exc}") from exc
    payload = text.encode("utf-8")
    if len(payload) > MAX_EVENT_BYTES:
        raise _err("OUTBOX_EVENT_TOO_LARGE", f"canonical event is {len(payload)} bytes > {MAX_EVENT_BYTES}")
    return payload


def compute_record_sha256(event: dict) -> str:
    return hashlib.sha256(canonical_event_bytes(event)).hexdigest()


def event_line_bytes(event: dict) -> bytes:
    return canonical_event_bytes(event) + b"\n"


def expected_idempotency_key(
    run_uid: str,
    attempt_uid: str | None,
    event_type: str,
    event_sequence: int,
) -> str:
    return f"v1:{run_uid}:{attempt_uid or 'none'}:{event_type}:{event_sequence:06d}"


def _validate_payload(event_type: str, payload: Any) -> None:
    if not isinstance(payload, dict):
        raise _err("EVENT_PAYLOAD_INVALID", "payload must be an object")
    required: dict[str, tuple[str, ...]] = {
        "run_reserved": ("stage", "body", "run_dir_relpath"),
        "attempt_started": ("attempt_no", "pid", "boot_id", "process_start_ticks", "command_sha256"),
        "attempt_heartbeat": ("heartbeat_seq", "elapsed_seconds"),
        "attempt_completed": (
            "exit_code",
            "duration_seconds",
            "snapshot_count",
            "manifest_sha256",
            "sha256sums_sha256",
        ),
        "attempt_failed": (
            "exit_code",
            "failure_code",
            "failure_message",
            "duration_seconds",
            "evidence_relpath",
        ),
        "attempt_aborted": ("reason_code", "signal", "requested_by", "duration_seconds"),
        "incident_opened": ("incident_id", "severity", "code", "message", "evidence_relpath"),
        "incident_closed": ("incident_id", "resolution"),
        "artifact_recorded": (
            "artifact_id",
            "kind",
            "relative_path",
            "sha256",
            "size_bytes",
            "storage_tier",
        ),
        "render_job_queued": ("render_job_id", "backend", "gpu_device", "input_run_uid"),
        "render_job_completed": (
            "render_job_id",
            "output_relpath",
            "sha256",
            "size_bytes",
            "duration_seconds",
        ),
        "render_job_failed": ("render_job_id", "failure_code", "message", "evidence_relpath"),
        "sync_conflict": ("conflict_type", "remote_value", "local_value", "resolution"),
        "registry_recovered": ("recovered_from", "revision", "details"),
        "outbox_recovered": (
            "valid_event_count",
            "partial_tail_bytes",
            "quarantine_relpath",
            "rebuilt_index_sha256",
        ),
        "scientific_original_verified": (
            "original_relpath",
            "sha256",
            "file_count",
            "verified_utc",
            "read_only",
        ),
        "path_guard_rejected": ("requested_path", "reason_code", "resolved_path"),
    }
    missing = [key for key in required[event_type] if key not in payload]
    if missing:
        raise _err("EVENT_PAYLOAD_MISSING", f"{event_type} payload is missing fields: {missing}")

    if event_type == "run_reserved":
        if payload["stage"] not in STAGES:
            raise _err("EVENT_PAYLOAD_INVALID", "run_reserved.stage is invalid")
        if payload["body"] not in BODIES:
            raise _err("EVENT_PAYLOAD_INVALID", "run_reserved.body is invalid")
        _require_relative_path(payload["run_dir_relpath"], label="run_reserved.run_dir_relpath")
    elif event_type == "attempt_started":
        _require_int(payload["attempt_no"], label="attempt_started.attempt_no", minimum=1)
        _require_int(payload["pid"], label="attempt_started.pid", minimum=1)
        _require_str(payload["boot_id"], label="attempt_started.boot_id")
        _require_int(payload["process_start_ticks"], label="attempt_started.process_start_ticks", minimum=0)
        _require_sha(payload["command_sha256"], label="attempt_started.command_sha256")
    elif event_type == "attempt_heartbeat":
        _require_int(payload["heartbeat_seq"], label="attempt_heartbeat.heartbeat_seq", minimum=1)
        _require_number(payload["elapsed_seconds"], label="attempt_heartbeat.elapsed_seconds")
    elif event_type == "attempt_completed":
        _require_int(payload["exit_code"], label="attempt_completed.exit_code", minimum=-255, maximum=255)
        _require_number(payload["duration_seconds"], label="attempt_completed.duration_seconds")
        _require_int(payload["snapshot_count"], label="attempt_completed.snapshot_count", minimum=0)
        _require_sha(payload["manifest_sha256"], label="attempt_completed.manifest_sha256")
        _require_sha(payload["sha256sums_sha256"], label="attempt_completed.sha256sums_sha256")
    elif event_type == "attempt_failed":
        if payload["exit_code"] is not None:
            _require_int(payload["exit_code"], label="attempt_failed.exit_code", minimum=-255, maximum=255)
        _require_str(payload["failure_code"], label="attempt_failed.failure_code")
        _require_str(payload["failure_message"], label="attempt_failed.failure_message", max_length=4096)
        if payload["duration_seconds"] is not None:
            _require_number(payload["duration_seconds"], label="attempt_failed.duration_seconds")
        _require_relative_path(payload["evidence_relpath"], label="attempt_failed.evidence_relpath", allow_empty=True)
    elif event_type == "attempt_aborted":
        _require_str(payload["reason_code"], label="attempt_aborted.reason_code")
        if payload["signal"] is not None:
            _require_int(payload["signal"], label="attempt_aborted.signal", minimum=1)
        _require_str(payload["requested_by"], label="attempt_aborted.requested_by")
        _require_number(payload["duration_seconds"], label="attempt_aborted.duration_seconds")
    elif event_type == "incident_opened":
        if not is_uuid7(payload["incident_id"]):
            raise _err("EVENT_PAYLOAD_INVALID", "incident_opened.incident_id must be UUIDv7")
        if payload["severity"] not in SEVERITIES:
            raise _err("EVENT_PAYLOAD_INVALID", "incident_opened.severity is invalid")
        _require_str(payload["code"], label="incident_opened.code")
        _require_str(payload["message"], label="incident_opened.message", max_length=4096)
        _require_relative_path(payload["evidence_relpath"], label="incident_opened.evidence_relpath", allow_empty=True)
    elif event_type == "incident_closed":
        if not is_uuid7(payload["incident_id"]):
            raise _err("EVENT_PAYLOAD_INVALID", "incident_closed.incident_id must be UUIDv7")
        _require_str(payload["resolution"], label="incident_closed.resolution")
    elif event_type == "artifact_recorded":
        if not is_uuid7(payload["artifact_id"]):
            raise _err("EVENT_PAYLOAD_INVALID", "artifact_recorded.artifact_id must be UUIDv7")
        _require_str(payload["kind"], label="artifact_recorded.kind")
        _require_relative_path(payload["relative_path"], label="artifact_recorded.relative_path")
        _require_sha(payload["sha256"], label="artifact_recorded.sha256")
        _require_int(payload["size_bytes"], label="artifact_recorded.size_bytes", minimum=0)
        if payload["storage_tier"] not in STORAGE_TIERS:
            raise _err("EVENT_PAYLOAD_INVALID", "artifact_recorded.storage_tier is invalid")
    elif event_type == "render_job_queued":
        if not is_uuid7(payload["render_job_id"]):
            raise _err("EVENT_PAYLOAD_INVALID", "render_job_queued.render_job_id must be UUIDv7")
        _require_str(payload["backend"], label="render_job_queued.backend")
        if payload["gpu_device"] is not None and not isinstance(payload["gpu_device"], str):
            raise _err("EVENT_PAYLOAD_INVALID", "render_job_queued.gpu_device must be string or null")
        if not is_uuid7(payload["input_run_uid"]):
            raise _err("EVENT_PAYLOAD_INVALID", "render_job_queued.input_run_uid must be UUIDv7")
    elif event_type == "render_job_completed":
        if not is_uuid7(payload["render_job_id"]):
            raise _err("EVENT_PAYLOAD_INVALID", "render_job_completed.render_job_id must be UUIDv7")
        _require_relative_path(payload["output_relpath"], label="render_job_completed.output_relpath")
        _require_sha(payload["sha256"], label="render_job_completed.sha256")
        _require_int(payload["size_bytes"], label="render_job_completed.size_bytes", minimum=0)
        _require_number(payload["duration_seconds"], label="render_job_completed.duration_seconds")
    elif event_type == "render_job_failed":
        if not is_uuid7(payload["render_job_id"]):
            raise _err("EVENT_PAYLOAD_INVALID", "render_job_failed.render_job_id must be UUIDv7")
        _require_str(payload["failure_code"], label="render_job_failed.failure_code")
        _require_str(payload["message"], label="render_job_failed.message")
        _require_relative_path(payload["evidence_relpath"], label="render_job_failed.evidence_relpath")
    elif event_type == "sync_conflict":
        _require_str(payload["conflict_type"], label="sync_conflict.conflict_type")
        _require_str(payload["resolution"], label="sync_conflict.resolution")
    elif event_type == "registry_recovered":
        _require_str(payload["recovered_from"], label="registry_recovered.recovered_from")
        _require_int(payload["revision"], label="registry_recovered.revision", minimum=0)
        if not isinstance(payload["details"], (dict, list, str)):
            raise _err("EVENT_PAYLOAD_INVALID", "registry_recovered.details has an unsupported type")
    elif event_type == "outbox_recovered":
        _require_int(payload["valid_event_count"], label="outbox_recovered.valid_event_count", minimum=0)
        _require_int(payload["partial_tail_bytes"], label="outbox_recovered.partial_tail_bytes", minimum=0)
        _require_relative_path(payload["quarantine_relpath"], label="outbox_recovered.quarantine_relpath", allow_empty=True)
        _require_sha(payload["rebuilt_index_sha256"], label="outbox_recovered.rebuilt_index_sha256")
    elif event_type == "scientific_original_verified":
        _require_relative_path(payload["original_relpath"], label="scientific_original_verified.original_relpath")
        _require_sha(payload["sha256"], label="scientific_original_verified.sha256")
        _require_int(payload["file_count"], label="scientific_original_verified.file_count", minimum=0)
        _require_str(payload["verified_utc"], label="scientific_original_verified.verified_utc")
        _require_bool(payload["read_only"], label="scientific_original_verified.read_only")
    elif event_type == "path_guard_rejected":
        _require_str(payload["requested_path"], label="path_guard_rejected.requested_path")
        _require_str(payload["reason_code"], label="path_guard_rejected.reason_code")
        _require_str(payload["resolved_path"], label="path_guard_rejected.resolved_path")


def validate_event(
    event: Any,
    *,
    expected_prev: str | None | object = UNSPECIFIED,
    base_dir: Path | None = None,
    check_record_sha: bool = True,
) -> dict:
    """Validate the v1.0 envelope and return the event unchanged."""
    if not isinstance(event, dict):
        raise _err("EVENT_NOT_OBJECT", "event must be an object")
    required = (
        "schema_version",
        "event_id",
        "idempotency_key",
        "event_type",
        "event_sequence",
        "occurred_utc",
        "recorded_utc",
        "host_id",
        "run_uid",
        "attempt_uid",
        "display_run_id",
        "producer",
        "sync_scope",
        "payload",
        "prev_record_sha256",
        "record_sha256",
    )
    missing = [key for key in required if key not in event]
    if missing:
        raise _err("EVENT_FIELD_MISSING", f"event is missing fields: {missing}")
    if event["schema_version"] != SCHEMA_VERSION:
        raise _err("EVENT_SCHEMA_VERSION", "schema_version must be 1.0")
    if not is_uuid7(event["event_id"]):
        raise _err("EVENT_UUID7_REQUIRED", "event_id must be UUIDv7")
    if not is_uuid7(event["run_uid"]):
        raise _err("EVENT_UUID7_REQUIRED", "run_uid must be UUIDv7")
    if event["attempt_uid"] is not None and not is_uuid7(event["attempt_uid"]):
        raise _err("EVENT_UUID7_REQUIRED", "attempt_uid must be UUIDv7 or null")
    if event["event_type"] not in EVENT_TYPES:
        raise _err("EVENT_TYPE_INVALID", f"event_type is invalid: {event['event_type']!r}")
    _require_int(
        event["event_sequence"],
        label="event_sequence",
        minimum=1,
        maximum=9999999999,
    )
    _require_str(event["occurred_utc"], label="occurred_utc")
    _require_str(event["recorded_utc"], label="recorded_utc")
    if not UTC_RE.fullmatch(event["occurred_utc"]) or not UTC_RE.fullmatch(event["recorded_utc"]):
        raise _err("EVENT_TIME_INVALID", "occurred_utc and recorded_utc must be RFC3339 UTC strings")
    if not is_host_id(event["host_id"]):
        raise _err("EVENT_HOST_ID_INVALID", "host_id is invalid")
    _require_str(event["display_run_id"], label="display_run_id", max_length=128)
    producer = event["producer"]
    if not isinstance(producer, dict) or "component" not in producer or "version" not in producer:
        raise _err("EVENT_PRODUCER_INVALID", "producer must contain component and version")
    if set(producer) - {"component", "version", "instance_id"}:
        raise _err("EVENT_PRODUCER_INVALID", "producer has unexpected fields")
    if not PRODUCER_RE.fullmatch(str(producer["component"])):
        raise _err("EVENT_PRODUCER_INVALID", "producer.component is invalid")
    if not VERSION_RE.fullmatch(str(producer["version"])):
        raise _err("EVENT_PRODUCER_INVALID", "producer.version is invalid")
    if event["sync_scope"] not in {"remote", "local_only"}:
        raise _err("EVENT_SYNC_SCOPE_INVALID", "sync_scope is invalid")
    _validate_payload(event["event_type"], event["payload"])
    if event["event_type"] == "run_reserved":
        if event["attempt_uid"] is not None:
            raise _err("EVENT_SCOPE_INVALID", "run_reserved must be run-level (attempt_uid=null)")
    elif event["event_type"] == "outbox_recovered":
        if event["attempt_uid"] is not None:
            raise _err("EVENT_SCOPE_INVALID", "outbox_recovered must be run-level")
        if event["sync_scope"] != "local_only":
            raise _err("EVENT_SYNC_SCOPE_INVALID", "outbox_recovered must be local_only")
    elif event["event_type"] in {
        "attempt_started",
        "attempt_heartbeat",
        "attempt_completed",
        "attempt_failed",
        "attempt_aborted",
    }:
        if event["attempt_uid"] is None:
            raise _err("EVENT_SCOPE_INVALID", f"{event['event_type']} requires attempt_uid")
    if event["prev_record_sha256"] is not None and not _is_sha(event["prev_record_sha256"]):
        raise _err("EVENT_CHAIN_SHA_INVALID", "prev_record_sha256 must be null or sha256")
    if expected_prev is not UNSPECIFIED and event["prev_record_sha256"] != expected_prev:
        raise _err(
            "OUTBOX_CHAIN_MISMATCH",
            f"prev_record_sha256 mismatch: expected={expected_prev} actual={event['prev_record_sha256']}",
        )
    expected_key = expected_idempotency_key(
        event["run_uid"], event["attempt_uid"], event["event_type"], event["event_sequence"]
    )
    if event["idempotency_key"] != expected_key:
        raise _err(
            "T14_IDEMPOTENCY_MISMATCH",
            f"idempotency_key mismatch: expected={expected_key} actual={event['idempotency_key']}",
        )
    if not _is_sha(event["record_sha256"]):
        raise _err("EVENT_RECORD_SHA_INVALID", "record_sha256 must be sha256")
    if check_record_sha:
        actual = compute_record_sha256(event)
        if actual != event["record_sha256"]:
            raise _err(
                "T14_RECORD_SHA256_MISMATCH",
                f"record_sha256 mismatch: stored={event['record_sha256']} computed={actual}",
            )
    if base_dir is not None:
        # Validate payload path fields against a base without requiring the
        # target to exist.  This is a separation check, not a file existence
        # check.
        _validate_payload_paths_under_base(event["payload"], base_dir)
    return event


def _validate_payload_paths_under_base(payload: dict, base_dir: Path) -> None:
    keys = ("run_dir_relpath", "evidence_relpath", "relative_path", "output_relpath", "original_relpath", "quarantine_relpath")
    for key in keys:
        value = payload.get(key)
        if not isinstance(value, str) or not value:
            continue
        target = (Path(base_dir) / value).resolve()
        base = Path(base_dir).resolve()
        try:
            target.relative_to(base)
        except ValueError as exc:
            raise _err(
                "EVENT_RELATIVE_PATH_ESCAPE",
                f"payload.{key} escapes base directory: {value!r}",
            ) from exc


def validate_event_chain(
    events: Iterable[dict],
    *,
    start_prev: str | None | object = UNSPECIFIED,
) -> list[dict]:
    """Validate every record and the prev/record SHA chain in order.

    The first record is required to have ``prev_record_sha256=null`` unless a
    verified checkpoint hash is supplied explicitly.
    """
    checked: list[dict] = []
    prev: str | None | object = None if start_prev is UNSPECIFIED else start_prev
    for index, event in enumerate(events):
        validate_event(event, expected_prev=prev)
        prev = event["record_sha256"]
        checked.append(event)
    return checked
