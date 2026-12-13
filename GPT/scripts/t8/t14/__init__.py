"""T14 local-first runtime prototype: B3 ID/profile layer.

This package is intentionally isolated from the operational T8 runner.  B3
adds UUIDv7 identity helpers and the Host Profile loader; the SQLite
Registry+Outbox layer is added separately by B4.
"""

__all__ = ["ids", "profile"]
__version__ = "0.1.0-prototype"
