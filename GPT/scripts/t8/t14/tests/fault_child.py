#!/usr/bin/env python3
"""Child process used by T14 crash-window tests.

It never starts SWIFT.  It only exercises the isolated SQLite prototype.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from t14.ids import new_run_uid
from t14.sqlite_store import SqliteRegistryOutbox


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--host-id", required=True)
    parser.add_argument("--display", required=True)
    parser.add_argument("--run-dir", required=True)
    parser.add_argument(
        "--mode",
        required=True,
        choices=[
            "before_transaction",
            "after_run_insert",
            "after_event_insert",
            "after_commit",
            "commit_mkdir",
            "start_attempt",
            "live_attempt",
            "fsync_failure",
            "reserve",
        ],
    )
    parser.add_argument("--run-uid", default=None)
    args = parser.parse_args()

    store = SqliteRegistryOutbox(args.db)
    store.initialize()
    run_uid = args.run_uid or new_run_uid()
    common = dict(
        host_id=args.host_id,
        display_run_id=args.display,
        stage="impact",
        body="combined",
        run_dir_relpath=args.run_dir,
        run_uid=run_uid,
    )

    if args.mode == "before_transaction":
        store.reserve_run(**common, fault="before_transaction")
    elif args.mode == "after_run_insert":
        store.reserve_run(**common, fault="after_run_insert")
    elif args.mode == "after_event_insert":
        store.reserve_run(**common, fault="after_event_insert")
    elif args.mode == "after_commit":
        store.reserve_run(**common)
        os._exit(137)
    elif args.mode == "commit_mkdir":
        result = store.reserve_run(**common)
        store.commit_reservation(result.run_uid, result.token)
        run_dir = args.db.parent.parent / "runs" / args.run_dir
        run_dir.mkdir(parents=False, exist_ok=False)
        os._exit(137)
    elif args.mode == "start_attempt":
        result = store.reserve_run(**common)
        store.commit_reservation(result.run_uid, result.token)
        run_dir = args.db.parent.parent / "runs" / args.run_dir
        run_dir.mkdir(parents=False, exist_ok=False)
        store.start_attempt(
            run_uid=result.run_uid,
            pid=os.getpid(),
            command_sha256="a" * 64,
        )
        os._exit(137)
    elif args.mode == "live_attempt":
        result = store.reserve_run(**common)
        store.commit_reservation(result.run_uid, result.token)
        run_dir = args.db.parent.parent / "runs" / args.run_dir
        run_dir.mkdir(parents=False, exist_ok=False)
        attempt = store.start_attempt(
            run_uid=result.run_uid,
            pid=os.getpid(),
            command_sha256="b" * 64,
        )
        print(
            json.dumps(
                {
                    "run_uid": result.run_uid,
                    "attempt_uid": attempt.attempt_uid,
                    "pid": os.getpid(),
                },
                sort_keys=True,
            ),
            flush=True,
        )
        time.sleep(120)
    elif args.mode == "fsync_failure":
        try:
            store.reserve_run(**common, fault="before_commit_fsync")
        except OSError as exc:
            print(json.dumps({"error": str(exc)}, sort_keys=True))
            return 42
        return 43
    elif args.mode == "reserve":
        try:
            result = store.reserve_run(**common)
            print(json.dumps({"ok": True, "run_uid": result.run_uid}, sort_keys=True))
            return 0
        except Exception as exc:
            print(
                json.dumps(
                    {"ok": False, "code": getattr(exc, "code", type(exc).__name__), "message": str(exc)},
                    sort_keys=True,
                )
            )
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
