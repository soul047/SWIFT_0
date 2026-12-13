#!/usr/bin/env python3
"""T14 run/attempt/sync state definitions and transition guards.

The local SQLite registry and the fake remote projection must use the same
status vocabulary.  This module is intentionally dependency-free so both
sides can share it without importing each other.
"""

from __future__ import annotations

RUN_STATUSES = frozenset(
    {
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
)

ATTEMPT_STATUSES = frozenset(
    {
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
)

SYNC_STATUSES = frozenset({"pending", "retry", "synced", "dead_letter", "local_only"})

RUN_TERMINAL = frozenset(
    {
        "completed",
        "failed",
        "aborted",
        "interrupted",
        "failed_before_start",
        "abandoned",
        "quarantined",
    }
)

ATTEMPT_TERMINAL = frozenset(
    {
        "completed",
        "failed",
        "aborted",
        "interrupted",
        "failed_before_start",
        "unknown",
        "suspected",
    }
)

RUN_TRANSITIONS: dict[str, frozenset[str]] = {
    "reserved": frozenset(
        {"running", "interrupted", "failed_before_start", "abandoned", "quarantined"}
    ),
    "running": frozenset({"completed", "failed", "aborted", "interrupted", "quarantined"}),
    "completed": frozenset({"quarantined"}),
    "failed": frozenset({"quarantined"}),
    "aborted": frozenset({"quarantined"}),
    "interrupted": frozenset({"quarantined"}),
    "failed_before_start": frozenset({"quarantined"}),
    "abandoned": frozenset({"quarantined"}),
    "quarantined": frozenset(),
}

ATTEMPT_TRANSITIONS: dict[str, frozenset[str]] = {
    "starting": frozenset(
        {
            "running",
            "failed",
            "aborted",
            "interrupted",
            "failed_before_start",
            "unknown",
            "suspected",
        }
    ),
    "running": frozenset(
        {
            "completed",
            "failed",
            "aborted",
            "interrupted",
            "unknown",
            "suspected",
        }
    ),
    "completed": frozenset({"unknown", "suspected"}),
    "failed": frozenset({"unknown", "suspected"}),
    "aborted": frozenset({"unknown", "suspected"}),
    "interrupted": frozenset({"unknown", "suspected"}),
    "failed_before_start": frozenset({"unknown", "suspected"}),
    "unknown": frozenset({"suspected", "interrupted", "failed_before_start"}),
    "suspected": frozenset({"unknown", "interrupted", "failed_before_start"}),
}


class StateTransitionError(ValueError):
    """A stable state-machine rejection code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def validate_transition(kind: str, current: str, target: str) -> None:
    """Allow an idempotent same-state write or a declared transition."""
    if current == target:
        return
    table = RUN_TRANSITIONS if kind == "run" else ATTEMPT_TRANSITIONS
    allowed = table.get(current)
    if allowed is None or target not in allowed:
        raise StateTransitionError(
            "INVALID_STATE_TRANSITION",
            f"{kind} transition is not allowed: {current} -> {target}",
        )
