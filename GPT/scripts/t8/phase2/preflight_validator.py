#!/usr/bin/env python3
"""T8 Phase 2 preflight validator.

Checks a proposed RUN before any output directory is created. It is strictly
read-only: it never creates, moves, deletes, or writes a RUN_DIR.

Exit codes:
  0 = PASS
  2 = REJECT (expected validation failure)
  3 = ERROR (unexpected validator failure)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from t8_common import (
    ValidationResult,
    check_file_entry,
    is_run_id,
    is_within,
    load_json,
    verify_sha256sums,
)

REQUIRED_INPUTS = ("yaml", "combined_hdf5", "binary")


class PreflightValidator:
    def __init__(
        self,
        *,
        registry_path: Path,
        runs_root: Path,
        run_id: str,
        run_dir: Path,
        inputs: dict,
        force: bool = False,
        new_run: bool = False,
        allow_empty_existing: bool = False,
    ) -> None:
        self.registry_path = registry_path
        self.runs_root = runs_root
        self.run_id = run_id
        self.run_dir = run_dir
        self.inputs = inputs
        self.force = force
        self.new_run = new_run
        self.allow_empty_existing = allow_empty_existing

    def validate(self) -> ValidationResult:
        result = ValidationResult("preflight")
        result.details = {
            "run_id": self.run_id,
            "run_dir": str(self.run_dir),
            "runs_root": str(self.runs_root),
            "registry": str(self.registry_path),
            "force": self.force,
            "new_run": self.new_run,
            "allow_empty_existing": self.allow_empty_existing,
        }

        # 0. Force is never a valid escape hatch.
        if self.force:
            result.check("force_not_used", False, "--force is forbidden")
            return result.reject("FORCE_NOT_ALLOWED", "--force is not permitted")
        result.check("force_not_used", True, "no --force")

        # 1. RUN_ID format.
        if not is_run_id(self.run_id):
            result.check("run_id_format", False, self.run_id)
            return result.reject("INVALID_RUN_ID", "RUN_ID does not match the canonical pattern")
        result.check("run_id_format", True, self.run_id)

        # 2. Path containment. A proposed RUN_DIR must be under runs_root.
        try:
            run_dir = self.run_dir.expanduser().resolve()
            runs_root = self.runs_root.expanduser().resolve()
        except OSError as exc:
            result.check("path_resolve", False, str(exc))
            return result.reject("PATH_ERROR", f"cannot resolve path: {exc}")
        result.details["resolved_run_dir"] = str(run_dir)
        result.details["resolved_runs_root"] = str(runs_root)
        if run_dir == runs_root or not is_within(run_dir, runs_root):
            result.check("run_dir_within_root", False, str(run_dir))
            return result.reject("RUN_DIR_OUTSIDE_ROOT", "RUN_DIR must be a child of runs_root")
        result.check("run_dir_within_root", True, str(run_dir))

        # 3. Registry must exist and be structurally valid.
        registry, registry_error = load_json(self.registry_path)
        if registry_error:
            result.check("registry_readable", False, registry_error)
            return result.reject("REGISTRY_INVALID", f"registry is not readable: {registry_error}")
        if not isinstance(registry, dict) or not isinstance(registry.get("runs"), list):
            result.check("registry_schema", False, "expected object with runs[]")
            return result.reject("REGISTRY_INVALID", "registry must be an object with a runs array")
        result.check("registry_schema", True, f"runs={len(registry['runs'])}")

        # 4. Duplicate RUN_ID, regardless of execution status.
        duplicate = None
        for item in registry["runs"]:
            if not isinstance(item, dict):
                result.check("registry_run_entry", False, "run entry is not an object")
                return result.reject("REGISTRY_INVALID", "every runs[] entry must be an object")
            if item.get("run_id") == self.run_id:
                duplicate = item
                break
        if duplicate is not None:
            status = duplicate.get("execution_status", "unknown")
            result.check("run_id_unique", False, f"already registered with status={status}")
            return result.reject(
                "RUN_ID_DUPLICATE",
                f"RUN_ID already exists in registry (status={status})",
            )
        result.check("run_id_unique", True, "not present in registry")

        # 5. Existing RUN_DIR is refused. The empty-dir exception is OFF by
        # default and requires BOTH --new-run and --allow-empty-existing.
        if run_dir.exists():
            if not run_dir.is_dir():
                result.check("run_dir_not_file", False, str(run_dir))
                return result.reject("RUN_DIR_IS_FILE", "RUN_DIR exists and is not a directory")
            try:
                non_empty = any(run_dir.iterdir())
            except OSError as exc:
                result.check("run_dir_readable", False, str(exc))
                return result.reject("RUN_DIR_UNREADABLE", f"cannot inspect RUN_DIR: {exc}")
            if non_empty:
                result.check("run_dir_absent_or_empty", False, "existing non-empty directory")
                return result.reject("RUN_DIR_EXISTS", "RUN_DIR already exists and is not empty")
            if not (self.new_run and self.allow_empty_existing):
                result.check("run_dir_absent_or_empty", False, "empty directory but exception not enabled")
                return result.reject(
                    "RUN_DIR_EXISTS",
                    "RUN_DIR already exists; empty-directory reuse requires --new-run and --allow-empty-existing",
                )
            result.check("run_dir_absent_or_empty", True, "empty directory explicitly allowed")
        else:
            result.check("run_dir_absent_or_empty", True, "RUN_DIR does not exist")

        # 6. A manifest or checksum file must never be silently reused.
        manifest_path = run_dir / "run_manifest.json"
        if manifest_path.exists():
            result.check("manifest_absent", False, str(manifest_path))
            return result.reject("MANIFEST_EXISTS", "run_manifest.json already exists")
        result.check("manifest_absent", True, "no run_manifest.json")

        sums_path = run_dir / "SHA256SUMS"
        if sums_path.exists():
            if not verify_sha256sums(sums_path, run_dir, result, "SHA256SUMS"):
                result.check("sha256sums_ok", False, str(sums_path))
                return result.reject("SHA256SUMS_INVALID", "existing SHA256SUMS failed verification")
            result.check("sha256sums_ok", True, str(sums_path))
        else:
            result.check("sha256sums_ok", True, "no existing SHA256SUMS")

        # 7. Parent must exist and be writable; we do not create it.
        parent = run_dir.parent
        if not parent.exists() or not parent.is_dir():
            result.check("run_dir_parent", False, str(parent))
            return result.reject("RUN_DIR_PARENT_MISSING", "parent directory does not exist")
        if not os.access(parent, os.W_OK):
            result.check("run_dir_parent_writable", False, str(parent))
            return result.reject("RUN_DIR_PARENT_NOT_WRITABLE", "parent directory is not writable")
        result.check("run_dir_parent", True, str(parent))

        # 8. Input SHA-256 checks. This is a read-only comparison.
        if not isinstance(self.inputs, dict):
            result.check("inputs_schema", False, "inputs is not an object")
            return result.reject("INPUTS_INVALID", "inputs JSON must be an object")
        for key in REQUIRED_INPUTS:
            entry = self.inputs.get(key)
            if not isinstance(entry, dict):
                result.check(f"inputs.{key}", False, "missing entry")
                return result.reject("INPUT_MISSING", f"inputs.{key} is missing")
            if not check_file_entry(
                entry,
                Path.cwd(),
                result,
                f"inputs.{key}",
                allow_outside=True,
                check_size=True,
            ):
                return result.reject("INPUT_INVALID", f"inputs.{key} failed path/SHA verification")
        result.check("inputs_all_verified", True, "yaml, combined_hdf5, binary")

        # 9. Do not create the directory; the caller may do that only after PASS.
        result.check("no_write_performed", True, "validator is read-only")
        return result.accept("PASS", "preflight passed; no directory was created")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="T8 Phase 2 read-only RUN preflight validator")
    parser.add_argument("--registry", required=True, help="path to fake/real RUN_REGISTRY.json")
    parser.add_argument("--runs-root", required=True, help="root under which RUN_DIR must live")
    parser.add_argument("--run-id", required=True, help="proposed canonical RUN_ID")
    parser.add_argument("--run-dir", required=True, help="proposed RUN_DIR (must not exist)")
    parser.add_argument("--inputs-json", required=True, help="JSON with yaml/combined_hdf5/binary entries")
    parser.add_argument("--new-run", action="store_true", help="explicit new-run intent")
    parser.add_argument(
        "--allow-empty-existing",
        action="store_true",
        help="OPEN item: allow only an empty existing RUN_DIR when combined with --new-run",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="forbidden compatibility flag; always rejected",
    )
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        with Path(args.inputs_json).open("r", encoding="utf-8") as handle:
            inputs = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        result = ValidationResult("preflight")
        result.check("inputs_json", False, str(exc))
        result.reject("INPUTS_JSON_INVALID", f"cannot read inputs JSON: {exc}")
        inputs = None

    if inputs is not None:
        try:
            validator = PreflightValidator(
                registry_path=Path(args.registry),
                runs_root=Path(args.runs_root),
                run_id=args.run_id,
                run_dir=Path(args.run_dir),
                inputs=inputs,
                force=args.force,
                new_run=args.new_run,
                allow_empty_existing=args.allow_empty_existing,
            )
            result = validator.validate()
        except Exception as exc:  # unexpected validator bug; do not hide it
            result = ValidationResult("preflight")
            result.check("unexpected_exception", False, f"{type(exc).__name__}: {exc}")
            result.reject("INTERNAL_ERROR", "unexpected validator failure")

    payload = result.to_dict()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"PREFLIGHT {result.decision} | {result.code} | {result.message}")
        for check in result.checks:
            print(f"{'PASS' if check['ok'] else 'FAIL'} | {check['check']} | {check['detail']}")

    if result.passed:
        return 0
    return 3 if result.code == "INTERNAL_ERROR" else 2


if __name__ == "__main__":
    sys.exit(main())
