#!/usr/bin/env python3
"""T14 global identity helpers.

Only UUIDv7 is accepted for new run/attempt/event identities.  The existing
display RUN_ID remains a human-readable label and is never used as the global
uniqueness key.  Legacy IDs are not rewritten by this module.
"""

from __future__ import annotations

import re
import secrets
import sys
import threading
import time
import uuid
from dataclasses import dataclass

UUID7_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_HOST_ID_RE = re.compile(r"^host-[a-z0-9][a-z0-9-]{2,62}$")
_DISPLAY_MAX = 128

_lock = threading.Lock()
_last_ms = -1
_last_rand_a = 0


class IdentityError(ValueError):
    """A stable identity validation error."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def require_supported_python(minimum: tuple[int, int] = (3, 10)) -> None:
    """Fail clearly instead of relying on syntax the runtime cannot import."""
    if sys.version_info < minimum:
        raise RuntimeError(
            f"T14 requires Python >= {minimum[0]}.{minimum[1]}; "
            f"running {sys.version_info.major}.{sys.version_info.minor}"
        )


def uuid7() -> str:
    """Return a new lowercase UUIDv7 string.

    The implementation follows RFC 9562: 48-bit Unix milliseconds, version 7,
    12-bit rand_a, RFC 4122 variant, and 62-bit rand_b.  A process-local lock
    keeps values strictly time-ordered for callers that generate several IDs
    within the same millisecond.  Cross-process ordering is not a guarantee.
    """
    global _last_ms, _last_rand_a
    with _lock:
        now_ms = int(time.time() * 1000) & ((1 << 48) - 1)
        if now_ms < _last_ms:
            # A clock regression must not produce a UUID that sorts before an
            # earlier local UUID.  Event ordering still uses event_sequence,
            # never wall-clock time.
            now_ms = _last_ms
        if now_ms == _last_ms:
            _last_rand_a = (_last_rand_a + 1) & 0xFFF
            if _last_rand_a == 0:
                now_ms = (_last_ms + 1) & ((1 << 48) - 1)
        else:
            _last_rand_a = secrets.randbits(12)
        _last_ms = now_ms
        rand_b = secrets.randbits(62)
        value = (
            (now_ms << 80)
            | (0x7 << 76)
            | (_last_rand_a << 64)
            | (0b10 << 62)
            | rand_b
        )
        return str(uuid.UUID(int=value))


def is_uuid7(value: object) -> bool:
    """Return True only for a canonical lowercase UUIDv7 string."""
    if not isinstance(value, str) or not UUID7_RE.fullmatch(value):
        return False
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError):
        return False
    return parsed.version == 7 and parsed.variant == uuid.RFC_4122


def validate_uuid7(value: object, *, label: str = "uid") -> str:
    if not is_uuid7(value):
        raise IdentityError("UUID7_REQUIRED", f"{label} must be a canonical UUIDv7: {value!r}")
    return value  # type: ignore[return-value]


def uuid7_time_ms(value: str) -> int:
    """Extract the 48-bit millisecond timestamp from a UUIDv7."""
    validate_uuid7(value)
    return uuid.UUID(value).int >> 80


def is_host_id(value: object) -> bool:
    return isinstance(value, str) and bool(_HOST_ID_RE.fullmatch(value))


def validate_host_id(value: object) -> str:
    if not is_host_id(value):
        raise IdentityError("HOST_ID_INVALID", f"host_id is invalid: {value!r}")
    return value  # type: ignore[return-value]


def validate_display_run_id(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > _DISPLAY_MAX:
        raise IdentityError(
            "DISPLAY_RUN_ID_INVALID",
            "display_run_id must be a non-empty string of at most 128 characters",
        )
    if any(ch in value for ch in ("\x00", "\n", "\r", "\t")):
        raise IdentityError("DISPLAY_RUN_ID_INVALID", "display_run_id contains a control character")
    return value


def new_run_uid() -> str:
    return uuid7()


def new_attempt_uid() -> str:
    return uuid7()


def new_event_id() -> str:
    return uuid7()


@dataclass(frozen=True)
class RunIdentity:
    """Separated identities used by the SQLite prototype and future runner."""

    run_uid: str
    display_run_id: str
    host_id: str

    def __post_init__(self) -> None:
        validate_uuid7(self.run_uid, label="run_uid")
        validate_display_run_id(self.display_run_id)
        validate_host_id(self.host_id)


@dataclass(frozen=True)
class AttemptIdentity:
    attempt_uid: str
    run_uid: str
    attempt_no: int

    def __post_init__(self) -> None:
        validate_uuid7(self.attempt_uid, label="attempt_uid")
        validate_uuid7(self.run_uid, label="run_uid")
        if not isinstance(self.attempt_no, int) or isinstance(self.attempt_no, bool) or self.attempt_no < 1:
            raise IdentityError("ATTEMPT_NO_INVALID", "attempt_no must be a positive integer")


def new_run_identity(*, display_run_id: str, host_id: str) -> RunIdentity:
    return RunIdentity(run_uid=new_run_uid(), display_run_id=display_run_id, host_id=host_id)


def new_attempt_identity(*, run_uid: str, attempt_no: int) -> AttemptIdentity:
    return AttemptIdentity(attempt_uid=new_attempt_uid(), run_uid=run_uid, attempt_no=attempt_no)


def ensure_distinct_ids(**ids: str | None) -> None:
    """Reject accidental reuse of one UUID in two identity slots."""
    seen: dict[str, str] = {}
    for name, value in ids.items():
        if value is None:
            continue
        validate_uuid7(value, label=name)
        if value in seen:
            raise IdentityError(
                "ID_REUSE",
                f"{name} reuses {seen[value]}: {value}",
            )
        seen[value] = name
