#!/usr/bin/env python3
"""T8 Phase 2 run_manifest.json validator.

Validates manifest structure, input/output SHA-256 values, and the
SHA256SUMS ledger. It is strictly read-only.

Exit codes:
  0 = PASS
  2 = REJECT (expected validation failure)
  3 = ERROR (unexpected validator failure)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from t8_common import (
    EXECUTION_STATUSES,
    ValidationResult,
    check_file_entry,
    is_run_id,
    is_within,
    load_json,
    parse_utc,
    verify_sha256sums,
)

REQUIRED_TOP = (
    "schema_version",
    "run_id",
    "stage",
    "created_utc",
    "git",
    "environment",
    "inputs",
    "execution",
    "outputs",
    "verification",
    "backup",
)
REQUIRED_INPUTS = ("yaml", "combined_hdf5", "binary")
REQUIRED_EXECUTION = ("command", "cwd", "status", "start_utc", "wall_seconds")


class ManifestValidator:
    def __init__(
        self,
        *,
        manifest_path: Path,
        run_dir: Path,
        expected_run_id: str | None = None,
    ) -> None:
        self.manifest_path = manifest_path
        self.run_dir = run_dir
        self.expected_run_id = expected_run_id

    def validate(self) -> ValidationResult:
        result = ValidationResult("manifest")
        result.details = {
            "manifest": str(self.manifest_path),
            "run_dir": str(self.run_dir),
            "expected_run_id": self.expected_run_id,
        }

        try:
            run_dir = self.run_dir.expanduser().resolve()
        except OSError as exc:
            result.check("run_dir_resolve", False, str(exc))
            return result.reject("RUN_DIR_ERROR", f"cannot resolve RUN_DIR: {exc}")
        result.details["resolved_run_dir"] = str(run_dir)

        if not run_dir.exists() or not run_dir.is_dir():
            result.check("run_dir_exists", False, str(run_dir))
            return result.reject("RUN_DIR_MISSING", "RUN_DIR does not exist")

        manifest_path = self.manifest_path.expanduser()
        if not manifest_path.is_absolute():
            manifest_path = (run_dir / manifest_path).resolve()
        else:
            manifest_path = manifest_path.resolve()
        result.details["resolved_manifest"] = str(manifest_path)

        if not manifest_path.exists() or not manifest_path.is_file():
            result.check("manifest_exists", False, str(manifest_path))
            return result.reject("MANIFEST_MISSING", "manifest file does not exist")
        if manifest_path.parent != run_dir:
            result.check("manifest_within_run_dir", False, str(manifest_path))
            return result.reject("MANIFEST_OUTSIDE_RUN_DIR", "manifest must be directly inside RUN_DIR")
        result.check("manifest_within_run_dir", True, str(manifest_path))

        manifest, error = load_json(manifest_path)
        if error:
            result.check("manifest_json", False, error)
            return result.reject("INVALID_JSON", f"manifest JSON is invalid: {error}")
        if not isinstance(manifest, dict):
            result.check("manifest_schema", False, "top-level value is not an object")
            return result.reject("MANIFEST_SCHEMA_INVALID", "manifest must be a JSON object")
        result.check("manifest_json", True, "valid JSON object")

        # Required top-level keys. body is allowed to be null, so it is checked
        # for key presence separately.
        for field in REQUIRED_TOP:
            present = field in manifest
            result.check(f"manifest.{field}", present, "present" if present else "missing")
            if not present:
                return result.reject("MANIFEST_FIELD_MISSING", f"manifest.{field} is missing")
        if "body" not in manifest:
            result.check("manifest.body", False, "missing")
            return result.reject("MANIFEST_FIELD_MISSING", "manifest.body is missing")
        result.check("manifest.body", True, repr(manifest.get("body")))

        if manifest.get("schema_version") != "1.0":
            result.check("manifest.schema_version", False, repr(manifest.get("schema_version")))
            return result.reject("MANIFEST_SCHEMA_INVALID", "schema_version must be 1.0")
        result.check("manifest.schema_version", True, "1.0")

        run_id = manifest.get("run_id")
        if not is_run_id(run_id):
            result.check("manifest.run_id", False, repr(run_id))
            return result.reject("INVALID_RUN_ID", "manifest.run_id is not canonical")
        if self.expected_run_id is not None and run_id != self.expected_run_id:
            result.check("manifest.run_id_matches_expected", False, f"{run_id} != {self.expected_run_id}")
            return result.reject("RUN_ID_MISMATCH", "manifest.run_id does not match expected RUN_ID")
        result.check("manifest.run_id", True, run_id)
        result.check("manifest.run_id_matches_expected", True, self.expected_run_id or "not specified")

        if manifest.get("stage") not in {"ic", "settle", "impact", "analysis"}:
            result.check("manifest.stage", False, repr(manifest.get("stage")))
            return result.reject("MANIFEST_SCHEMA_INVALID", "stage is not recognized")
        if manifest.get("body") not in {None, "target", "impactor", "combined"}:
            result.check("manifest.body_value", False, repr(manifest.get("body")))
            return result.reject("MANIFEST_SCHEMA_INVALID", "body is not recognized")
        result.check("manifest.stage", True, str(manifest.get("stage")))
        result.check("manifest.body_value", True, str(manifest.get("body")))

        if parse_utc(manifest.get("created_utc")) is None:
            result.check("manifest.created_utc", False, repr(manifest.get("created_utc")))
            return result.reject("MANIFEST_SCHEMA_INVALID", "created_utc is not ISO-8601")
        result.check("manifest.created_utc", True, str(manifest.get("created_utc")))

        for field in ("git", "environment"):
            if not isinstance(manifest.get(field), dict):
                result.check(f"manifest.{field}", False, "not an object")
                return result.reject("MANIFEST_SCHEMA_INVALID", f"{field} must be an object")
            result.check(f"manifest.{field}", True, "object")

        # Inputs.
        inputs = manifest.get("inputs")
        if not isinstance(inputs, dict):
            result.check("manifest.inputs", False, "not an object")
            return result.reject("MANIFEST_SCHEMA_INVALID", "inputs must be an object")
        for key in REQUIRED_INPUTS:
            entry = inputs.get(key)
            if not isinstance(entry, dict):
                result.check(f"inputs.{key}", False, "missing entry")
                return result.reject("MANIFEST_FIELD_MISSING", f"inputs.{key} is missing")
            if not check_file_entry(
                entry,
                run_dir,
                result,
                f"inputs.{key}",
                allow_outside=(key == "binary"),
                check_size=True,
            ):
                return result.reject("INPUT_SHA_MISMATCH", f"inputs.{key} failed path/SHA verification")
        result.check("inputs_all_verified", True, "yaml, combined_hdf5, binary")

        # Execution.
        execution = manifest.get("execution")
        if not isinstance(execution, dict):
            result.check("manifest.execution", False, "not an object")
            return result.reject("MANIFEST_SCHEMA_INVALID", "execution must be an object")
        for field in REQUIRED_EXECUTION:
            present = field in execution and execution.get(field) is not None
            result.check(f"execution.{field}", present, "present" if present else "missing or null")
            if not present:
                return result.reject("MANIFEST_FIELD_MISSING", f"execution.{field} is missing")
        status = execution.get("status")
        if status not in EXECUTION_STATUSES:
            result.check("execution.status", False, repr(status))
            return result.reject("MANIFEST_SCHEMA_INVALID", "execution.status is not recognized")
        result.check("execution.status", True, status)

        if not isinstance(execution.get("command"), str) or not execution["command"].strip():
            result.check("execution.command_value", False, repr(execution.get("command")))
            return result.reject("MANIFEST_SCHEMA_INVALID", "execution.command must be a non-empty string")
        if not isinstance(execution.get("cwd"), str) or not execution["cwd"].strip():
            result.check("execution.cwd_value", False, repr(execution.get("cwd")))
            return result.reject("MANIFEST_SCHEMA_INVALID", "execution.cwd must be a non-empty string")
        result.check("execution.command_value", True, execution["command"])
        result.check("execution.cwd_value", True, execution["cwd"])

        start = parse_utc(execution.get("start_utc"))
        if start is None:
            result.check("execution.start_utc", False, repr(execution.get("start_utc")))
            return result.reject("MANIFEST_SCHEMA_INVALID", "execution.start_utc is not ISO-8601")
        result.check("execution.start_utc", True, str(execution.get("start_utc")))

        wall_seconds = execution.get("wall_seconds")
        if not isinstance(wall_seconds, int) or wall_seconds < 0:
            result.check("execution.wall_seconds", False, repr(wall_seconds))
            return result.reject("MANIFEST_SCHEMA_INVALID", "execution.wall_seconds must be a non-negative integer")
        result.check("execution.wall_seconds", True, str(wall_seconds))

        for field in ("end_utc", "exit_code"):
            present = field in execution
            result.check(f"execution.{field}_key", present, "present" if present else "missing")
            if not present:
                return result.reject("MANIFEST_FIELD_MISSING", f"execution.{field} key is missing")

        end_value = execution.get("end_utc")
        exit_value = execution.get("exit_code")
        if status == "completed":
            if parse_utc(end_value) is None:
                result.check("execution.end_utc", False, repr(end_value))
                return result.reject("MANIFEST_FIELD_MISSING", "completed run needs execution.end_utc")
            if exit_value != 0:
                result.check("execution.exit_code", False, repr(exit_value))
                return result.reject("MANIFEST_SCHEMA_INVALID", "completed run must have exit_code 0")
            result.check("execution.end_utc", True, str(end_value))
            result.check("execution.exit_code", True, "0")
        elif status == "running":
            if end_value is not None:
                result.check("execution.end_utc", False, "running run must not have end_utc")
                return result.reject("MANIFEST_SCHEMA_INVALID", "running run must not have end_utc")
            if exit_value is not None:
                result.check("execution.exit_code", False, "running run must not have exit_code")
                return result.reject("MANIFEST_SCHEMA_INVALID", "running run must not have exit_code")
            result.check("execution.end_utc", True, "null while running")
            result.check("execution.exit_code", True, "null while running")
        else:
            # Failed/aborted/unknown/quarantined runs may have null end/exit.
            result.check("execution.end_utc", True, repr(end_value))
            result.check("execution.exit_code", True, repr(exit_value))

        history = manifest.get("status_history")
        if history is not None:
            if not isinstance(history, list):
                result.check("status_history", False, "not an array")
                return result.reject("MANIFEST_SCHEMA_INVALID", "status_history must be an array")
            for index, item in enumerate(history):
                if not isinstance(item, dict) or item.get("status") not in EXECUTION_STATUSES:
                    result.check(f"status_history[{index}]", False, "invalid status entry")
                    return result.reject("MANIFEST_SCHEMA_INVALID", "status_history contains an invalid entry")
            result.check("status_history", True, f"entries={len(history)}")
        else:
            result.check("status_history", True, "not present (optional)")

        # Outputs.
        outputs = manifest.get("outputs")
        if not isinstance(outputs, dict):
            result.check("manifest.outputs", False, "not an object")
            return result.reject("MANIFEST_SCHEMA_INVALID", "outputs must be an object")
        snapshots = outputs.get("snapshots")
        if not isinstance(snapshots, dict):
            result.check("outputs.snapshots", False, "not an object")
            return result.reject("MANIFEST_SCHEMA_INVALID", "outputs.snapshots must be an object")
        count = snapshots.get("count")
        if not isinstance(count, int) or count < 0:
            result.check("outputs.snapshots.count", False, repr(count))
            return result.reject("MANIFEST_SCHEMA_INVALID", "outputs.snapshots.count must be a non-negative integer")
        result.check("outputs.snapshots.count", True, str(count))

        sums_value = snapshots.get("sha256sums")
        if count > 0:
            if not isinstance(sums_value, str) or not sums_value.strip():
                result.check("outputs.snapshots.sha256sums", False, repr(sums_value))
                return result.reject("MANIFEST_FIELD_MISSING", "snapshots.sha256sums is required when count > 0")
            sums_path = (run_dir / sums_value).resolve() if not Path(sums_value).is_absolute() else Path(sums_value).resolve()
            if not is_within(sums_path, run_dir):
                result.check("outputs.snapshots.sha256sums_within_run_dir", False, str(sums_path))
                return result.reject("OUTPUT_PATH_UNSAFE", "SHA256SUMS must be inside RUN_DIR")
            if not verify_sha256sums(sums_path, run_dir, result, "outputs.snapshots.sha256sums"):
                return result.reject("OUTPUT_SHA_MISMATCH", "SHA256SUMS verification failed")
            result.check("outputs.snapshots.sha256sums", True, str(sums_path))

            first = snapshots.get("first")
            last = snapshots.get("last")
            for label, value in (("first", first), ("last", last)):
                if not isinstance(value, str) or not value.strip():
                    result.check(f"outputs.snapshots.{label}", False, repr(value))
                    return result.reject("MANIFEST_FIELD_MISSING", f"snapshots.{label} is required when count > 0")
                target = (run_dir / value).resolve() if not Path(value).is_absolute() else Path(value).resolve()
                if not is_within(target, run_dir) or not target.is_file():
                    result.check(f"outputs.snapshots.{label}", False, str(target))
                    return result.reject("OUTPUT_PATH_UNSAFE", f"snapshots.{label} is missing or outside RUN_DIR")
                result.check(f"outputs.snapshots.{label}", True, str(target))

            snapshot_dir = run_dir / "snapshots"
            actual_count = len(list(snapshot_dir.glob("*.hdf5"))) if snapshot_dir.is_dir() else 0
            count_ok = actual_count == count
            result.check("outputs.snapshots.actual_count", count_ok, f"expected={count} actual={actual_count}")
            if not count_ok:
                return result.reject("OUTPUT_COUNT_MISMATCH", "snapshot count does not match manifest")
        else:
            result.check("outputs.snapshots.sha256sums", True, "not required for count=0")
            result.check("outputs.snapshots.actual_count", True, "count=0")

        # Completed impact runs need statistics and restart ledgers.
        if status == "completed":
            for field in ("statistics", "restart"):
                if not isinstance(outputs.get(field), dict):
                    result.check(f"outputs.{field}", False, "missing or not an object")
                    return result.reject("MANIFEST_FIELD_MISSING", f"outputs.{field} is required for completed runs")
                result.check(f"outputs.{field}", True, "object")

        statistics = outputs.get("statistics")
        if statistics is not None:
            if not isinstance(statistics, dict) or not check_file_entry(
                statistics, run_dir, result, "outputs.statistics", allow_outside=False, check_size=True
            ):
                return result.reject("OUTPUT_SHA_MISMATCH", "outputs.statistics failed path/SHA verification")
            result.check("outputs.statistics", True, "verified")

        restart = outputs.get("restart")
        if restart is not None:
            if not isinstance(restart, dict):
                result.check("outputs.restart", False, "not an object")
                return result.reject("MANIFEST_SCHEMA_INVALID", "outputs.restart must be an object")
            restart_count = restart.get("count")
            files = restart.get("files")
            if not isinstance(restart_count, int) or restart_count < 0 or not isinstance(files, list):
                result.check("outputs.restart.structure", False, "count/files invalid")
                return result.reject("MANIFEST_SCHEMA_INVALID", "restart count/files are invalid")
            if restart_count != len(files):
                result.check("outputs.restart.count", False, f"count={restart_count} files={len(files)}")
                return result.reject("OUTPUT_COUNT_MISMATCH", "restart count does not match files length")
            result.check("outputs.restart.count", True, str(restart_count))
            for index, entry in enumerate(files):
                if not check_file_entry(entry, run_dir, result, f"outputs.restart.files[{index}]", allow_outside=False, check_size=True):
                    return result.reject("OUTPUT_SHA_MISMATCH", f"restart file {index} failed path/SHA verification")
            result.check("outputs.restart.files", True, f"verified={len(files)}")

        xmf = outputs.get("xmf")
        if xmf is not None:
            if not isinstance(xmf, dict) or not check_file_entry(
                xmf, run_dir, result, "outputs.xmf", allow_outside=False, check_size=True
            ):
                return result.reject("OUTPUT_SHA_MISMATCH", "outputs.xmf failed path/SHA verification")
            result.check("outputs.xmf", True, "verified")

        # Verification and backup are P1 structure checks.
        verification = manifest.get("verification")
        if not isinstance(verification, dict):
            result.check("manifest.verification", False, "not an object")
            return result.reject("MANIFEST_SCHEMA_INVALID", "verification must be an object")
        for field in ("preflight", "postflight"):
            value = verification.get(field)
            present = isinstance(value, str) and bool(value.strip())
            result.check(f"verification.{field}", present, repr(value))
            if not present:
                return result.reject("MANIFEST_FIELD_MISSING", f"verification.{field} is missing")
        result.check("verification", True, "preflight/postflight present")

        backup = manifest.get("backup")
        if not isinstance(backup, dict):
            result.check("manifest.backup", False, "not an object")
            return result.reject("MANIFEST_SCHEMA_INVALID", "backup must be an object")
        if "archive_path" not in backup:
            result.check("backup.archive_path", False, "missing")
            return result.reject("MANIFEST_FIELD_MISSING", "backup.archive_path is missing")
        if not isinstance(backup.get("restore_tested"), bool):
            result.check("backup.restore_tested", False, repr(backup.get("restore_tested")))
            return result.reject("MANIFEST_SCHEMA_INVALID", "backup.restore_tested must be boolean")
        result.check("backup.archive_path", True, repr(backup.get("archive_path")))
        result.check("backup.restore_tested", True, str(backup.get("restore_tested")))

        result.check("no_write_performed", True, "validator is read-only")
        return result.accept("PASS", "manifest structure, input SHA, output SHA, and SHA256SUMS passed")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="T8 Phase 2 read-only run_manifest.json validator")
    parser.add_argument("--manifest", required=True, help="path to run_manifest.json")
    parser.add_argument("--run-dir", required=True, help="RUN_DIR containing the manifest and outputs")
    parser.add_argument("--expected-run-id", default=None, help="optional expected canonical RUN_ID")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        validator = ManifestValidator(
            manifest_path=Path(args.manifest),
            run_dir=Path(args.run_dir),
            expected_run_id=args.expected_run_id,
        )
        result = validator.validate()
    except Exception as exc:  # unexpected validator bug; do not hide it
        result = ValidationResult("manifest")
        result.check("unexpected_exception", False, f"{type(exc).__name__}: {exc}")
        result.reject("INTERNAL_ERROR", "unexpected validator failure")

    payload = result.to_dict()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"MANIFEST {result.decision} | {result.code} | {result.message}")
        for check in result.checks:
            print(f"{'PASS' if check['ok'] else 'FAIL'} | {check['check']} | {check['detail']}")

    if result.passed:
        return 0
    return 3 if result.code == "INTERNAL_ERROR" else 2


if __name__ == "__main__":
    sys.exit(main())
