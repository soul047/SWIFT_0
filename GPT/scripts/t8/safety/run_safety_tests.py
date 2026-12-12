#!/usr/bin/env python3
"""T8 safety regression suite (fixture-only, no real SWIFT execution).

Covers the additional 2026-12-12 findings:
  - YAML output paths outside/traversal/symlink/existing RUN_DIR
  - command argument path escapes
  - timeout without explicit kill is diagnostic-only
  - timeout with --kill-on-timeout is an explicit failure
  - suspected stall evidence is preserved
  - early-failure manifest scope is valid
  - execution uses a verified binary fd, not a mutable path
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
T8_ROOT = HERE.parent
PHASE3 = T8_ROOT / "phase3"
os.environ.setdefault("T8_PHASE3_SCRATCH", tempfile.mkdtemp(prefix="t8-safety-"))
sys.path.insert(0, str(PHASE3))

import run_phase3_tests as p3  # noqa: E402
from t8_pathguard import PathGuardError, validate_yaml_paths  # noqa: E402
from t8_common3 import DATA_STATUSES, MANIFEST_SCOPES  # noqa: E402

RESULTS = p3.SB / "results"
LOGS = RESULTS / "logs"


def write_json(path: Path, data: object) -> None:
    p3.write_json(path, data)


def read_json(path: Path) -> dict:
    return p3.read_json(path)


def set_yaml(case: Path, text: str) -> None:
    yaml = case / "inputs" / "t4.yml"
    yaml.write_text(text, encoding="utf-8")
    data = read_json(case / "inputs.json")
    data["yaml"]["sha256"] = p3.sha256_file(yaml)
    data["yaml"]["size_bytes"] = yaml.stat().st_size
    write_json(case / "inputs.json", data)


def result(tid: str, name: str, checks: list[tuple[bool, str]]) -> dict:
    ok = all(good for good, _ in checks)
    return {
        "id": tid,
        "name": name,
        "result": "PASS" if ok else "FAIL",
        "actual": "; ".join(message for _, message in checks),
        "detail": "" if ok else "; ".join(message for good, message in checks if not good),
    }


def path_case(name: str, yaml_text: str, expected_code: str, *, old_run: bool = False) -> dict:
    case = p3.new_case(name)
    p3.bootstrap(case)
    p3.make_inputs(case)
    yaml_text = yaml_text.replace("{OUTSIDE}", str(case / "outside.txt"))
    if old_run:
        (case / "runs" / "old-run").mkdir()
        yaml_text = yaml_text.replace("{OLD_RUN}", str(case / "runs" / "old-run"))
    set_yaml(case, yaml_text)
    rid = "swift0-impact-20261204-70"
    r = p3.run_case(case, rid)
    return result(
        name.split("_", 1)[0],
        name,
        [
            (p3.payload_of(r).get("code") == expected_code, f"code={p3.payload_of(r).get('code')}"),
            (not p3.run_dir(case, rid).exists(), "run_dir_not_created"),
        ],
    )


def s01_yaml_outside() -> dict:
    # path_case creates the case, so compute the outside path from a sibling
    # location that cannot be inside the eventual RUN_DIR.
    return path_case(
        "S01_yaml_outside",
        "output_dir: {OUTSIDE}\n",
        "PATH_OUTSIDE_RUN_DIR",
    )


def s02_yaml_traversal() -> dict:
    return path_case("S02_yaml_traversal", "output_dir: ../../escape\n", "PATH_TRAVERSAL")


def s03_yaml_existing_run_dir() -> dict:
    return path_case("S03_yaml_existing", "output_dir: {OLD_RUN}\n", "PATH_EXISTING_RUN_DIR", old_run=True)


def s04_yaml_symlink() -> dict:
    case = p3.new_case("S04_yaml_symlink")
    p3.bootstrap(case)
    p3.make_inputs(case)
    run_dir = case / "run"
    run_dir.mkdir()
    outside = case / "outside"
    outside.mkdir()
    os.symlink(outside, run_dir / "link")
    yaml = run_dir / "t4.yml"
    yaml.write_text("output_dir: link\n", encoding="utf-8")
    try:
        validate_yaml_paths(
            yaml,
            run_dir=run_dir,
            allowed_inputs=[],
            forbidden_run_dirs=[],
        )
        code = "NO_ERROR"
    except PathGuardError as exc:
        code = exc.code
    return result("S04", "YAML symlink escape", [(code == "PATH_SYMLINK_ESCAPE", f"code={code}")])


def s05_command_arg_outside() -> dict:
    case = p3.new_case("S05_command_arg_outside")
    p3.bootstrap(case)
    p3.make_inputs(case)
    rid = "swift0-impact-20261204-71"
    r = p3.run_case(
        case,
        rid,
        command_args=f"--output-params {case / 'outside'} t4.yml",
    )
    return result(
        "S05",
        "command output argument outside RUN_DIR",
        [
            (p3.payload_of(r).get("code") == "PATH_OUTSIDE_RUN_DIR", f"code={p3.payload_of(r).get('code')}"),
            (not p3.run_dir(case, rid).exists(), "run_dir_not_created"),
        ],
    )


def _summary(case: Path, rid: str) -> dict:
    path = p3.run_dir(case, rid) / "diagnostics" / "guard_summary.json"
    return read_json(path) if path.exists() else {}


def s06_timeout_no_kill() -> dict:
    case = p3.new_case("S06_timeout_no_kill")
    p3.bootstrap(case)
    p3.make_inputs(case)
    rid = "swift0-impact-20261204-72"
    started = time.monotonic()
    r = p3.run_case(
        case,
        rid,
        mode="brief_sleep",
        extra=[
            "--timeout", "1",
            "--stall-warning-seconds", "0.5",
            "--heartbeat-seconds", "0.2",
            "--monitor-interval-seconds", "0.2",
        ],
        timeout=30,
    )
    elapsed = time.monotonic() - started
    summary = _summary(case, rid)
    heartbeat = (p3.run_dir(case, rid) / "diagnostics" / "guard_heartbeat.jsonl")
    heartbeat_text = heartbeat.read_text(encoding="utf-8") if heartbeat.exists() else ""
    monitor = summary.get("monitor", {})
    return result(
        "S06",
        "timeout without --kill-on-timeout leaves process running",
        [
            (p3.payload_of(r).get("decision") == "PASS", f"decision={p3.payload_of(r).get('decision')}"),
            (monitor.get("timeout_reached") is True, f"timeout_reached={monitor.get('timeout_reached')}"),
            (monitor.get("kill_requested") is False, f"kill_requested={monitor.get('kill_requested')}"),
            (elapsed >= 2.5, f"elapsed={elapsed:.1f}s"),
            ("timeout_no_kill" in heartbeat_text, "timeout_no_kill_event"),
        ],
    )


def s07_explicit_kill() -> dict:
    case = p3.new_case("S07_explicit_kill")
    p3.bootstrap(case)
    p3.make_inputs(case)
    rid = "swift0-impact-20261204-73"
    r = p3.run_case(
        case,
        rid,
        mode="sleep",
        extra=["--timeout", "1", "--kill-on-timeout"],
        timeout=30,
    )
    manifest = read_json(p3.manifest_path(case, rid)) if p3.manifest_path(case, rid).exists() else {}
    summary = _summary(case, rid)
    return result(
        "S07",
        "explicit --kill-on-timeout produces TIMEOUT failure",
        [
            (p3.payload_of(r).get("code") == "TIMEOUT", f"code={p3.payload_of(r).get('code')}"),
            (manifest.get("failure", {}).get("code") == "TIMEOUT", f"failure={manifest.get('failure', {}).get('code')}"),
            (manifest.get("execution", {}).get("exit_code") == 124, f"exit={manifest.get('execution', {}).get('exit_code')}"),
            (summary.get("kill_requested") is True, f"kill_requested={summary.get('kill_requested')}"),
        ],
    )


def s08_stall_evidence() -> dict:
    case = p3.new_case("S08_stall_evidence")
    p3.bootstrap(case)
    p3.make_inputs(case)
    rid = "swift0-impact-20261204-74"
    r = p3.run_case(
        case,
        rid,
        mode="brief_sleep",
        extra=[
            "--timeout", "10",
            "--stall-warning-seconds", "0.5",
            "--heartbeat-seconds", "0.2",
            "--monitor-interval-seconds", "0.2",
        ],
        timeout=30,
    )
    diagnostics = p3.run_dir(case, rid) / "diagnostics"
    stall = diagnostics / "guard_stall.json"
    stall_event = read_json(stall) if stall.exists() else {}
    summary = _summary(case, rid)
    monitor = summary.get("monitor", {})
    return result(
        "S08",
        "suspected stall diagnostics are preserved",
        [
            (p3.payload_of(r).get("decision") == "PASS", f"decision={p3.payload_of(r).get('decision')}"),
            (stall.exists(), "guard_stall.json"),
            (
                monitor.get("suspected_stall") is True
                or stall_event.get("monitor", {}).get("suspected_stall") is True,
                f"suspected_stall={monitor.get('suspected_stall')}",
            ),
            (bool(monitor.get("stall_since_utc")), f"stall_since={monitor.get('stall_since_utc')}"),
        ],
    )


def s09_early_failure() -> dict:
    case = p3.new_case("S09_early_failure")
    p3.bootstrap(case)
    p3.make_inputs(case)
    rid = "swift0-impact-20261204-75"
    r = p3.run_case(case, rid, env_extra={"T8_FAULT_INJECT": "input_copy_fail"})
    manifest = read_json(p3.manifest_path(case, rid)) if p3.manifest_path(case, rid).exists() else {}
    validation = p3.validate(
        case,
        p3.manifest_path(case, rid),
        p3.run_dir(case, rid),
        expected_status="failed",
    ) if p3.manifest_path(case, rid).exists() else {"payload": {}}
    return result(
        "S09",
        "early failure manifest has early_failure scope",
        [
            (p3.payload_of(r).get("code") == "INPUT_COPY_FAILED", f"code={p3.payload_of(r).get('code')}"),
            (manifest.get("manifest_scope") == "early_failure", f"scope={manifest.get('manifest_scope')}"),
            (manifest.get("execution", {}).get("status") == "failed", f"status={manifest.get('execution', {}).get('status')}"),
            (p3.payload_of(validation).get("decision") == "PASS", f"validator={p3.payload_of(validation).get('decision')}"),
        ],
    )


def s10_binary_fd_identity() -> dict:
    case = p3.new_case("S10_binary_fd_identity")
    p3.bootstrap(case)
    p3.make_inputs(case)
    rid = "swift0-impact-20261204-76"
    r = p3.run_case(case, rid)
    summary = _summary(case, rid)
    identity_before = summary.get("binary_identity_before", {})
    identity_after = summary.get("binary_identity_after", {})
    return result(
        "S10",
        "binary execution uses verified fd identity",
        [
            (p3.payload_of(r).get("decision") == "PASS", f"decision={p3.payload_of(r).get('decision')}"),
            (str(summary.get("binary_fd_exec", "")).startswith("/proc/self/fd/"), f"fd_exec={summary.get('binary_fd_exec')}"),
            (identity_before.get("sha256") == identity_after.get("sha256"), "identity_sha_stable"),
            (summary.get("binary_identity_changed") is False, f"changed={summary.get('binary_identity_changed')}"),
        ],
    )


def s11_binary_swap_after_start() -> dict:
    case = p3.new_case("S11_binary_swap_after_start")
    p3.bootstrap(case)
    p3.make_inputs(case)
    rid = "swift0-impact-20261204-77"
    env = dict(p3.BASE_ENV)
    env["T8_FAKE_MODE"] = "brief_sleep"
    proc = subprocess.Popen(
        [sys.executable, str(p3.GUARD), *p3.run_args(case, rid, "brief_sleep")],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    ready = p3.wait_for_ready(case, rid, timeout=20)
    new_binary = case / "inputs" / "fake_swift_new"
    shutil.copyfile(p3.SRC / "fake_swift.py", new_binary)
    new_binary.chmod(0o755)
    with new_binary.open("a", encoding="utf-8") as handle:
        handle.write("\n# replaced while the child was running\n")
    if ready:
        os.replace(new_binary, case / "inputs" / "fake_swift")
    out, err = proc.communicate(timeout=30)
    payload = p3.parse_stdout(out) or {}
    manifest = read_json(p3.manifest_path(case, rid)) if p3.manifest_path(case, rid).exists() else {}
    summary = _summary(case, rid)
    log = (p3.run_dir(case, rid) / "run.log").read_text(encoding="utf-8", errors="ignore")
    return result(
        "S11",
        "path swap after start cannot change the executed fd",
        [
            (ready, "child_ready"),
            (payload.get("code") == "BINARY_CHANGED", f"code={payload.get('code')}"),
            (manifest.get("failure", {}).get("code") == "BINARY_CHANGED", f"failure={manifest.get('failure', {}).get('code')}"),
            ("FAKE_SWIFT_START" in log, "original_binary_executed"),
            (str(summary.get("binary_fd_exec", "")).startswith("/proc/self/fd/"), f"fd_exec={summary.get('binary_fd_exec')}"),
            (summary.get("binary_identity_changed") is True, f"changed={summary.get('binary_identity_changed')}"),
        ],
    )


def _find_enums(node: object, key: str) -> list[list]:
    found: list[list] = []
    if isinstance(node, dict):
        for name, value in node.items():
            if name == key and isinstance(value, dict) and isinstance(value.get("enum"), list):
                found.append(value["enum"])
            found.extend(_find_enums(value, key))
    elif isinstance(node, list):
        for item in node:
            found.extend(_find_enums(item, key))
    return found


def s12_schema_enum_consistency() -> dict:
    schemas = p3.SRC.parent / "schemas"
    registry_schema = json.loads((schemas / "T8_REGISTRY_SCHEMA.json").read_text(encoding="utf-8"))
    manifest_schema = json.loads((schemas / "T8_MANIFEST_SCHEMA.json").read_text(encoding="utf-8"))
    data_status_enums = _find_enums(registry_schema, "data_status")
    scope_enums = _find_enums(manifest_schema, "manifest_scope")
    data_status_ok = bool(data_status_enums) and all(
        set(enum) == set(DATA_STATUSES) for enum in data_status_enums
    )
    scope_ok = bool(scope_enums) and all(
        {"planned_reservation", "run_dir", "early_failure"}.issubset(set(enum))
        for enum in scope_enums
    )
    monitor = manifest_schema.get("$defs", {}).get("execution", {}).get("properties", {}).get("monitor")
    return result(
        "S12",
        "schema and code enums are consistent",
        [
            (data_status_ok, f"data_status_enums={data_status_enums}"),
            (scope_ok, f"manifest_scope_enums={scope_enums}"),
            (isinstance(monitor, dict), "execution.monitor schema"),
        ],
    )


def s13_output_overlaps_input() -> dict:
    case = p3.new_case("S13_output_overlaps_input")
    p3.bootstrap(case)
    data = p3.make_inputs(case)
    set_yaml(case, f"output_dir: {data['yaml']['path']}\n")
    rid = "swift0-impact-20261204-78"
    r = p3.run_case(case, rid)
    return result(
        "S13",
        "YAML output path aliases an allowed input",
        [
            (p3.payload_of(r).get("code") == "PATH_OUTPUT_OVERLAPS_INPUT", f"code={p3.payload_of(r).get('code')}"),
            (not p3.run_dir(case, rid).exists(), "run_dir_not_created"),
        ],
    )


def s14_command_wrong_yaml() -> dict:
    case = p3.new_case("S14_command_wrong_yaml")
    p3.bootstrap(case)
    p3.make_inputs(case)
    rid = "swift0-impact-20261204-79"
    r = p3.run_case(case, rid, command_args="wrong.yml")
    return result(
        "S14",
        "command basename does not match verified YAML",
        [
            (p3.payload_of(r).get("code") == "PATH_COMMAND_YAML_MISMATCH", f"code={p3.payload_of(r).get('code')}"),
            (not p3.run_dir(case, rid).exists(), "run_dir_not_created"),
        ],
    )


def s15_input_role_allows_readonly_eos() -> dict:
    case = p3.new_case("S15_input_role")
    p3.bootstrap(case)
    data = p3.make_inputs(case)
    set_yaml(
        case,
        "InitialConditions:\n"
        f"  file_name: {data['combined_hdf5']['path']}\n",
    )
    rid = "swift0-impact-20261204-80"
    r = p3.run_case(case, rid)
    return result(
        "S15",
        "read-only InitialConditions input is accepted",
        [
            (p3.payload_of(r).get("decision") == "PASS", f"code={p3.payload_of(r).get('code')}"),
            (p3.run_dir(case, rid).exists(), "run_dir_created"),
        ],
    )


def s16_output_role_inside_run_dir() -> dict:
    case = p3.new_case("S16_output_role")
    p3.bootstrap(case)
    p3.make_inputs(case)
    set_yaml(case, "Snapshots:\n  subdir: snapshots\n")
    rid = "swift0-impact-20261204-81"
    r = p3.run_case(case, rid)
    return result(
        "S16",
        "output subdir inside RUN_DIR is accepted",
        [
            (p3.payload_of(r).get("decision") == "PASS", f"code={p3.payload_of(r).get('code')}"),
            (p3.run_dir(case, rid).exists(), "run_dir_created"),
        ],
    )


def main() -> int:
    p3.FIX.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    tests = [
        s01_yaml_outside(),
        s02_yaml_traversal(),
        s03_yaml_existing_run_dir(),
        s04_yaml_symlink(),
        s05_command_arg_outside(),
        s06_timeout_no_kill(),
        s07_explicit_kill(),
        s08_stall_evidence(),
        s09_early_failure(),
        s10_binary_fd_identity(),
        s11_binary_swap_after_start(),
        s12_schema_enum_consistency(),
        s13_output_overlaps_input(),
        s14_command_wrong_yaml(),
        s15_input_role_allows_readonly_eos(),
        s16_output_role_inside_run_dir(),
    ]
    passed = sum(1 for test in tests if test["result"] == "PASS")
    summary = {
        "schema_version": "1.0",
        "suite": "t8-safety-sandbox",
        "sandbox": str(p3.SB),
        "source_dir": str(p3.SRC),
        "tests": tests,
        "summary": {"pass": passed, "fail": len(tests) - passed, "total": len(tests)},
    }
    write_json(RESULTS / "safety_results.json", summary)
    lines = [
        "# T8 Safety Test Results",
        "",
        f"- sandbox: `{p3.SB}`",
        f"- result: **{passed}/{len(tests)} PASS**",
        "",
        "| ID | Test | Result | Actual |",
        "|---|---|---|---|",
    ]
    for test in tests:
        lines.append(f"| {test['id']} | {test['name']} | **{test['result']}** | {test['actual']} |")
    (RESULTS / "TEST_RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"pass": passed, "fail": len(tests) - passed, "total": len(tests), "results": str(RESULTS / "safety_results.json")}, ensure_ascii=False, indent=2))
    return 0 if passed == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
