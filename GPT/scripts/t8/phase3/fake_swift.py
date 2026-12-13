#!/usr/bin/env python3
"""Fake SWIFT binary for T8 Phase 3 isolated tests.

Never performs a real simulation. Writes fixed-byte HDF5 placeholders so the
protection layer can be exercised without an HDF5 library.
"""

from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path

PARAM = next((arg for arg in sys.argv[1:] if arg.lower().endswith((".yml", ".yaml"))), None)
MODE = os.environ.get("T8_FAKE_MODE", "success")
RUN_DIR = Path.cwd()


def log(message: str) -> None:
    print(message, flush=True)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def snapshots(count: int) -> None:
    for index in range(count):
        write(
            RUN_DIR / "snapshots" / f"t4_impact_r99_{index:04d}.hdf5",
            f"fake HDF5 snapshot {index} mode={MODE}\n",
        )


def finish_outputs() -> None:
    write(RUN_DIR / "statistics.txt", f"fake statistics mode={MODE}\n")
    write(RUN_DIR / "restart" / "swift_000000.rst", f"fake restart mode={MODE}\n")
    write(RUN_DIR / "snapshots" / "t4_impact_r99.xmf", f"fake xmf mode={MODE}\n")


def main() -> int:
    log(f"FAKE_SWIFT_START pid={os.getpid()} mode={MODE}")
    if PARAM is None:
        log("FAKE_SWIFT_NO_PARAM")
        return 65
    log(f"FAKE_SWIFT_PARAM {PARAM}")
    if MODE == "success":
        snapshots(3)
        finish_outputs()
        log("FAKE_SWIFT_DONE success")
        return 0
    if MODE == "fail":
        snapshots(1)
        log("FAKE_SWIFT_DONE fail")
        return 1
    if MODE == "diskfull":
        snapshots(1)
        log("FAKE_SWIFT_DONE diskfull")
        return 28
    if MODE == "selfmod":
        snapshots(3)
        finish_outputs()
        self_path = os.environ.get("T8_SELF_PATH")
        if self_path:
            with open(self_path, "a", encoding="utf-8") as handle:
                handle.write(f"\n# modified by fake selfmod at {time.time()}\n")
        log("FAKE_SWIFT_DONE selfmod")
        return 0
    if MODE == "sleep":
        snapshots(1)
        log(f"FAKE_SWIFT_READY pid={os.getpid()}")
        time.sleep(60)
        log("FAKE_SWIFT_DONE sleep")
        return 0
    if MODE == "brief_sleep":
        snapshots(1)
        finish_outputs()
        log(f"FAKE_SWIFT_READY pid={os.getpid()}")
        time.sleep(3)
        log("FAKE_SWIFT_DONE brief_sleep")
        return 0
    if MODE == "ignore_term":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        snapshots(1)
        log(f"FAKE_SWIFT_READY pid={os.getpid()}")
        time.sleep(30)
        log("FAKE_SWIFT_DONE ignore_term")
        return 0
    if MODE == "slowkill":
        snapshots(1)
        log(f"FAKE_SWIFT_READY pid={os.getpid()}")
        time.sleep(300)
        log("FAKE_SWIFT_DONE slowkill")
        return 0
    log(f"FAKE_SWIFT_UNKNOWN_MODE {MODE}")
    return 64


if __name__ == "__main__":
    sys.exit(main())
