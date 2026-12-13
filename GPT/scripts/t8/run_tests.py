#!/usr/bin/env python3
"""T8 clean-clone test orchestrator.

One command runs Phase 2, Phase 3, and the safety suite from the GitHub
directory layout. Every fixture and result is written to a unique temporary
scratch directory; no operational Registry/RUN_DIR is touched.

The orchestrator records each command, exit code, duration, stdout/stderr
paths, source SHA-256 values, and the resulting JSON summaries.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[2]
PYTHON = sys.executable


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_hashes() -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(SCRIPT_DIR.rglob("*.py")):
        result[path.relative_to(REPO_ROOT).as_posix()] = sha256_file(path)
    for path in sorted((SCRIPT_DIR / "schemas").glob("*.json")):
        result[path.relative_to(REPO_ROOT).as_posix()] = sha256_file(path)
    return result


def run_step(name: str, command: list[str], env: dict[str, str], scratch: Path) -> dict:
    stdout_path = scratch / f"{name}.stdout.log"
    stderr_path = scratch / f"{name}.stderr.log"
    started = time.monotonic()
    with stdout_path.open("w", encoding="utf-8") as out, stderr_path.open("w", encoding="utf-8") as err:
        proc = subprocess.run(
            command,
            cwd=str(scratch),
            env=env,
            text=True,
            stdout=out,
            stderr=err,
        )
    duration = round(time.monotonic() - started, 3)
    return {
        "name": name,
        "command": command,
        "cwd": str(scratch),
        "exit_code": proc.returncode,
        "duration_seconds": duration,
        "stdout": str(stdout_path),
        "stderr": str(stderr_path),
        "started_utc": utc_now(),
    }


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scratch",
        type=Path,
        help="Optional scratch directory. Default: unique directory under the system temp dir.",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        help="Optional directory to copy the three result JSON files into.",
    )
    parser.add_argument(
        "--wsl-home",
        type=Path,
        help="Optional WSL home path for informational safety checks only.",
    )
    args = parser.parse_args()

    scratch = (args.scratch or Path(tempfile.mkdtemp(prefix="t8-clean-clone-"))).resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    phase2_scratch = scratch / "phase2"
    phase3_scratch = scratch / "phase3"
    safety_scratch = scratch / "safety"
    for path in (phase2_scratch, phase3_scratch, safety_scratch):
        path.mkdir(parents=True, exist_ok=True)

    base_env = dict(os.environ)
    base_env.update({
        "PYTHONPATH": str(SCRIPT_DIR / "phase3"),
        "T8_PROJECT_REPO": str(REPO_ROOT),
        "T8_MIN_FREE_BYTES": "1",
        "T8_TMP_QUARANTINE_AGE": "0",
    })
    if args.wsl_home:
        base_env["T8_WSL_HOME"] = str(args.wsl_home)
    else:
        base_env.pop("T8_WSL_HOME", None)

    steps: list[dict] = []
    phase2_env = dict(base_env)
    phase2_env["T8_PHASE2_SCRATCH"] = str(phase2_scratch)
    phase2_step = run_step(
        "phase2",
        [PYTHON, str(SCRIPT_DIR / "phase2" / "run_phase2_tests.py")],
        phase2_env,
        phase2_scratch,
    )
    steps.append(phase2_step)
    phase2_results_path = phase2_scratch / "results" / "phase2_results.json"
    phase2 = read_json(phase2_results_path) if phase2_results_path.exists() else {}
    phase2_required_total = phase2.get("required_tests", 0)
    phase2_required_passed = phase2.get("required_passed", 0)
    phase2_optional_total = phase2.get("optional_tests", 0)
    phase2_optional_passed = phase2.get("optional_passed", 0)
    phase2_total = phase2_required_total + phase2_optional_total
    phase2_passed = phase2_required_passed + phase2_optional_passed
    phase2_ok = (
        phase2_step["exit_code"] == 0
        and phase2.get("required_failed") == 0
        and phase2.get("optional_failed") == 0
        and phase2_required_total == 11
        and phase2_total == 13
        and phase2_passed == phase2_total
    )

    # Phase 3 consumes a compact Phase 2 regression adapter.
    adapter_dir = phase3_scratch / "phase2_regression" / "results"
    adapter_dir.mkdir(parents=True, exist_ok=True)
    adapter = {
        "suite": "t8-clean-clone-phase2-regression",
        "generated_kst": utc_now(),
        "passed": phase2_passed,
        "failed": phase2_total - phase2_passed,
        "total": phase2_total,
        "required_passed": phase2_required_passed,
        "required_total": phase2_required_total,
        "optional_passed": phase2_optional_passed,
        "optional_total": phase2_optional_total,
        "source_hashes_match_report": bool(phase2.get("source_hashes")),
        "source_sha256": phase2.get("source_hashes", {}),
        "phase2_results": str(phase2_results_path),
    }
    adapter_path = adapter_dir / "phase2_regression.json"
    adapter_path.write_text(json.dumps(adapter, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    phase3_env = dict(base_env)
    phase3_env["T8_PHASE3_SCRATCH"] = str(phase3_scratch)
    phase3_env["T8_PHASE2_RESULTS"] = str(adapter_path)
    phase3_step = run_step(
        "phase3",
        [PYTHON, str(SCRIPT_DIR / "phase3" / "run_phase3_tests.py")],
        phase3_env,
        phase3_scratch,
    )
    steps.append(phase3_step)
    phase3_results_path = phase3_scratch / "results" / "phase3_results.json"
    phase3 = read_json(phase3_results_path) if phase3_results_path.exists() else {}
    phase3_summary = phase3.get("summary", {})
    phase3_ok = (
        phase3_step["exit_code"] == 0
        and phase3_summary.get("pass") == 17
        and phase3_summary.get("total") == 17
        and phase3_summary.get("fail") == 0
        and phase3_summary.get("phase2_regression") == "13/13"
    )

    safety_env = dict(base_env)
    safety_env["T8_PHASE3_SCRATCH"] = str(safety_scratch)
    safety_step = run_step(
        "safety",
        [PYTHON, str(SCRIPT_DIR / "safety" / "run_safety_tests.py")],
        safety_env,
        safety_scratch,
    )
    steps.append(safety_step)
    safety_results_path = safety_scratch / "results" / "safety_results.json"
    safety = read_json(safety_results_path) if safety_results_path.exists() else {}
    safety_summary = safety.get("summary", {})
    safety_ok = (
        safety_step["exit_code"] == 0
        and safety_summary.get("pass") == 16
        and safety_summary.get("total") == 16
        and safety_summary.get("fail") == 0
    )

    report = {
        "schema_version": "1.0",
        "suite": "t8-clean-clone",
        "generated_utc": utc_now(),
        "repo_root": str(REPO_ROOT),
        "scratch": str(scratch),
        "python": sys.version,
        "source_hashes": source_hashes(),
        "steps": steps,
        "phase2": {
            "passed": phase2_passed,
            "total": phase2_total,
            "required_passed": phase2_required_passed,
            "required_total": phase2_required_total,
            "optional_passed": phase2_optional_passed,
            "optional_total": phase2_optional_total,
            "gate": phase2_ok,
        },
        "phase3": {
            "passed": phase3_summary.get("pass"),
            "total": phase3_summary.get("total"),
            "failed": phase3_summary.get("fail"),
            "phase2_regression": phase3_summary.get("phase2_regression"),
            "gate": phase3_ok,
        },
        "safety": {
            "passed": safety_summary.get("pass"),
            "total": safety_summary.get("total"),
            "failed": safety_summary.get("fail"),
            "gate": safety_ok,
        },
        "overall_pass": bool(phase2_ok and phase3_ok and safety_ok),
    }
    report_path = scratch / "T8_CLEAN_CLONE_REPORT.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if args.report_dir:
        report_dir = args.report_dir.resolve()
        report_dir.mkdir(parents=True, exist_ok=True)
        for source in (phase2_results_path, phase3_results_path, safety_results_path, report_path):
            if source.exists():
                shutil.copyfile(source, report_dir / source.name)

    print(json.dumps({
        "overall_pass": report["overall_pass"],
        "phase2": report["phase2"],
        "phase3": report["phase3"],
        "safety": report["safety"],
        "report": str(report_path),
        "scratch": str(scratch),
    }, ensure_ascii=False, indent=2))
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
