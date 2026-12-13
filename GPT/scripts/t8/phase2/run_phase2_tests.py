#!/usr/bin/env python3
"""T8 Phase 2 isolated test runner.

Sources are read from this GitHub directory. Fixtures and results are written
to a unique temporary scratch directory, never to an operational RUN_DIR.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
T8_ROOT = SCRIPT_DIR.parent
REPO_ROOT = T8_ROOT.parents[2]
SRC = SCRIPT_DIR
ROOT = Path(os.environ.get("T8_PHASE2_SCRATCH") or tempfile.mkdtemp(prefix="t8-phase2-"))
CASES = ROOT / "fixtures"
RESULTS = ROOT / "results"
LOGS = ROOT / "logs"
PYTHON = sys.executable


def now_kst() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def detect_swift_processes() -> list[str]:
    """Return only processes whose executable/comm is literally swift.

    A substring grep would falsely match Chromium's swiftshader flags.
    """
    proc = subprocess.run(["ps", "-eo", "pid=,comm=,args="], text=True, capture_output=True)
    found: list[str] = []
    for line in proc.stdout.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 3:
            continue
        pid, comm, args = parts
        first = args.split(maxsplit=1)[0] if args.strip() else ""
        if comm == "swift" or Path(first).name == "swift":
            found.append(f"{pid} {args}")
    return found


def run_cli(script: str, args: list[str]) -> dict:
    command = [PYTHON, str(SRC / script), *args, "--json"]
    proc = subprocess.run(command, cwd=str(ROOT), text=True, capture_output=True)
    payload = None
    parse_error = None
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        parse_error = f"{exc.msg} at line {exc.lineno} column {exc.colno}"
    return {
        "command": command,
        "exit_code": proc.returncode,
        "payload": payload,
        "parse_error": parse_error,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def make_inputs(case: Path) -> dict:
    inputs = case / "inputs"
    files = {
        "yaml": inputs / "input.yml",
        "combined_hdf5": inputs / "combined.hdf5",
        "binary": inputs / "swift.bin",
    }
    write_text(files["yaml"], "fake YAML input for T8 Phase 2\n")
    write_text(files["combined_hdf5"], "fake HDF5 input for T8 Phase 2\n")
    write_text(files["binary"], "fake SWIFT binary for T8 Phase 2\n")
    return {
        key: {"path": str(path.resolve()), "sha256": sha256_file(path), "size_bytes": path.stat().st_size}
        for key, path in files.items()
    }


def make_registry(case: Path, runs: list[dict]) -> Path:
    path = case / "registry.json"
    write_json(path, {"schema_version": "1.0", "runs": runs})
    return path


def preflight_case(
    case_name: str,
    run_id: str,
    *,
    registry_runs: list[dict] | None = None,
    existing: bool = False,
    empty_existing: bool = False,
    force: bool = False,
    wrong_input: bool = False,
) -> dict:
    case = CASES / case_name
    runs = case / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    inputs = make_inputs(case)
    if wrong_input:
        inputs["yaml"]["sha256"] = "0" * 64
    registry = make_registry(case, registry_runs or [])
    run_dir = runs / run_id
    if existing:
        run_dir.mkdir(parents=True, exist_ok=True)
        if not empty_existing:
            write_text(run_dir / "keep.txt", "existing RUN_DIR marker\n")
    inputs_json = case / "inputs.json"
    write_json(inputs_json, inputs)
    args = [
        "--registry",
        str(registry),
        "--runs-root",
        str(runs),
        "--run-id",
        run_id,
        "--run-dir",
        str(run_dir),
        "--inputs-json",
        str(inputs_json),
        "--new-run",
    ]
    if force:
        args.append("--force")
    before = sorted(str(p.relative_to(case)) for p in case.rglob("*") if p.is_file())
    proc = run_cli("preflight_validator.py", args)
    after = sorted(str(p.relative_to(case)) for p in case.rglob("*") if p.is_file())
    return {
        "case": str(case),
        "run_id": run_id,
        "run_dir": str(run_dir),
        "run_dir_exists_after": run_dir.exists(),
        "run_dir_file_count_after": len(list(run_dir.rglob("*"))) if run_dir.exists() else 0,
        "new_files": sorted(set(after) - set(before)),
        "proc": proc,
    }


def build_valid_manifest(run_dir: Path, run_id: str = "swift0-impact-20261203-93") -> dict:
    files = {
        "yaml": run_dir / "t4_impact_r99.yml",
        "combined": run_dir / "t4_combined_r99.hdf5",
        "binary": run_dir / "swift.bin",
        "snapshot": run_dir / "snapshots" / "t4_impact_r99_0000.hdf5",
        "statistics": run_dir / "statistics.txt",
        "restart": run_dir / "restart" / "swift_000000.rst",
        "run_log": run_dir / "run.log",
        "xmf": run_dir / "snapshots" / "t4_impact_r99.xmf",
    }
    for label, path in files.items():
        write_text(path, f"fake {label} for T8 Phase 2\n")
    hashes = {label: sha256_file(path) for label, path in files.items()}
    sizes = {label: path.stat().st_size for label, path in files.items()}
    manifest = {
        "schema_version": "1.0",
        "run_id": run_id,
        "aliases": ["fake-DemoImpactRun"],
        "stage": "impact",
        "body": "combined",
        "legacy_dir": "fake-DemoImpactRun",
        "created_utc": "2026-12-03T12:00:00Z",
        "git": {
            "head": "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef",
            "branch": "phase2-test",
            "modified": 0,
            "untracked": 0,
            "status_porcelain": "",
        },
        "environment": {
            "host": "sandbox",
            "user": "ubuntu",
            "platform": "Linux",
            "python": "stdlib",
            "swift_version": "fake",
        },
        "inputs": {
            "yaml": {"path": "t4_impact_r99.yml", "sha256": hashes["yaml"], "size_bytes": sizes["yaml"]},
            "combined_hdf5": {"path": "t4_combined_r99.hdf5", "sha256": hashes["combined"], "size_bytes": sizes["combined"]},
            "binary": {"path": "swift.bin", "sha256": hashes["binary"], "size_bytes": sizes["binary"]},
        },
        "execution": {
            "command": "fake-swift --hydro --self-gravity --threads=1 fake.yml",
            "cwd": str(run_dir),
            "pid": 0,
            "start_utc": "2026-12-03T12:00:00Z",
            "end_utc": "2026-12-03T12:00:10Z",
            "exit_code": 0,
            "wall_seconds": 10,
            "status": "completed",
        },
        "outputs": {
            "snapshots": {
                "count": 1,
                "first": "snapshots/t4_impact_r99_0000.hdf5",
                "last": "snapshots/t4_impact_r99_0000.hdf5",
                "sha256sums": "SHA256SUMS",
            },
            "statistics": {"path": "statistics.txt", "sha256": hashes["statistics"], "size_bytes": sizes["statistics"]},
            "restart": {
                "count": 1,
                "files": [
                    {
                        "path": "restart/swift_000000.rst",
                        "sha256": hashes["restart"],
                        "size_bytes": sizes["restart"],
                    }
                ],
            },
            "xmf": {"path": "snapshots/t4_impact_r99.xmf", "sha256": hashes["xmf"], "size_bytes": sizes["xmf"]},
        },
        "verification": {
            "preflight": "PASS",
            "postflight": "PASS",
            "json": None,
            "notes": "fake Phase 2 manifest",
        },
        "backup": {
            "archive_path": None,
            "sha256sums": None,
            "restore_tested": False,
        },
        "status_history": [
            {"utc": "2026-12-03T12:00:00Z", "status": "running", "by": "phase2-test"},
            {"utc": "2026-12-03T12:00:10Z", "status": "completed", "by": "phase2-test"},
        ],
    }
    # SHA256SUMS includes every output/input file except the manifest itself.
    sums_lines = []
    for label in ("yaml", "combined", "snapshot", "statistics", "restart", "run_log", "xmf"):
        relative = files[label].relative_to(run_dir).as_posix()
        sums_lines.append(f"{hashes[label]}  {relative}")
    write_text(run_dir / "SHA256SUMS", "\n".join(sums_lines) + "\n")
    return manifest


def manifest_case(case_name: str, mutate=None, invalid_json: bool = False) -> dict:
    case = CASES / case_name
    run_dir = case / "run"
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest = build_valid_manifest(run_dir)
    manifest_path = run_dir / "run_manifest.json"
    if mutate is not None:
        mutate(manifest)
    if invalid_json:
        write_text(manifest_path, '{"schema_version": "1.0", "run_id": ')
    else:
        write_json(manifest_path, manifest)
    manifest_before = sha256_file(manifest_path)
    args = [
        "--manifest",
        str(manifest_path),
        "--run-dir",
        str(run_dir),
        "--expected-run-id",
        manifest.get("run_id", "swift0-impact-20261203-93"),
    ]
    proc = run_cli("manifest_validator.py", args)
    manifest_after = sha256_file(manifest_path)
    return {
        "case": str(case),
        "run_dir": str(run_dir),
        "manifest": str(manifest_path),
        "manifest_sha_before": manifest_before,
        "manifest_sha_after": manifest_after,
        "manifest_unchanged": manifest_before == manifest_after,
        "proc": proc,
    }


def test_result(
    test_id: str,
    name: str,
    expected: str,
    expected_code: str,
    fixture: dict,
    *,
    optional: bool = False,
) -> dict:
    proc = fixture["proc"]
    payload = proc.get("payload") or {}
    actual = payload.get("decision", "NO_JSON")
    code = payload.get("code", "NO_JSON")
    exit_code = proc.get("exit_code")
    expected_exit = 0 if expected == "PASS" else 2
    decision_ok = actual == expected
    code_ok = code == expected_code
    exit_ok = exit_code == expected_exit
    ok = decision_ok and code_ok and exit_ok
    failed_checks = [c for c in payload.get("checks", []) if not c.get("ok")]
    detail = payload.get("message", "")
    if proc.get("parse_error"):
        detail = f"JSON parse error: {proc['parse_error']}; stderr={proc.get('stderr', '')[:200]}"
    return {
        "id": test_id,
        "name": name,
        "optional": optional,
        "expected": expected,
        "expected_code": expected_code,
        "expected_exit": expected_exit,
        "actual": actual,
        "actual_code": code,
        "exit_code": exit_code,
        "status": "PASS" if ok else "FAIL",
        "detail": detail,
        "failed_checks": failed_checks[:5],
        "fixture": fixture,
    }


def main() -> int:
    CASES.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    tests: list[dict] = []

    # T01: normal new RUN_ID.
    tests.append(test_result(
        "T01", "정상적인 신규 RUN_ID", "PASS", "PASS",
        preflight_case("T01_valid_new_run", "swift0-impact-20261203-90"),
    ))

    # T02: existing RUN_DIR.
    tests.append(test_result(
        "T02", "이미 존재하는 RUN_DIR", "REJECT", "RUN_DIR_EXISTS",
        preflight_case("T02_existing_run_dir", "swift0-impact-20261203-91", existing=True),
    ))

    # T03: duplicate RUN_ID (planned).
    run_id = "swift0-impact-20261203-92"
    tests.append(test_result(
        "T03", "중복 RUN_ID", "REJECT", "RUN_ID_DUPLICATE",
        preflight_case("T03_duplicate_run_id", run_id, registry_runs=[{"run_id": run_id, "execution_status": "planned"}]),
    ))

    # T04: running run reuse.
    run_id = "swift0-impact-20261203-93"
    tests.append(test_result(
        "T04", "running 상태 RUN 재사용", "REJECT", "RUN_ID_DUPLICATE",
        preflight_case("T04_running_run_reuse", run_id, registry_runs=[{"run_id": run_id, "execution_status": "running"}]),
    ))

    # T05: completed run reuse.
    run_id = "swift0-impact-20261203-94"
    tests.append(test_result(
        "T05", "completed 상태 RUN 재사용", "REJECT", "RUN_ID_DUPLICATE",
        preflight_case("T05_completed_run_reuse", run_id, registry_runs=[{"run_id": run_id, "execution_status": "completed"}]),
    ))

    # T06: missing required manifest field.
    def remove_run_id(manifest: dict) -> None:
        del manifest["run_id"]
    tests.append(test_result(
        "T06", "필수 Manifest 필드 누락", "REJECT", "MANIFEST_FIELD_MISSING",
        manifest_case("T06_manifest_missing_field", mutate=remove_run_id),
    ))

    # T07: invalid JSON.
    tests.append(test_result(
        "T07", "잘못된 JSON", "REJECT", "INVALID_JSON",
        manifest_case("T07_manifest_invalid_json", invalid_json=True),
    ))

    # T08: input SHA mismatch.
    tests.append(test_result(
        "T08", "입력 SHA 불일치", "REJECT", "INPUT_INVALID",
        preflight_case("T08_input_sha_mismatch", "swift0-impact-20261203-95", wrong_input=True),
    ))

    # T09: output SHA mismatch in manifest.
    def wrong_statistics_sha(manifest: dict) -> None:
        manifest["outputs"]["statistics"]["sha256"] = "0" * 64
    tests.append(test_result(
        "T09", "산출물 SHA 불일치", "REJECT", "OUTPUT_SHA_MISMATCH",
        manifest_case("T09_output_sha_mismatch", mutate=wrong_statistics_sha),
    ))

    # T10: valid manifest with valid SHA256SUMS.
    tests.append(test_result(
        "T10", "정상적인 SHA 검증", "PASS", "PASS",
        manifest_case("T10_valid_manifest_sha"),
    ))

    # T11: --force attempt.
    tests.append(test_result(
        "T11", "--force 사용 시도", "REJECT", "FORCE_NOT_ALLOWED",
        preflight_case("T11_force_attempt", "swift0-impact-20261203-96", force=True),
    ))

    # Optional extra: SHA256SUMS ledger mismatch for a file not checked
    # individually by the manifest (run.log).
    def corrupt_sums(run_dir: Path) -> None:
        sums = run_dir / "SHA256SUMS"
        lines = sums.read_text(encoding="utf-8").splitlines()
        lines = [("0" * 64 + "  run.log") if line.endswith("  run.log") else line for line in lines]
        sums.write_text("\n".join(lines) + "\n", encoding="utf-8")

    extra_case = manifest_case("T12_sha256sums_mismatch")
    corrupt_sums(Path(extra_case["run_dir"]))
    # Re-run after deliberately corrupting the ledger.
    manifest_path = Path(extra_case["manifest"])
    run_dir = Path(extra_case["run_dir"])
    extra_case["proc"] = run_cli(
        "manifest_validator.py",
        ["--manifest", str(manifest_path), "--run-dir", str(run_dir), "--expected-run-id", "swift0-impact-20261203-93"],
    )
    tests.append(test_result(
        "T12", "SHA256SUMS 산출물 SHA 불일치", "REJECT", "OUTPUT_SHA_MISMATCH",
        extra_case, optional=True,
    ))

    # Optional extra: an empty existing RUN_DIR is still refused by default.
    tests.append(test_result(
        "T13", "빈 기존 RUN_DIR 기본 거부", "REJECT", "RUN_DIR_EXISTS",
        preflight_case(
            "T13_empty_existing_run_dir",
            "swift0-impact-20261203-97",
            existing=True,
            empty_existing=True,
        ),
        optional=True,
    ))

    required = [t for t in tests if not t["optional"]]
    optional = [t for t in tests if t["optional"]]
    source_hashes = {
        name: sha256_file(SRC / name)
        for name in ("preflight_validator.py", "manifest_validator.py", "t8_common.py")
        if (SRC / name).is_file()
    }
    summary = {
        "sandbox": str(ROOT),
        "generated_kst": now_kst(),
        "python": sys.version,
        "source_dir": str(SRC),
        "source_hashes": source_hashes,
        "source_hashes_match_report": bool(source_hashes),
        "required_tests": len(required),
        "required_passed": sum(1 for t in required if t["status"] == "PASS"),
        "required_failed": sum(1 for t in required if t["status"] == "FAIL"),
        "optional_tests": len(optional),
        "optional_passed": sum(1 for t in optional if t["status"] == "PASS"),
        "optional_failed": sum(1 for t in optional if t["status"] == "FAIL"),
        "tests": tests,
    }
    write_json(RESULTS / "phase2_results.json", summary)

    # Markdown result table.
    lines = [
        "# T8 Phase 2 테스트 결과",
        "",
        f"- 샌드박스: `{ROOT}`",
        f"- 생성: {summary['generated_kst']}",
        f"- 필수 테스트: {summary['required_passed']}/{summary['required_tests']} PASS",
        f"- 추가 테스트: {summary['optional_passed']}/{summary['optional_tests']} PASS",
        "",
        "| ID | 테스트 | 기대 | 실제 | 코드 | exit | 판정 |",
        "|---|---|---|---|---|---:|---|",
    ]
    for test in tests:
        label = test["name"] + (" (추가)" if test["optional"] else "")
        lines.append(
            f"| {test['id']} | {label} | {test['expected']} | {test['actual']} | "
            f"`{test['actual_code']}` | {test['exit_code']} | **{test['status']}** |"
        )
    lines += ["", "## 상세", ""]
    for test in tests:
        lines.append(f"### {test['id']} {test['name']}")
        lines.append(f"- 기대: `{test['expected']}` / `{test['expected_code']}` / exit {test['expected_exit']}")
        lines.append(f"- 실제: `{test['actual']}` / `{test['actual_code']}` / exit {test['exit_code']}")
        lines.append(f"- 판정: **{test['status']}**")
        lines.append(f"- 메시지: {test['detail']}")
        if test["failed_checks"]:
            lines.append(f"- 실패 check: `{test['failed_checks']}`")
        lines.append("")
    (RESULTS / "TEST_RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Safety snapshot (read-only checks; no project writes).
    repo = Path(os.environ.get("T8_PROJECT_REPO", str(REPO_ROOT)))
    status = subprocess.run(["git", "status", "--porcelain=v1"], cwd=str(repo), text=True, capture_output=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(repo), text=True, capture_output=True)
    diff_stat = subprocess.run(["git", "diff", "--stat"], cwd=str(repo), text=True, capture_output=True)
    test_paths = [p for p in ROOT.rglob("*")]
    before_path = ROOT / "git" / "before.txt"
    before_text = before_path.read_text(encoding="utf-8") if before_path.exists() else ""
    before_status = []
    if "=== status_porcelain ===" in before_text:
        section = before_text.split("=== status_porcelain ===", 1)[1].split("=== diff_stat ===", 1)[0]
        before_status = [line for line in section.splitlines() if line.strip()]
    tmp_root = Path(tempfile.gettempdir()).resolve()
    try:
        sandbox_under_tmp = ROOT.resolve().is_relative_to(tmp_root)
    except ValueError:
        sandbox_under_tmp = False
    safety = {
        "sandbox": str(ROOT),
        "sandbox_is_under_tmp": sandbox_under_tmp,
        "all_test_paths_under_sandbox": all(str(p).startswith(str(ROOT)) for p in test_paths),
        "repo": str(repo),
        "repo_head_after": head.stdout.strip(),
        "repo_status_after": status.stdout.splitlines(),
        "repo_status_after_text": status.stdout,
        "repo_diff_stat_after": diff_stat.stdout.splitlines(),
        "repo_status_matches_before": (
            status.stdout.splitlines() == before_status if before_status else None
        ),
        "wsl_path_present": (
            Path(os.environ["T8_WSL_HOME"]).exists() if os.environ.get("T8_WSL_HOME") else None
        ),
        "swift_processes": detect_swift_processes(),
        "test_path_count": len(test_paths),
    }
    write_json(RESULTS / "safety.json", safety)
    (LOGS / "phase2_stdout.log").write_text(
        "\n".join(
            f"{t['id']} {t['status']} expected={t['expected']} actual={t['actual']} code={t['actual_code']}"
            for t in tests
        ) + "\n",
        encoding="utf-8",
    )

    print(json.dumps({
        "sandbox": str(ROOT),
        "required_tests": summary["required_tests"],
        "required_passed": summary["required_passed"],
        "required_failed": summary["required_failed"],
        "optional_tests": summary["optional_tests"],
        "optional_passed": summary["optional_passed"],
        "optional_failed": summary["optional_failed"],
        "results": str(RESULTS / "phase2_results.json"),
        "table": str(RESULTS / "TEST_RESULTS.md"),
    }, ensure_ascii=False, indent=2))
    return 0 if summary["required_failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
