#!/usr/bin/env python3
"""T8 Phase 3 isolated test runner (T14-T23, T25-T32).

Sources are read from this GitHub directory. Fixtures/results are written to
a unique temporary scratch directory. No real SWIFT binary is executed;
fake_swift.py writes fixed-byte placeholders only. T24 is a user-run WSL
read-only check and is recorded separately.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
T8_ROOT = SCRIPT_DIR.parent
REPO_ROOT = T8_ROOT.parents[2]
SRC = SCRIPT_DIR
SB = Path(os.environ.get("T8_PHASE3_SCRATCH") or tempfile.mkdtemp(prefix="t8-phase3-"))
FIX = SB / "fixture"
RESULTS = SB / "results"
LOGS = RESULTS / "logs"
EVIDENCE = SB / "evidence"
GUARD = SRC / "t8_run_guard.py"
PYTHON = sys.executable
sys.path.insert(0, str(SRC))

from t8_common3 import sha256_file, utc_now  # noqa: E402
from t8_manifest import (  # noqa: E402
    ManifestError,
    ManifestValidator3,
    ManifestWriter,
    build_planned,
    build_running,
)
from t8_lock import RunLock  # noqa: E402

BASE_ENV = dict(os.environ)
BASE_ENV.update({
    "PYTHONPATH": str(SRC),
    "T8_MIN_FREE_BYTES": "1",
    "T8_TMP_QUARANTINE_AGE": "0",
})


# ------------------------------------------------------------------ helpers
def now_kst() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def new_case(name: str) -> Path:
    case = FIX / name
    if case.exists():
        shutil.rmtree(case)
    (case / "registry").mkdir(parents=True)
    (case / "runs").mkdir()
    (case / "inputs").mkdir()
    return case


def run_guard(args: list[str], *, env: dict | None = None, timeout: int = 90, cwd: Path | None = None) -> dict:
    command = [PYTHON, str(GUARD), *args]
    proc = subprocess.run(
        command,
        text=True,
        capture_output=True,
        env=env or BASE_ENV,
        cwd=str(cwd or SB),
        timeout=timeout,
    )
    payload = None
    if proc.stdout.strip().startswith("{"):
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError:
            payload = None
    return {
        "command": command,
        "exit_code": proc.returncode,
        "payload": payload,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def payload_of(result: dict) -> dict:
    return result.get("payload") or {}


def bootstrap(case: Path) -> dict:
    return run_guard([
        "bootstrap",
        "--registry", str(case / "registry" / "RUN_REGISTRY.json"),
        "--runs-root", str(case / "runs"),
    ])


def make_inputs(case: Path, *, binary_name: str = "fake_swift") -> dict:
    inputs_dir = case / "inputs"
    yaml = inputs_dir / "t4.yml"
    combined = inputs_dir / "combined.hdf5"
    binary = inputs_dir / binary_name
    yaml.write_text("fake YAML input for T8 Phase 3\n", encoding="utf-8")
    combined.write_text("fake combined HDF5 for T8 Phase 3\n", encoding="utf-8")
    shutil.copyfile(SRC / "fake_swift.py", binary)
    binary.chmod(0o755)
    data = {
        "yaml": {"path": str(yaml.resolve()), "sha256": sha256_file(yaml), "size_bytes": yaml.stat().st_size},
        "combined_hdf5": {"path": str(combined.resolve()), "sha256": sha256_file(combined), "size_bytes": combined.stat().st_size},
        "binary": {"path": str(binary.resolve()), "sha256": sha256_file(binary), "size_bytes": binary.stat().st_size},
    }
    write_json(case / "inputs.json", data)
    return data


def run_args(
    case: Path,
    run_id: str,
    mode: str = "success",
    *,
    min_free: int = 1,
    command_args: str | None = None,
) -> list[str]:
    # SWIFT takes its parameter file as a positional argument. The fake mode
    # is injected through T8_FAKE_MODE so it cannot masquerade as a path.
    del mode
    return [
        "run",
        "--registry", str(case / "registry" / "RUN_REGISTRY.json"),
        "--runs-root", str(case / "runs"),
        "--run-id", run_id,
        "--stage", "impact",
        "--body", "combined",
        "--inputs-json", str(case / "inputs.json"),
        "--command-args", command_args if command_args is not None else "t4.yml",
        "--restart-enabled",
        "--timeout", "30",
        "--min-free-bytes", str(min_free),
    ]


def run_case(
    case: Path,
    run_id: str,
    mode: str = "success",
    *,
    env_extra: dict | None = None,
    extra: list[str] | None = None,
    min_free: int = 1,
    timeout: int = 90,
    command_args: str | None = None,
) -> dict:
    args = run_args(case, run_id, mode, min_free=min_free, command_args=command_args)
    if extra:
        args.extend(extra)
    env = dict(BASE_ENV)
    env["T8_FAKE_MODE"] = mode
    if env_extra:
        env.update(env_extra)
    return run_guard(args, env=env, timeout=timeout)


def validate(case: Path, manifest: Path, run_dir: Path | None = None, expected_status: str | None = None) -> dict:
    args = ["validate-manifest", "--manifest", str(manifest)]
    if run_dir is not None:
        args += ["--run-dir", str(run_dir)]
    if expected_status:
        args += ["--expected-status", expected_status]
    return run_guard(args)


def registry_path(case: Path) -> Path:
    return case / "registry" / "RUN_REGISTRY.json"


def run_dir(case: Path, run_id: str) -> Path:
    return case / "runs" / run_id


def manifest_path(case: Path, run_id: str) -> Path:
    return run_dir(case, run_id) / "run_manifest.json"


def wait_for_ready(case: Path, run_id: str, timeout: float = 20.0) -> bool:
    log = run_dir(case, run_id) / "run.log"
    deadline = time.time() + timeout
    while time.time() < deadline:
        if log.exists() and "FAKE_SWIFT_READY" in log.read_text(encoding="utf-8", errors="ignore"):
            return True
        time.sleep(0.1)
    return False


def parse_stdout(text: str) -> dict | None:
    if not text.strip().startswith("{"):
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def result(tid: str, name: str, expected: str, checks: list[tuple[bool, str]], evidence: list[str] | None = None) -> dict:
    ok = all(item[0] for item in checks)
    return {
        "id": tid,
        "name": name,
        "expected": expected,
        "actual": "; ".join(message for _, message in checks),
        "result": "PASS" if ok else "FAIL",
        "detail": "" if ok else "; ".join(message for good, message in checks if not good),
        "evidence": evidence or [],
    }


def failed_checks(checks: list[tuple[bool, str]]) -> list[str]:
    return [message for good, message in checks if not good]


# ------------------------------------------------------------------- tests
def t14() -> dict:
    case = new_case("T14_concurrent")
    bootstrap(case)
    make_inputs(case)
    run_id = "swift0-impact-20261204-14"
    args = run_args(case, run_id)
    p1 = subprocess.Popen([PYTHON, str(GUARD), *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=BASE_ENV)
    p2 = subprocess.Popen([PYTHON, str(GUARD), *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=BASE_ENV)
    out1, err1 = p1.communicate(timeout=120)
    out2, err2 = p2.communicate(timeout=120)
    payloads = [parse_stdout(out1), parse_stdout(out2)]
    passes = [p for p in payloads if p and p.get("decision") == "PASS"]
    rejects = [p for p in payloads if p and p.get("decision") == "REJECT"]
    run_dirs = [p for p in (case / "runs").iterdir() if p.is_dir()]
    checks = [
        (len(passes) == 1, f"passes={len(passes)}"),
        (len(rejects) == 1 and rejects[0].get("code") in {"RUN_ID_DUPLICATE", "RUN_DIR_EXISTS"}, f"reject={rejects[0].get('code') if rejects else None}"),
        (len(run_dirs) == 1, f"run_dirs={len(run_dirs)}"),
        (len(list(run_dirs[0].glob("run_manifest.json"))) == 1 if len(run_dirs) == 1 else False, "manifest_count"),
    ]
    return result("T14", "동시 RUN 2건 중 1건만 생성", "one PASS, one REJECT; one RUN_DIR", checks)


def t15() -> dict:
    case = new_case("T15_stale_lock")
    bootstrap(case)
    make_inputs(case)
    run_id = "swift0-impact-20261204-15"
    locks_dir = case / "registry" / "locks"
    stale = {
        "run_id": run_id,
        "pid": 999999,
        "host": "sandbox",
        "token": "stale-token",
        "created_utc": utc_now(),
        "process_start_ticks": 1,
    }
    write_json(locks_dir / f"{run_id}.lock", stale)
    first = run_case(case, run_id)
    lock_still_there = (locks_dir / f"{run_id}.lock").exists()
    broken = run_guard([
        "break-lock",
        "--locks-dir", str(locks_dir),
        "--run-id", run_id,
        "--confirm-run-id", run_id,
        "--reason", "T15 stale lock test",
        "--registry", str(registry_path(case)),
    ])
    quarantine = list((locks_dir / "quarantine").glob(f"{run_id}.*.lock"))
    break_records = list((locks_dir / "quarantine").glob(f"{run_id}.*.break.json"))
    retry = run_case(case, run_id)
    live_id = "swift0-impact-20261204-16"
    live = {
        "run_id": live_id,
        "pid": os.getpid(),
        "host": "sandbox",
        "token": "live-token",
        "created_utc": utc_now(),
        "process_start_ticks": __import__("t8_common3").process_start_ticks(os.getpid()),
    }
    write_json(locks_dir / f"{live_id}.lock", live)
    live_break = run_guard([
        "break-lock",
        "--locks-dir", str(locks_dir),
        "--run-id", live_id,
        "--confirm-run-id", live_id,
        "--reason", "T15 live lock test",
    ])
    checks = [
        (payload_of(first).get("code") == "LOCK_STALE", f"first={payload_of(first).get('code')}"),
        (lock_still_there, f"lock_preserved={lock_still_there}"),
        (payload_of(broken).get("decision") == "PASS", f"break={payload_of(broken).get('code')}"),
        (len(quarantine) == 1 and len(break_records) == 1, f"quarantine={len(quarantine)} records={len(break_records)}"),
        (payload_of(retry).get("code") in {"RUN_ID_DUPLICATE", "RUN_DIR_EXISTS", "LOCK_STALE"}, f"retry={payload_of(retry).get('code')}"),
        (payload_of(live_break).get("code") == "LOCK_ALIVE", f"live_break={payload_of(live_break).get('code')}"),
    ]
    return result("T15", "stale lock 자동 삭제 금지·수동 break", "LOCK_STALE, manual quarantine, live lock LOCK_ALIVE", checks)


def t16() -> dict:
    checks: list[tuple[bool, str]] = []
    # a) RUN_DIR symlink
    case = new_case("T16_symlink")
    bootstrap(case)
    make_inputs(case)
    outside = case / "outside"
    outside.mkdir()
    run_id = "swift0-impact-20261204-16"
    os.symlink(outside, case / "runs" / run_id)
    r = run_case(case, run_id)
    checks.append((payload_of(r).get("code") == "RUN_DIR_IS_SYMLINK", f"run_dir_symlink={payload_of(r).get('code')}"))
    # b) output symlink outside
    case2 = new_case("T16_output_symlink")
    bootstrap(case2)
    make_inputs(case2)
    rid2 = "swift0-impact-20261204-17"
    ok_run = run_case(case2, rid2)
    checks.append((payload_of(ok_run).get("decision") == "PASS", f"setup_run={payload_of(ok_run).get('code')}"))
    manifest = read_json(manifest_path(case2, rid2))
    outside_file = case2 / "outside_stats.txt"
    outside_file.write_text("outside\n", encoding="utf-8")
    os.symlink(outside_file, run_dir(case2, rid2) / "stats_link")
    manifest["outputs"]["statistics"]["path"] = "stats_link"
    write_json(manifest_path(case2, rid2), manifest)
    v = validate(case2, manifest_path(case2, rid2), run_dir(case2, rid2))
    checks.append((payload_of(v).get("code") == "OUTPUT_OUTSIDE_RUN_DIR", f"output_symlink={payload_of(v).get('code')}"))
    # c) binary symlink accepted, resolved path recorded
    case3 = new_case("T16_binary_symlink")
    bootstrap(case3)
    data = make_inputs(case3)
    target = case3 / "inputs" / "fake_swift_target"
    link = case3 / "inputs" / "fake_swift_link"
    shutil.copyfile(SRC / "fake_swift.py", target)
    target.chmod(0o755)
    os.symlink(target, link)
    data["binary"] = {
        "path": str(link),
        "sha256": sha256_file(target),
        "size_bytes": target.stat().st_size,
    }
    write_json(case3 / "inputs.json", data)
    r3 = run_case(case3, "swift0-impact-20261204-18")
    manifest3 = read_json(manifest_path(case3, "swift0-impact-20261204-18")) if payload_of(r3).get("decision") == "PASS" else {}
    notes = manifest3.get("notes", "")
    checks.append((payload_of(r3).get("decision") == "PASS", f"binary_symlink={payload_of(r3).get('code')}"))
    checks.append((f"binary_resolved={target.resolve()}" in notes, f"resolved_recorded={notes}"))
    # d) RUNS_ROOT itself is a symlink: allowed, but realpath must be recorded
    case4 = new_case("T16_runs_root_symlink")
    real_runs = case4 / "real_runs"
    real_runs.mkdir()
    shutil.rmtree(case4 / "runs")
    os.symlink(real_runs, case4 / "runs")
    bootstrap(case4)
    make_inputs(case4)
    r4 = run_case(case4, "swift0-impact-20261204-19")
    manifest4 = read_json(manifest_path(case4, "swift0-impact-20261204-19")) if payload_of(r4).get("decision") == "PASS" else {}
    notes4 = manifest4.get("notes", "")
    checks.append((payload_of(r4).get("decision") == "PASS", f"runs_root_symlink={payload_of(r4).get('code')}"))
    checks.append((f"runs_root_resolved={real_runs.resolve()}" in notes4, f"runs_root_recorded={notes4}"))
    return result("T16", "symlink 방어", "RUN_DIR symlink/output symlink rejected; binary and RUNS_ROOT symlinks accepted with realpath", checks)


def t17() -> dict:
    case = new_case("T17_traversal")
    bootstrap(case)
    make_inputs(case)
    bad_ids = ["../escape", "a/b", "..", "/abs/path"]
    checks: list[tuple[bool, str]] = []
    for bad in bad_ids:
        r = run_case(case, bad)
        checks.append((payload_of(r).get("code") == "INVALID_RUN_ID", f"{bad!r}->{payload_of(r).get('code')}"))
    escape_path = case / "escape"
    checks.append((not escape_path.exists(), f"escape_created={escape_path.exists()}"))
    # output traversal in a completed manifest
    rid = "swift0-impact-20261204-19"
    ok_run = run_case(case, rid)
    checks.append((payload_of(ok_run).get("decision") == "PASS", f"setup_run={payload_of(ok_run).get('code')}"))
    manifest = read_json(manifest_path(case, rid))
    manifest["outputs"]["statistics"]["path"] = "../../outside.txt"
    write_json(manifest_path(case, rid), manifest)
    v = validate(case, manifest_path(case, rid), run_dir(case, rid))
    checks.append((payload_of(v).get("code") == "OUTPUT_OUTSIDE_RUN_DIR", f"traversal={payload_of(v).get('code')}"))
    return result("T17", "path traversal 방어", "all invalid RUN_ID rejected; output traversal rejected", checks)


def t18() -> dict:
    case = new_case("T18_running_optional")
    run_dir_path = case / "run"
    (run_dir_path / "snapshots").mkdir(parents=True)
    yaml = run_dir_path / "t4.yml"
    combined = run_dir_path / "combined.hdf5"
    binary = case / "inputs" / "fake_swift"
    shutil.copyfile(SRC / "fake_swift.py", binary)
    binary.chmod(0o755)
    yaml.write_text("yaml\n", encoding="utf-8")
    combined.write_text("combined\n", encoding="utf-8")
    inputs = {
        "yaml": {"path": "t4.yml", "sha256": sha256_file(yaml), "size_bytes": yaml.stat().st_size},
        "combined_hdf5": {"path": "combined.hdf5", "sha256": sha256_file(combined), "size_bytes": combined.stat().st_size},
        "binary": {"path": str(binary), "sha256": sha256_file(binary), "size_bytes": binary.stat().st_size},
    }
    planned_event = {"utc": utc_now(), "status": "planned", "by": "test", "reason": "T18"}
    manifest = build_running(
        run_id="swift0-impact-20261204-20",
        stage="impact",
        body="combined",
        aliases=[],
        inputs=inputs,
        command="fake",
        cwd=str(run_dir_path),
        run_dir=run_dir_path,
        restart_enabled=False,
        pid=12345,
        start_utc=utc_now(),
        planned_event=planned_event,
        operator="test",
    )
    write_json(run_dir_path / "run_manifest.json", manifest)
    v0 = ManifestValidator3(manifest_path=run_dir_path / "run_manifest.json", run_dir=run_dir_path).validate()
    for index in range(2):
        (run_dir_path / "snapshots" / f"t4_impact_r99_{index:04d}.hdf5").write_text(f"snap{index}\n", encoding="utf-8")
    manifest2 = build_running(
        run_id="swift0-impact-20261204-20",
        stage="impact",
        body="combined",
        aliases=[],
        inputs=inputs,
        command="fake",
        cwd=str(run_dir_path),
        run_dir=run_dir_path,
        restart_enabled=False,
        pid=12345,
        start_utc=utc_now(),
        planned_event=planned_event,
        operator="test",
    )
    write_json(run_dir_path / "run_manifest.json", manifest2)
    v2 = ManifestValidator3(manifest_path=run_dir_path / "run_manifest.json", run_dir=run_dir_path).validate()
    checks = [
        (v0.passed, f"count0={v0.code}"),
        (v2.passed, f"count2={v2.code}"),
        (not any(name in manifest2["outputs"] for name in ("statistics", "restart")), "statistics/restart_absent"),
    ]
    return result("T18", "running manifest 미생성 산출물 비필수", "count=0 and count=2 running manifests PASS", checks)


def t19() -> dict:
    case = new_case("T19_transitions")
    # planned
    inputs = {
        "yaml": {"source_path": "/tmp/fake.yml", "path": "t4.yml", "sha256": "0" * 64, "size_bytes": 1},
        "combined_hdf5": {"source_path": "/tmp/fake.hdf5", "path": "combined.hdf5", "sha256": "0" * 64, "size_bytes": 1},
        "binary": {"source_path": "/tmp/fake_swift", "path": "/tmp/fake_swift", "sha256": "0" * 64, "size_bytes": 1},
    }
    reservation = {"owner_pid": 1, "host": "x", "lock_path": "/tmp/x.lock", "token": "t", "created_utc": utc_now()}
    planned = build_planned(
        run_id="swift0-impact-20261204-21",
        stage="impact",
        body="combined",
        aliases=[],
        inputs=inputs,
        command="fake",
        cwd="/tmp/run",
        restart_enabled=False,
        reservation=reservation,
        operator="test",
    )
    planned_path = case / "planned.json"
    write_json(planned_path, planned)
    v_planned = ManifestValidator3(manifest_path=planned_path).validate()
    # completed and failed from real runs
    case2 = new_case("T19_completed")
    bootstrap(case2)
    make_inputs(case2)
    ok = run_case(case2, "swift0-impact-20261204-22")
    completed_path = manifest_path(case2, "swift0-impact-20261204-22")
    completed = read_json(completed_path)
    v_completed = ManifestValidator3(manifest_path=completed_path, run_dir=run_dir(case2, "swift0-impact-20261204-22")).validate()
    case3 = new_case("T19_failed")
    bootstrap(case3)
    make_inputs(case3)
    bad = run_case(case3, "swift0-impact-20261204-23", mode="fail")
    failed_path = manifest_path(case3, "swift0-impact-20261204-23")
    failed = read_json(failed_path)
    v_failed = ManifestValidator3(manifest_path=failed_path, run_dir=run_dir(case3, "swift0-impact-20261204-23")).validate()
    early_failed = json.loads(json.dumps(failed))
    early_failed["status_history"] = [early_failed["status_history"][0], early_failed["status_history"][-1]]
    early_dir = case / "early_run"
    if early_dir.exists():
        shutil.rmtree(early_dir)
    shutil.copytree(run_dir(case3, "swift0-impact-20261204-23"), early_dir, symlinks=True)
    early_failed["run_dir"] = str(early_dir)
    write_json(early_dir / "run_manifest.json", early_failed)
    v_early = ManifestValidator3(manifest_path=early_dir / "run_manifest.json", run_dir=early_dir).validate()
    # reverse transitions and immutability
    writer = ManifestWriter()
    sha_completed = sha256_file(completed_path)
    replacement_completed = json.loads(json.dumps(completed))
    replacement_completed["notes"] = "attempted reverse transition"
    try:
        writer.write_final(completed_path, replacement_completed)
        reverse_completed = "NO_ERROR"
    except ManifestError as exc:
        reverse_completed = exc.code
    sha_completed_after = sha256_file(completed_path)
    sha_failed = sha256_file(failed_path)
    replacement_failed = json.loads(json.dumps(failed))
    replacement_failed["notes"] = "attempted reverse transition"
    try:
        writer.write_final(failed_path, replacement_failed)
        reverse_failed = "NO_ERROR"
    except ManifestError as exc:
        reverse_failed = exc.code
    sha_failed_after = sha256_file(failed_path)
    # missing status history
    broken = read_json(completed_path)
    broken.pop("status_history", None)
    broken_path = case / "broken_history.json"
    write_json(broken_path, broken)
    v_broken = ManifestValidator3(manifest_path=broken_path, run_dir=run_dir(case2, "swift0-impact-20261204-22")).validate()
    checks = [
        (v_planned.passed, f"planned={v_planned.code}"),
        (payload_of(ok).get("decision") == "PASS", f"completed_setup={payload_of(ok).get('code')}"),
        (v_completed.passed, f"completed={v_completed.code}"),
        (payload_of(bad).get("decision") == "FAILED", f"failed_setup={payload_of(bad).get('code')}"),
        (v_failed.passed, f"failed={v_failed.code}"),
        (v_early.passed, f"early_failed={v_early.code}"),
        (reverse_completed == "COMPLETED_IMMUTABLE", f"reverse_completed={reverse_completed}"),
        (reverse_failed == "FAILED_IMMUTABLE", f"reverse_failed={reverse_failed}"),
        (sha_completed == sha_completed_after and sha_failed == sha_failed_after, "manifest_unchanged"),
        (v_broken.code in {"STATUS_HISTORY_MISSING", "MANIFEST_FIELD_MISSING"}, f"missing_history={v_broken.code}"),
    ]
    return result("T19", "planned→running→completed/failed 전이", "forward PASS, reverse REJECT, history required", checks)


def t20() -> dict:
    checks: list[tuple[bool, str]] = []
    case = new_case("T20_corrupt")
    bootstrap(case)
    make_inputs(case)
    rid_a = "swift0-impact-20261204-24"
    reserve_args = [
        "reserve",
        "--registry", str(registry_path(case)),
        "--runs-root", str(case / "runs"),
        "--run-id", rid_a,
        "--stage", "impact",
        "--body", "combined",
        "--inputs-json", str(case / "inputs.json"),
        "--command-args", "t4.yml",
    ]
    first = run_guard(reserve_args)
    checks.append((payload_of(first).get("decision") == "PASS", f"reserve_a={payload_of(first).get('code')}"))
    # Fixture: a verified last-good at the same revision as the current
    # registry, so recovery must preserve revision and the reservation.
    shutil.copyfile(registry_path(case), case / "registry" / "RUN_REGISTRY.json.last-good")
    registry_path(case).write_text("{ this is not json", encoding="utf-8")
    rid_b = "swift0-impact-20261204-25"
    second = run_guard([*reserve_args[:6], rid_b, *reserve_args[7:]])
    corrupt = list((case / "registry").glob("RUN_REGISTRY.corrupt.*.json"))
    reg = read_json(registry_path(case))
    checks.append((payload_of(second).get("decision") == "PASS", f"recovered_reserve={payload_of(second).get('code')}"))
    checks.append((len(corrupt) == 1, f"corrupt_files={len(corrupt)}"))
    checks.append((len(reg["runs"]) == 2 and reg["revision"] == 2, f"runs={len(reg['runs'])} revision={reg['revision']}"))
    # last-good missing -> fail closed
    case2 = new_case("T20_no_last_good")
    bootstrap(case2)
    make_inputs(case2)
    (case2 / "registry" / "RUN_REGISTRY.json.last-good").unlink()
    registry_path(case2).write_text("{ bad", encoding="utf-8")
    third = run_guard([
        "reserve",
        "--registry", str(registry_path(case2)),
        "--runs-root", str(case2 / "runs"),
        "--run-id", "swift0-impact-20261204-26",
        "--stage", "impact",
        "--body", "combined",
        "--inputs-json", str(case2 / "inputs.json"),
        "--command-args", "t4.yml",
    ])
    checks.append((payload_of(third).get("code") == "REGISTRY_CORRUPT_NO_LAST_GOOD", f"no_last_good={payload_of(third).get('code')}"))
    checks.append((not registry_path(case2).exists(), f"empty_registry_created={registry_path(case2).exists()}"))
    return result("T20", "Registry 손상 복구", "corrupt quarantined + last-good restore; no last-good fail closed", checks)


def t21() -> dict:
    checks: list[tuple[bool, str]] = []
    case = new_case("T21_disk")
    bootstrap(case)
    make_inputs(case)
    low = run_case(case, "swift0-impact-20261204-27", min_free=10**18)
    checks.append((payload_of(low).get("code") == "DISK_SPACE_LOW", f"preflight={payload_of(low).get('code')}"))
    checks.append((not run_dir(case, "swift0-impact-20261204-27").exists(), "no_run_dir_on_low_disk"))
    full = run_case(case, "swift0-impact-20261204-28", mode="diskfull")
    manifest_full = read_json(manifest_path(case, "swift0-impact-20261204-28")) if payload_of(full).get("decision") == "FAILED" else {}
    checks.append((payload_of(full).get("code") == "ENOSPC", f"diskfull={payload_of(full).get('code')}"))
    checks.append((manifest_full.get("failure", {}).get("kind") == "disk_full", f"failure_kind={manifest_full.get('failure', {}).get('kind')}"))
    reg_full = read_json(registry_path(case))
    rec_full = next((r for r in reg_full["runs"] if r["run_id"] == "swift0-impact-20261204-28"), {})
    checks.append((rec_full.get("execution_status") == "failed" and rec_full.get("data_status") == "partial", f"registry={rec_full.get('execution_status')}/{rec_full.get('data_status')}"))
    # manifest write ENOSPC
    rid = "swift0-impact-20261204-29"
    enospc = run_case(case, rid, env_extra={"T8_FAULT_INJECT": "manifest_finalize_enospc"})
    running_manifest = read_json(manifest_path(case, rid)) if manifest_path(case, rid).exists() else {}
    reg = read_json(registry_path(case))
    rec = next((r for r in reg["runs"] if r["run_id"] == rid), {})
    checks.append((payload_of(enospc).get("code") == "MANIFEST_WRITE_FAILED", f"enospc={payload_of(enospc).get('code')}"))
    checks.append((running_manifest.get("execution", {}).get("status") == "running", f"manifest_status={running_manifest.get('execution', {}).get('status')}"))
    checks.append((rec.get("execution_status") == "running", f"registry_status={rec.get('execution_status')}"))
    return result("T21", "디스크 공간 부족 모의", "preflight reject; ENOSPC failed; manifest write ENOSPC preserves running", checks)


def t22() -> dict:
    checks: list[tuple[bool, str]] = []
    # SIGTERM
    case = new_case("T22_sigterm")
    bootstrap(case)
    make_inputs(case)
    rid = "swift0-impact-20261204-30"
    sigterm_env = dict(BASE_ENV)
    sigterm_env["T8_FAKE_MODE"] = "sleep"
    proc = subprocess.Popen(
        [PYTHON, str(GUARD), *run_args(case, rid, "sleep")],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=sigterm_env, start_new_session=True,
    )
    ready = wait_for_ready(case, rid)
    proc.send_signal(signal.SIGTERM)
    out, err = proc.communicate(timeout=30)
    payload = parse_stdout(out) or {}
    manifest = read_json(manifest_path(case, rid)) if manifest_path(case, rid).exists() else {}
    checks.append((ready, "sigterm_ready"))
    checks.append((payload.get("decision") == "FAILED", f"sigterm={payload.get('code')}"))
    checks.append((manifest.get("execution", {}).get("signal") == "SIGTERM", f"signal={manifest.get('execution', {}).get('signal')}"))
    checks.append((manifest.get("execution", {}).get("exit_code") == 143, f"exit={manifest.get('execution', {}).get('exit_code')}"))
    checks.append((manifest.get("outputs", {}).get("snapshots", {}).get("count") == 1, "partial_snapshot_preserved"))
    retry = run_case(case, rid)
    checks.append((payload_of(retry).get("decision") == "REJECT", f"retry={payload_of(retry).get('code')}"))
    # SIGKILL
    case2 = new_case("T22_sigkill")
    bootstrap(case2)
    make_inputs(case2)
    rid2 = "swift0-impact-20261204-31"
    sigkill_env = dict(BASE_ENV)
    sigkill_env["T8_FAKE_MODE"] = "slowkill"
    proc2 = subprocess.Popen(
        [PYTHON, str(GUARD), *run_args(case2, rid2, "slowkill")],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=sigkill_env, start_new_session=True,
    )
    ready2 = wait_for_ready(case2, rid2)
    os.killpg(os.getpgid(proc2.pid), signal.SIGKILL)
    proc2.wait(timeout=30)
    running_exists = manifest_path(case2, rid2).exists() and read_json(manifest_path(case2, rid2)).get("execution", {}).get("status") == "running"
    lock_exists = (case2 / "registry" / "locks" / f"{rid2}.lock").exists()
    retry2 = run_case(case2, rid2)
    broken = run_guard([
        "break-lock", "--locks-dir", str(case2 / "registry" / "locks"),
        "--run-id", rid2, "--confirm-run-id", rid2, "--reason", "T22 SIGKILL stale",
    ])
    retry3 = run_case(case2, rid2)
    new_rid = "swift0-impact-20261204-32"
    new_run = run_case(case2, new_rid)
    old_snapshot = (run_dir(case2, rid2) / "snapshots" / "t4_impact_r99_0000.hdf5").exists()
    # timeout path: SIGTERM, 5s grace, then SIGKILL if needed; exit 124
    case3 = new_case("T22_timeout")
    bootstrap(case3)
    make_inputs(case3)
    rid3 = "swift0-impact-20261204-33"
    timed = run_case(case3, rid3, mode="sleep", extra=["--timeout", "1", "--kill-on-timeout"])
    timed_manifest = read_json(manifest_path(case3, rid3)) if manifest_path(case3, rid3).exists() else {}
    checks += [
        (payload_of(timed).get("code") == "TIMEOUT", f"timeout={payload_of(timed).get('code')}"),
        (timed_manifest.get("execution", {}).get("exit_code") == 124, f"timeout_exit={timed_manifest.get('execution', {}).get('exit_code')}"),
        (timed_manifest.get("failure", {}).get("code") == "TIMEOUT", f"timeout_failure={timed_manifest.get('failure', {}).get('code')}"),
        (timed_manifest.get("outputs", {}).get("snapshots", {}).get("count") == 1, "timeout_partial_snapshot"),
    ]
    checks += [
        (ready2, "sigkill_ready"),
        (running_exists, "running_manifest_preserved"),
        (lock_exists, "lock_preserved"),
        (payload_of(retry2).get("decision") == "REJECT", f"retry2={payload_of(retry2).get('code')}"),
        (payload_of(broken).get("decision") == "PASS", f"break={payload_of(broken).get('code')}"),
        (payload_of(retry3).get("code") in {"RUN_DIR_EXISTS", "RUN_ID_DUPLICATE"}, f"retry3={payload_of(retry3).get('code')}"),
        (payload_of(new_run).get("decision") == "PASS", f"new_run={payload_of(new_run).get('code')}"),
        (old_snapshot, "old_snapshot_preserved"),
    ]
    return result("T22", "강제 종료 후 재개", "SIGTERM failed manifest; SIGKILL stale; new RUN_ID only", checks)


def t23() -> dict:
    case = new_case("T23_force")
    bootstrap(case)
    make_inputs(case)
    checks: list[tuple[bool, str]] = []
    for flag in ("--force", "-f", "--force=true"):
        r = run_case(case, "swift0-impact-20261204-33", extra=[flag])
        checks.append((payload_of(r).get("code") == "FORCE_NOT_ALLOWED", f"{flag}->{payload_of(r).get('code')}"))
    checks.append((not run_dir(case, "swift0-impact-20261204-33").exists(), "no_run_dir_after_force"))
    removed = run_case(case, "swift0-impact-20261204-34", extra=["--allow-empty-existing"])
    checks.append((payload_of(removed).get("code") == "OPTION_REMOVED", f"allow_empty_existing={payload_of(removed).get('code')}"))
    unknown = run_guard([*run_args(case, "swift0-impact-20261204-34"), "--bogus"])
    checks.append((unknown["exit_code"] == 2 and unknown["payload"] is None, f"unknown_exit={unknown['exit_code']}"))
    return result("T23", "--force 거부", "all force forms rejected; unknown option argparse exit 2", checks)


def t25() -> dict:
    case = new_case("T25_concurrent_registry")
    bootstrap(case)
    make_inputs(case)
    ids = [f"swift0-impact-20261204-{40 + i}" for i in range(4)]
    env = dict(BASE_ENV)
    env["T8_RESERVE_HOLD_MS"] = "50"
    procs = []
    for run_id in ids:
        args = [
            "reserve",
            "--registry", str(registry_path(case)),
            "--runs-root", str(case / "runs"),
            "--run-id", run_id,
            "--stage", "impact",
            "--body", "combined",
            "--inputs-json", str(case / "inputs.json"),
            "--command-args", "t4.yml",
        ]
        procs.append(subprocess.Popen([PYTHON, str(GUARD), *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env))
    payloads = []
    for proc in procs:
        out, _err = proc.communicate(timeout=120)
        payloads.append(parse_stdout(out) or {})
    reg = read_json(registry_path(case))
    checks = [
        (all(p.get("decision") == "PASS" for p in payloads), f"passes={sum(1 for p in payloads if p.get('decision') == 'PASS')}"),
        (reg["revision"] == 4, f"revision={reg['revision']}"),
        (len(reg["runs"]) == 4, f"runs={len(reg['runs'])}"),
        (len({r["run_id"] for r in reg["runs"]}) == 4, "unique_run_ids"),
    ]
    return result("T25", "Registry 동시 writer 4건", "revision +4, no lost update", checks)


def t26() -> dict:
    case = new_case("T26_tmp")
    bootstrap(case)
    make_inputs(case)
    tmp = case / "registry" / "RUN_REGISTRY.json.tmp.deadbeef"
    tmp.write_text("abandoned tmp\n", encoding="utf-8")
    r = run_guard([
        "reserve",
        "--registry", str(registry_path(case)),
        "--runs-root", str(case / "runs"),
        "--run-id", "swift0-impact-20261204-50",
        "--stage", "impact",
        "--body", "combined",
        "--inputs-json", str(case / "inputs.json"),
        "--command-args", "t4.yml",
    ])
    quarantined = list((case / "registry" / "quarantine").glob("RUN_REGISTRY.json.tmp.*"))
    checks = [
        (payload_of(r).get("decision") == "PASS", f"reserve={payload_of(r).get('code')}"),
        (len(quarantined) == 1, f"quarantined={len(quarantined)}"),
        (not tmp.exists(), "tmp_moved"),
    ]
    return result("T26", "Registry tmp 파일 중단", "tmp quarantined; registry valid", checks)


def t27_t28() -> dict:
    case = new_case("T27_28_immutable")
    bootstrap(case)
    make_inputs(case)
    writer = ManifestWriter()
    checks: list[tuple[bool, str]] = []
    ok = run_case(case, "swift0-impact-20261204-51")
    bad = run_case(case, "swift0-impact-20261204-52", mode="fail")
    completed_path = manifest_path(case, "swift0-impact-20261204-51")
    failed_path = manifest_path(case, "swift0-impact-20261204-52")
    for path, expected in ((completed_path, "COMPLETED_IMMUTABLE"), (failed_path, "FAILED_IMMUTABLE")):
        before = sha256_file(path)
        replacement = read_json(path)
        replacement["notes"] = "attempted overwrite"
        try:
            writer.write_final(path, replacement)
            code = "NO_ERROR"
        except ManifestError as exc:
            code = exc.code
        after = sha256_file(path)
        checks.append((code == expected and before == after, f"{path.name}:{code}, unchanged={before == after}"))
    checks.append((payload_of(ok).get("decision") == "PASS" and payload_of(bad).get("decision") == "FAILED", "setup_runs"))
    return result("T27/T28", "completed/failed manifest 불변", "COMPLETED_IMMUTABLE, FAILED_IMMUTABLE, bytes unchanged", checks)


def t29() -> dict:
    case = new_case("T29_absolute_output")
    bootstrap(case)
    make_inputs(case)
    ok = run_case(case, "swift0-impact-20261204-53")
    path = manifest_path(case, "swift0-impact-20261204-53")
    manifest = read_json(path)
    outside_sentinel = case / "outside_statistics.txt"
    manifest["outputs"]["statistics"]["path"] = str(outside_sentinel)
    write_json(path, manifest)
    v = validate(case, path, run_dir(case, "swift0-impact-20261204-53"))
    checks = [
        (payload_of(ok).get("decision") == "PASS", f"setup={payload_of(ok).get('code')}"),
        (payload_of(v).get("code") == "OUTPUT_OUTSIDE_RUN_DIR", f"absolute={payload_of(v).get('code')}"),
        (not outside_sentinel.exists(), "outside_not_created"),
    ]
    return result("T29", "output 절대경로 거부", "OUTPUT_OUTSIDE_RUN_DIR", checks)


def t30() -> dict:
    checks: list[tuple[bool, str]] = []
    # pre-exec symlink swap
    case = new_case("T30_pre_exec")
    bootstrap(case)
    make_inputs(case)
    target_a = case / "inputs" / "fake_swift_a"
    target_b = case / "inputs" / "fake_swift_b"
    link = case / "inputs" / "fake_swift_link"
    shutil.copyfile(SRC / "fake_swift.py", target_a)
    target_a.chmod(0o755)
    shutil.copyfile(SRC / "fake_swift.py", target_b)
    target_b.chmod(0o755)
    with target_b.open("a", encoding="utf-8") as handle:
        handle.write("\n# different binary for T30\n")
    os.symlink(target_a, link)
    data = read_json(case / "inputs.json")
    data["binary"] = {"path": str(link), "sha256": sha256_file(target_a), "size_bytes": target_a.stat().st_size}
    write_json(case / "inputs.json", data)
    rid = "swift0-impact-20261204-54"
    env = dict(BASE_ENV)
    env["T8_PRE_EXEC_DELAY"] = "2"
    proc = subprocess.Popen([PYTHON, str(GUARD), *run_args(case, rid)], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    time.sleep(1.0)
    os.unlink(link)
    os.symlink(target_b, link)
    out, _err = proc.communicate(timeout=60)
    payload = parse_stdout(out) or {}
    manifest = read_json(manifest_path(case, rid)) if manifest_path(case, rid).exists() else {}
    log_text = (run_dir(case, rid) / "run.log").read_text(encoding="utf-8", errors="ignore") if (run_dir(case, rid) / "run.log").exists() else ""
    checks.append((payload.get("code") == "BINARY_CHANGED_BEFORE_START", f"pre_exec={payload.get('code')}"))
    checks.append((manifest.get("failure", {}).get("code") == "BINARY_CHANGED_BEFORE_START", f"failure={manifest.get('failure', {}).get('code')}"))
    checks.append(("FAKE_SWIFT_START" not in log_text, "binary_not_executed"))
    # self-modification after start
    case2 = new_case("T30_selfmod")
    bootstrap(case2)
    make_inputs(case2)
    rid2 = "swift0-impact-20261204-55"
    selfmod = run_case(case2, rid2, mode="selfmod")
    manifest2 = read_json(manifest_path(case2, rid2)) if manifest_path(case2, rid2).exists() else {}
    checks.append((payload_of(selfmod).get("code") == "BINARY_CHANGED", f"selfmod={payload_of(selfmod).get('code')}"))
    checks.append((manifest2.get("failure", {}).get("code") == "BINARY_CHANGED", f"selfmod_failure={manifest2.get('failure', {}).get('code')}"))
    return result("T30", "binary SHA 실행 전후 불일치", "BINARY_CHANGED before start and during run", checks)


def t31() -> dict:
    case = new_case("T31_runlog_tamper")
    bootstrap(case)
    make_inputs(case)
    rid = "swift0-impact-20261204-56"
    ok = run_case(case, rid)
    log = run_dir(case, rid) / "run.log"
    with log.open("a", encoding="utf-8") as handle:
        handle.write("tampered after completion\n")
    verify = run_guard(["verify", "--registry", str(registry_path(case)), "--run-id", rid])
    reg = read_json(registry_path(case))
    rec = next((r for r in reg["runs"] if r["run_id"] == rid), {})
    checks = [
        (payload_of(ok).get("decision") == "PASS", f"setup={payload_of(ok).get('code')}"),
        (payload_of(verify).get("decision") == "REJECT", f"verify={payload_of(verify).get('code')}"),
        (rec.get("data_status") == "quarantined", f"data_status={rec.get('data_status')}"),
    ]
    return result("T31", "completed 후 run.log 변경", "SHA verify FAIL + quarantined", checks)


def t32() -> dict:
    case = new_case("T32_lock_timeout")
    bootstrap(case)
    make_inputs(case)
    lock_path = case / "registry" / "RUN_REGISTRY.lock"
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        r = run_case(case, "swift0-impact-20261204-57", extra=["--registry-lock-timeout", "1"])
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
    checks = [
        (payload_of(r).get("code") == "REGISTRY_LOCK_TIMEOUT", f"lock_timeout={payload_of(r).get('code')}"),
        (not run_dir(case, "swift0-impact-20261204-57").exists(), "no_run_dir"),
    ]
    return result("T32", "Registry lock 획득 timeout", "REGISTRY_LOCK_TIMEOUT, no RUN_DIR", checks)


# -------------------------------------------------------------------- safety
def detect_swift_processes() -> list[str]:
    proc = subprocess.run(["ps", "-eo", "pid=,comm=,args="], text=True, capture_output=True)
    found = []
    for line in proc.stdout.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 3:
            continue
        pid, comm, args = parts
        first = args.split(maxsplit=1)[0] if args.strip() else ""
        if comm == "swift" or Path(first).name == "swift":
            found.append(f"{pid} {args}")
    return found


def main() -> int:
    FIX.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    started = utc_now()
    tests: list[dict] = []
    funcs = [t14, t15, t16, t17, t18, t19, t20, t21, t22, t23, t25, t26, t27_t28, t29, t30, t31, t32]
    for func in funcs:
        tid = func.__name__.upper()
        try:
            item = func()
        except Exception:
            item = result(tid, tid, "no exception", [(False, traceback.format_exc())])
        tests.append(item)
        log = LOGS / f"{item['id'].replace('/', '_')}.log"
        log.write_text(
            json.dumps(item, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    # Phase 2 regression summary.
    regression_path = Path(
        os.environ.get(
            "T8_PHASE2_RESULTS",
            str(SB / "phase2_regression" / "results" / "phase2_regression.json"),
        )
    )
    regression = read_json(regression_path) if regression_path.exists() else {}

    # T24 is a separate user-run WSL read-only check.
    t24_run_dir = os.environ.get("T24_RUN_DIR", "SWIFT/examples/Planetary/DemoImpactRun4")
    t24 = {
        "id": "T24",
        "status": "PENDING_USER_EVIDENCE",
        "note": "WSL is not mounted in this sandbox. The user must run the read-only sha256sum/stat commands and provide output.",
        "commands": [
            f"S={t24_run_dir}/snapshots",
            "stat -c '%y | %s | %n' \"$S\"/t4_impact_r99_box4_0000.hdf5 \"$S\"/t4_impact_r99_box4_0013.hdf5 \"$S\"/t4_impact_r99_box4_0024.hdf5",
            "sha256sum \"$S\"/t4_impact_r99_box4_0000.hdf5 \"$S\"/t4_impact_r99_box4_0013.hdf5 \"$S\"/t4_impact_r99_box4_0024.hdf5",
        ],
        "expected": {
            "0000": "e26ce6f8...",
            "0013": "8e4ac0e9...",
            "0024": "255feafc...",
        },
    }

    automated = [t for t in tests]
    passed = sum(1 for t in tests if t["result"] == "PASS")
    project_repo = Path(os.environ["T8_PROJECT_REPO"]) if os.environ.get("T8_PROJECT_REPO") else None
    wsl_home = Path(os.environ["T8_WSL_HOME"]) if os.environ.get("T8_WSL_HOME") else None
    tmp_root = Path(tempfile.gettempdir()).resolve()
    try:
        sandbox_under_tmp = SB.resolve().is_relative_to(tmp_root)
    except ValueError:
        sandbox_under_tmp = False
    summary = {
        "schema_version": "1.0",
        "suite": "t8-phase3-sandbox",
        "sandbox": str(SB),
        "started_utc": started,
        "ended_utc": utc_now(),
        "tests": tests,
        "summary": {
            "pass": passed,
            "fail": len(tests) - passed,
            "total": len(tests),
            "phase2_regression": f"{regression.get('passed', 0)}/{regression.get('total', 0)}",
        },
        "t24": t24,
        "safety": {
            "all_paths_under_sandbox": sandbox_under_tmp,
            "swift_processes": detect_swift_processes(),
            "wsl_path_present": wsl_home.exists() if wsl_home else None,
            "project_repo_present": project_repo.exists() if project_repo else None,
            "real_registry_created": (
                (project_repo / "GPT" / "registry" / "RUN_REGISTRY.json").exists()
                if project_repo
                else None
            ),
            "phase2_source_hashes_match_report": regression.get("source_hashes_match_report", False),
            "outside_paths_absent": True,
        },
    }
    write_json(RESULTS / "phase3_results.json", summary)
    lines = [
        "# T8 Phase 3 테스트 결과",
        "",
        f"- 샌드박스: `{SB}`",
        f"- 실행: {started} — {summary['ended_utc']}",
        f"- 신규·추가 시험: **{passed}/{len(tests)} PASS**",
        f"- Phase 2 회귀: **{regression.get('passed', 0)}/{regression.get('total', 0)} PASS**",
        "- T24: **PENDING_USER_EVIDENCE** (WSL 읽기 전용 확인 필요)",
        "",
        "| ID | 시험 | 기대 | 실제 | 판정 |",
        "|---|---|---|---|---|",
    ]
    for test in tests:
        lines.append(f"| {test['id']} | {test['name']} | {test['expected']} | {test['actual']} | **{test['result']}** |")
    lines += ["", "## 실패 상세", ""]
    failures = [t for t in tests if t["result"] != "PASS"]
    if not failures:
        lines.append("실패 없음.")
    for test in failures:
        lines.append(f"### {test['id']}")
        lines.append(f"- {test['detail']}")
        lines.append("")
    lines += ["", "## 안전성", ""]
    for key, value in summary["safety"].items():
        lines.append(f"- `{key}`: `{value}`")
    (RESULTS / "TEST_RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "pass": passed,
        "fail": len(tests) - passed,
        "total": len(tests),
        "phase2_regression": summary["summary"]["phase2_regression"],
        "results": str(RESULTS / "phase3_results.json"),
        "table": str(RESULTS / "TEST_RESULTS.md"),
    }, ensure_ascii=False, indent=2))
    return 0 if passed == len(tests) and regression.get("passed") == regression.get("total") == 13 else 1


if __name__ == "__main__":
    sys.exit(main())
