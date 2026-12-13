#!/usr/bin/env python3
"""T14 WSL dry-run preparation script.

This script is deliberately restricted to a fresh directory under the system
temporary directory.  It creates a fixture Host Profile, SQLite Registry+Outbox,
a new RUN_DIR, a manifest, and a harmless fake process.  It never invokes
SWIFT, never uses an operational profile/Registry/RUNS_ROOT, and never contacts
Supabase.

Actual WSL ext4 validation requires separate approval.  The script is meant to
be run first on a disposable path such as /tmp/t14-wsl-dryrun-*.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

from t14.profile import load_profile_fixture
from t14.runner import Runner
from t14.sqlite_store import SqliteRegistryOutbox
from t14.sync import FakeSupabase, SyncWorker


def _profile(root: Path) -> dict:
    control = root / "control"
    return {
        "schema_version": "1.0",
        "host_id": "host-wsl-dryrun-01",
        "host_label": "WSL dry-run fixture",
        "role": "education",
        "os": "windows-wsl2",
        "wsl": {
            "distro": "Ubuntu",
            "control_root": str(control),
            "runs_root": str(control / "runs"),
            "registry_path": str(control / "registry" / "RUN_REGISTRY.json"),
            "outbox_path": str(control / "outbox" / "events.jsonl"),
        },
        "swift": {
            "impact_binary": "/opt/swift/bin/swift",
            "settling_binary": "/opt/swift-settling/bin/swift",
            "python": "/opt/venv/bin/python",
            "eos_path": "/opt/swift/eos",
        },
        "resources": {"cpu_threads": 4, "memory_limit_gib": 8, "viewer_port": 8501},
        "render": {"backend": "cpu", "gpu_device": None, "width": 1920, "height": 1080, "fps": 30},
        "gpu": {"physics_device": None, "render_device": None, "shared": False},
        "windows": {
            "data_root": "D:\\SWIFT_DATA",
            "render_root": "D:\\SWIFT_DATA\\render",
            "final_video_root": "D:\\SWIFT_DATA\\final",
        },
    }


def _validate_root(root: Path) -> Path:
    resolved = root.expanduser().resolve()
    temp_root = Path(tempfile.gettempdir()).resolve()
    try:
        resolved.relative_to(temp_root)
    except ValueError as exc:
        raise SystemExit(
            f"refusing non-temp dry-run root: {resolved}; use a fresh path under {temp_root}"
        ) from exc
    forbidden = (
        Path("/home/soulm/SWIFT_0"),
        Path("/home/soulm/SWIFT"),
        Path("/mnt/d/SWIFT_DATA"),
    )
    for protected in forbidden:
        try:
            resolved.relative_to(protected)
        except ValueError:
            continue
        raise SystemExit(f"refusing operational/protected path: {resolved}")
    if resolved.exists() and any(resolved.iterdir()):
        raise SystemExit(f"refusing non-empty dry-run root: {resolved}")
    return resolved


def run_dryrun(root: Path) -> dict:
    root = _validate_root(root)
    root.mkdir(parents=True, exist_ok=True)
    for sub in ("runs", "registry", "outbox"):
        (root / "control" / sub).mkdir(parents=True, exist_ok=True)
    profile = load_profile_fixture(_profile(root), require_filesystem=True)
    store = SqliteRegistryOutbox(profile.sqlite_path)
    store.initialize()
    store.register_host(profile)
    runner = Runner(store, profile)
    try:
        running = runner.start_run(display_run_id="wsl-dryrun-01")
        outcome = runner.finish_run(running, snapshot_count=0)
        adapter = FakeSupabase()
        sync = SyncWorker(store, adapter).sync_once()
        return {
            "status": "PASS",
            "root": str(root),
            "run_uid": outcome.run_uid,
            "attempt_uid": outcome.attempt_uid,
            "run_status": store.get_runs()[0]["status"],
            "attempt_status": store.get_attempts()[0]["status"],
            "manifest_sha256": outcome.manifest_sha256,
            "sha256sums_sha256": outcome.sha256sums_sha256,
            "artifact_event_count": len(outcome.artifact_event_ids),
            "sync": sync,
            "auto_kill": False,
            "auto_restart": False,
            "swift_invoked": False,
            "supabase_connected": False,
        }
    finally:
        runner.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        type=Path,
        help="fresh temp directory; must be under the system temp root",
    )
    parser.add_argument(
        "--report",
        type=Path,
        help="report path (default: <root>/WSL_DRYRUN_RESULT.json)",
    )
    args = parser.parse_args()
    root = args.root or Path(tempfile.mkdtemp(prefix="t14-wsl-dryrun-"))
    result = run_dryrun(root)
    report_path = args.report or (Path(result["root"]) / "WSL_DRYRUN_RESULT.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: result[k] for k in ("status", "root", "run_status", "attempt_status")}, indent=2))
    print(f"REPORT={report_path}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
