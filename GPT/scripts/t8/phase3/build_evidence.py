#!/usr/bin/env python3
"""Collect per-test evidence from the isolated Phase 3 sandbox.

Copies fixture directories and test results into evidence/<ID>/. No file
outside the sandbox is read or written.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

SB = Path(os.environ["T8_PHASE3_SCRATCH"]).resolve() if os.environ.get("T8_PHASE3_SCRATCH") else Path(__file__).resolve().parent.parent
FIX = SB / "fixture"
RESULTS = SB / "results"
EVIDENCE = SB / "evidence"

CASE_MAP = {
    "T14": ["T14_concurrent"],
    "T15": ["T15_stale_lock"],
    "T16": ["T16_symlink", "T16_output_symlink", "T16_binary_symlink"],
    "T17": ["T17_traversal"],
    "T18": ["T18_running_optional"],
    "T19": ["T19_transitions", "T19_completed", "T19_failed"],
    "T20": ["T20_corrupt", "T20_no_last_good"],
    "T21": ["T21_disk"],
    "T22": ["T22_sigterm", "T22_sigkill"],
    "T23": ["T23_force"],
    "T25": ["T25_concurrent_registry"],
    "T26": ["T26_tmp"],
    "T27/T28": ["T27_28_immutable"],
    "T29": ["T29_absolute_output"],
    "T30": ["T30_pre_exec", "T30_selfmod"],
    "T31": ["T31_runlog_tamper"],
    "T32": ["T32_lock_timeout"],
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def copy_case(source: Path, target: Path) -> None:
    if not source.is_dir():
        return
    shutil.copytree(
        source,
        target,
        symlinks=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )


def symlink_report(root: Path) -> list[str]:
    lines: list[str] = []
    for current, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            path = Path(current) / name
            if path.is_symlink():
                try:
                    lines.append(f"{path.relative_to(root)} -> {os.readlink(path)}")
                except OSError:
                    lines.append(f"{path.relative_to(root)} -> <unreadable>")
    return lines


def main() -> int:
    if EVIDENCE.exists():
        shutil.rmtree(EVIDENCE)
    EVIDENCE.mkdir(parents=True)
    suite = json.loads((RESULTS / "phase3_results.json").read_text(encoding="utf-8"))
    index = [
        "# T8 Phase 3 증거 인덱스",
        "",
        f"- 생성: {utc_now()}",
        f"- 샌드박스: `{SB}`",
        "- 각 디렉터리는 해당 시험의 fixture 원본과 결과 JSON을 보존한다.",
        "",
        "| ID | 판정 | 증거 |",
        "|---|---|---|",
    ]
    for item in suite["tests"]:
        tid = item["id"]
        target = EVIDENCE / tid.replace("/", "_")
        target.mkdir(parents=True, exist_ok=True)
        (target / "test_result.json").write_text(
            json.dumps(item, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        copied: list[str] = []
        for case_name in CASE_MAP.get(tid, []):
            source = FIX / case_name
            if not source.is_dir():
                continue
            destination = target / "fixture" / case_name
            copy_case(source, destination)
            copied.append(f"fixture/{case_name}")
        links = symlink_report(target)
        if links:
            (target / "SYMLINKS.txt").write_text("\n".join(links) + "\n", encoding="utf-8")
        readme = [
            f"# {tid} — {item['name']}",
            "",
            f"- 기대: {item['expected']}",
            f"- 실제: {item['actual']}",
            f"- 판정: **{item['result']}**",
            f"- 실패 상세: {item['detail'] or '없음'}",
            "",
            "## 보존 파일",
            "",
        ]
        readme.extend(f"- `{path}`" for path in copied) if copied else readme.append("- fixture 없음")
        if links:
            readme += ["", "## symlink", ""] + [f"- `{line}`" for line in links]
        (target / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")
        index.append(f"| {tid} | **{item['result']}** | `{target.name}/` |")

    safety = dict(suite["safety"])
    proc = subprocess.run(["ps", "-eo", "pid=,comm=,args="], text=True, capture_output=True)
    swift = []
    for line in proc.stdout.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 3:
            continue
        _pid, comm, args = parts
        first = args.split(maxsplit=1)[0] if args.strip() else ""
        if comm == "swift" or Path(first).name == "swift":
            swift.append(args)
    safety["swift_processes_live"] = swift
    safety["sandbox_prefix_ok"] = SB.resolve().is_relative_to(Path(os.environ.get("TMPDIR", "/tmp")).resolve())
    project_repo = Path(os.environ["T8_PROJECT_REPO"]) if os.environ.get("T8_PROJECT_REPO") else None
    safety["wsl_mount_absent"] = (
        not Path(os.environ["T8_WSL_HOME"]).exists() if os.environ.get("T8_WSL_HOME") else None
    )
    safety["real_registry_absent"] = (
        not (project_repo / "GPT" / "registry" / "RUN_REGISTRY.json").exists()
        if project_repo
        else None
    )
    safety["outside_tmp_absent"] = not any(Path(os.environ.get("TMPDIR", "/tmp")).glob("t8_outside*"))
    safety["checked_utc"] = utc_now()
    (EVIDENCE / "SAFETY.json").write_text(
        json.dumps(safety, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    index += ["", "## 안전성", ""]
    index += [f"- `{key}`: `{value}`" for key, value in safety.items()]
    (EVIDENCE / "INDEX.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    print(json.dumps({"evidence": str(EVIDENCE), "tests": len(suite["tests"]), "safety": safety}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
