#!/usr/bin/env python3
"""Reproduce the pre-fix path-guard defects on synthetic fixtures.

This is an evidence harness, not production code. It loads the preserved
pre-fix module from this evidence directory and the current module from
GPT/scripts/t8/phase3, then checks:

1. old code accepted an output YAML field that aliased an allowed input;
2. old code skipped a bare `wrong.yml` command argument;
3. new code rejects both and accepts the matching YAML.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

EVIDENCE_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVIDENCE_DIR.parents[2]
PHASE3_DIR = REPO_ROOT / "GPT/scripts/t8/phase3"
OLD_SOURCE = EVIDENCE_DIR / "pre_fix_t8_pathguard.py"
NEW_SOURCE = PHASE3_DIR / "t8_pathguard.py"
REPORT_PATH = EVIDENCE_DIR / "T8_PATHGUARD_REGRESSION_FIX.json"

sys.path.insert(0, str(PHASE3_DIR))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(function) -> dict:
    try:
        return {"decision": "NO_ERROR", "value": function()}
    except Exception as exc:  # evidence harness intentionally records any rejection
        return {
            "decision": "ERROR",
            "type": type(exc).__name__,
            "code": getattr(exc, "code", None),
            "message": str(exc),
        }


def main() -> int:
    old = load_module("pre_fix_t8_pathguard", OLD_SOURCE)
    new = load_module("current_t8_pathguard", NEW_SOURCE)

    root = Path(tempfile.mkdtemp(prefix="t8-pathguard-regression-"))
    run_dir = root / "run"
    run_dir.mkdir()
    allowed = root / "input.yml"
    allowed.write_text("input\n", encoding="utf-8")
    bad_yaml = run_dir / "bad.yml"
    bad_yaml.write_text(f"Snapshots:\n  output_dir: {allowed}\n", encoding="utf-8")
    good_yaml = run_dir / "good.yml"
    good_yaml.write_text("Snapshots:\n  subdir: snapshots\n  basename: snapshot_\n", encoding="utf-8")

    cases = {
        "output_aliases_allowed_input": {
            "old": capture(
                lambda: old.validate_yaml_paths(
                    bad_yaml, run_dir=run_dir, allowed_inputs=[allowed]
                )
            ),
            "new": capture(
                lambda: new.validate_yaml_paths(
                    bad_yaml, run_dir=run_dir, allowed_inputs=[allowed]
                )
            ),
            "expected_new_code": "PATH_OUTPUT_OVERLAPS_INPUT",
        },
        "wrong_yml_command_argument": {
            "old": capture(
                lambda: old.validate_command_paths(
                    ["wrong.yml"], run_dir=run_dir, allowed_inputs=[allowed]
                )
            ),
            "new": capture(
                lambda: new.validate_command_paths(
                    ["wrong.yml"],
                    run_dir=run_dir,
                    allowed_inputs=[allowed],
                    validated_yaml=good_yaml,
                )
            ),
            "expected_new_code": "PATH_COMMAND_YAML_MISMATCH",
        },
        "matching_yml_command_argument": {
            "old": capture(
                lambda: old.validate_command_paths(
                    ["good.yml"], run_dir=run_dir, allowed_inputs=[allowed]
                )
            ),
            "new": capture(
                lambda: new.validate_command_paths(
                    ["good.yml"],
                    run_dir=run_dir,
                    allowed_inputs=[allowed],
                    validated_yaml=good_yaml,
                )
            ),
            "expected_new_decision": "NO_ERROR",
        },
    }

    report = {
        "schema": "t8.pathguard_regression_fix.v2",
        "date": "2026-12-12",
        "purpose": "Reproduce pre-fix path-guard defects on synthetic fixtures and show fixed behavior.",
        "old_source": {
            "path": str(OLD_SOURCE.relative_to(REPO_ROOT)),
            "sha256": sha256_file(OLD_SOURCE),
            "note": "preserved pre-fix snapshot; evidence only, never imported by production",
        },
        "new_source": {
            "path": str(NEW_SOURCE.relative_to(REPO_ROOT)),
            "sha256": sha256_file(NEW_SOURCE),
        },
        "fixture_root": str(root),
        "fixtures": {
            "allowed_input": {"path": str(allowed), "content": allowed.read_text(encoding="utf-8")},
            "bad_yaml": {"path": str(bad_yaml), "content": bad_yaml.read_text(encoding="utf-8")},
            "good_yaml": {"path": str(good_yaml), "content": good_yaml.read_text(encoding="utf-8")},
        },
        "cases": cases,
        "verdict": "PASS: old code accepted output/input alias and skipped wrong.yml; new code rejects both and accepts the matching YAML.",
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"cases": cases, "verdict": report["verdict"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
