"""T14 local-first runtime prototype.

This package is intentionally isolated from the operational T8 runner.  It
contains ID/profile helpers and the SQLite Registry+Outbox prototype used by
the sandbox-only B3/B4 tests.
"""

__all__ = ["ids", "profile", "events", "sqlite_store", "sync"]
__version__ = "0.1.0-prototype"
