#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
T4 STEP 1 preflight for the approved combined-HDF5 build (read-only).

Checks, without creating the output:
  * Git HEAD and dirty files of the local SWIFT tree
  * the conversion script identity (SHA-256) and Python environment
  * both T10 input HDF5 files: existence, SHA-256, Header, Units, fields,
    particle counts and MaterialID counts
  * the proposed RUN_DIR and deterministic fallback candidates
  * free disk space and parent-directory writability

The script never opens an HDF5 file in write mode, never creates a RUN_DIR,
never runs SWIFT, and writes only /tmp/t4_write_preflight.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone

import h5py
import numpy as np

TARGET_SHA = "594d18919ea0cae8e5809b5ea18517a693f4377b479c5901b16ec3e5a29306ae"
IMPACTOR_SHA = "cc6c255ecdedc26827d4e15fe2a264ed06891822f19ad0713894e1e6f7062080"
CONVERSION_SHA = "198db80fc6f4b55674b2e865d6b8d75881a4fa50d1282cf608d8f88b1b53f082"
TARGET_N = 101131
IMPACTOR_N = 17196
# T9 generated IC values; T10 settling should not change material labels.
# These are WARN-only expectations, not acceptance criteria.
TARGET_MATERIALS = {"400": 70792, "402": 30339}
IMPACTOR_MATERIALS = {"400": 17196}
DEFAULT_TARGET = (
    "/home/soulm/SWIFT-settling-build/examples/Planetary/"
    "settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5"
)
DEFAULT_IMPACTOR = (
    "/home/soulm/SWIFT-settling-build/examples/Planetary/"
    "settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5"
)
DEFAULT_RUN_DIR = "/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3"
DEFAULT_CONVERSION = "/tmp/t4_build_combined_ic.py"
OUTPUT_NAME = "t4_combined_r99.hdf5"


class Checks:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, status: str, label: str, detail: str) -> None:
        self.rows.append({"status": status, "label": label, "detail": detail})
        print(f"{status:4s} | {label} | {detail}")

    def ok(self, label: str, detail: str) -> None:
        self.add("PASS", label, detail)

    def warn(self, label: str, detail: str) -> None:
        self.add("WARN", label, detail)

    def fail(self, label: str, detail: str) -> None:
        self.add("FAIL", label, detail)

    def info(self, label: str, detail: str) -> None:
        self.add("INFO", label, detail)

    def counts(self) -> dict:
        out = {"PASS": 0, "FAIL": 0, "WARN": 0, "INFO": 0}
        for row in self.rows:
            out[row["status"]] += 1
        return out


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def scalar(value):
    return np.asarray(value).reshape(-1)[0]


def fmt_attr(value) -> str:
    a = np.asarray(value)
    if a.size == 1:
        v = scalar(a)
        if isinstance(v, (bytes, np.bytes_)):
            return v.decode("utf-8", "replace")
        return str(v)
    return np.array2string(a, precision=8, separator=", ")


def check_git(checks: Checks, path: str) -> dict:
    result = {"path": path, "exists": os.path.isdir(path)}
    if not os.path.isdir(path):
        checks.warn("git", f"{path} 없음")
        return result
    try:
        head = subprocess.run(
            ["git", "-C", path, "rev-parse", "HEAD"],
            check=True,
            text=True,
            capture_output=True,
        ).stdout.strip()
        short = subprocess.run(
            ["git", "-C", path, "rev-parse", "--short=10", "HEAD"],
            check=True,
            text=True,
            capture_output=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "-C", path, "status", "--short"],
            check=True,
            text=True,
            capture_output=True,
        ).stdout.splitlines()
        result.update({"head": head, "short": short, "dirty": status})
        if status:
            preview = "; ".join(status[:8])
            if len(status) > 8:
                preview += f"; ... (+{len(status) - 8})"
            checks.warn("git", f"{path} HEAD {short}, 변경 {len(status)}개: {preview}")
        else:
            checks.ok("git", f"{path} HEAD {short}, 작업 트리 clean")
    except Exception as exc:
        checks.warn("git", f"{path} Git 확인 실패: {type(exc).__name__}: {exc}")
        result["error"] = str(exc)
    return result


def check_python(checks: Checks) -> dict:
    checks.info("python", f"{sys.executable} ({sys.version.split()[0]})")
    versions = {}
    for name in ("numpy", "h5py", "woma"):
        try:
            mod = __import__(name)
            version = getattr(mod, "__version__", "unknown")
            versions[name] = version
            checks.ok("import", f"{name} {version}")
        except Exception as exc:
            checks.fail("import", f"{name} import 실패: {type(exc).__name__}: {exc}")
    if "woma" in versions and not hasattr(
        __import__("woma"), "impact_pos_vel_b_v_c_t"
    ):
        checks.fail("woma_api", "impact_pos_vel_b_v_c_t 없음")
    return versions


def check_conversion(checks: Checks, path: str) -> dict:
    if not os.path.isfile(path):
        checks.fail("conversion", f"없음: {path}")
        return {"path": path, "exists": False}
    digest = sha256(path)
    size = os.path.getsize(path)
    result = {"path": path, "exists": True, "sha256": digest, "size_bytes": size}
    if digest == CONVERSION_SHA:
        checks.ok("conversion", f"SHA-256 일치 ({digest[:16]}…, {size} bytes)")
    else:
        checks.fail("conversion", f"SHA-256 불일치: {digest}")
    return result


def inspect_input(checks: Checks, path: str, label: str, expected_sha: str, expected_n: int):
    result = {"path": path, "exists": False}
    if not os.path.isfile(path):
        checks.fail(label, f"입력 없음: {path}")
        return result
    digest = sha256(path)
    size = os.path.getsize(path)
    result.update({"exists": True, "sha256": digest, "size_bytes": size})
    if digest == expected_sha:
        checks.ok(label, f"SHA-256 일치, {size} bytes")
    else:
        checks.fail(label, f"SHA-256 불일치: {digest}")
    try:
        with h5py.File(path, "r") as f:
            if "PartType0" not in f:
                raise ValueError("PartType0 없음")
            if "Header" not in f:
                raise ValueError("Header 없음")
            if "Units" not in f:
                raise ValueError("Units 없음")
            n = int(f["PartType0"]["Coordinates"].shape[0])
            fields = list(f["PartType0"].keys())
            materials = f["PartType0"]["MaterialIDs"][...]
            unique, counts = np.unique(materials, return_counts=True)
            material_counts = {str(int(k)): int(v) for k, v in zip(unique, counts)}
            time = f["Header"].attrs.get("Time", None)
            box = f["Header"].attrs.get("BoxSize", None)
            npt = f["Header"].attrs.get("NumPart_Total", None)
            units = {k: float(scalar(v)) for k, v in f["Units"].attrs.items()}
            result.update(
                {
                    "n": n,
                    "fields": fields,
                    "material_counts": material_counts,
                    "time": None if time is None else fmt_attr(time),
                    "box_size": None if box is None else fmt_attr(box),
                    "num_part_total": None if npt is None else fmt_attr(npt),
                    "units": units,
                }
            )
            checks.info(
                label,
                f"N={n}, Time={fmt_attr(time) if time is not None else 'MISSING'}, "
                f"BoxSize={fmt_attr(box) if box is not None else 'MISSING'}",
            )
            checks.info(
                label,
                "MaterialID " + ", ".join(f"{k}:{v}" for k, v in material_counts.items()),
            )
            checks.info(label, "fields " + ", ".join(fields))
            if n == expected_n:
                checks.ok(label, f"입자 수 {n} 일치")
            else:
                checks.fail(label, f"입자 수 {n} != 기대 {expected_n}")
            required = {
                "Coordinates",
                "Velocities",
                "Masses",
                "SmoothingLengths",
                "InternalEnergies",
                "ParticleIDs",
                "MaterialIDs",
            }
            missing = sorted(required - set(fields))
            if missing:
                checks.fail(label, "필수 필드 누락: " + ", ".join(missing))
            else:
                checks.ok(label, "필수 필드 7종 존재")
            if "Entropies" in fields:
                checks.ok(label, "Entropies 존재")
            else:
                checks.warn(label, "Entropies 없음 (Flag_Entropy_ICs 확인 필요)")
            if label == "input target":
                expected_materials = TARGET_MATERIALS
            else:
                expected_materials = IMPACTOR_MATERIALS
            if material_counts == expected_materials:
                checks.ok(label, "MaterialID 분포 기대값 일치")
            else:
                checks.warn(
                    label,
                    f"MaterialID 분포가 기대값과 다름: {material_counts} vs {expected_materials}",
                )
    except Exception as exc:
        checks.fail(label, f"HDF5 읽기 실패: {type(exc).__name__}: {exc}")
    return result


def check_run_dir(checks: Checks, proposed: str) -> dict:
    parent = os.path.dirname(proposed)
    result = {"proposed": proposed, "parent": parent, "candidates": []}
    if not os.path.isdir(parent):
        checks.fail("run_dir", f"부모 디렉터리 없음: {parent}")
        return result
    if os.access(parent, os.W_OK):
        checks.ok("run_dir", f"부모 디렉터리 쓰기 가능: {parent}")
    else:
        checks.fail("run_dir", f"부모 디렉터리 쓰기 불가: {parent}")
    candidates = [proposed]
    stem = proposed.rstrip("/")
    parent_dir, base = os.path.split(stem)
    if base.endswith("Run3"):
        for i in range(4, 9):
            candidates.append(os.path.join(parent_dir, base[:-1] + str(i)))
    else:
        for i in range(1, 6):
            candidates.append(f"{stem}_v{i}")
    selected = None
    for candidate in candidates:
        exists = os.path.exists(candidate)
        entry_count = 0
        if exists and os.path.isdir(candidate):
            try:
                entry_count = len(os.listdir(candidate))
            except OSError:
                entry_count = -1
        result["candidates"].append(
            {"path": candidate, "exists": exists, "entry_count": entry_count}
        )
        if exists:
            checks.warn(
                "run_dir",
                f"이미 존재: {candidate} (항목 {entry_count}개) — 덮어쓰지 않음",
            )
        elif selected is None:
            selected = candidate
    result["selected"] = selected
    if selected:
        checks.ok("run_dir", f"새 RUN_DIR 선택 가능: {selected}")
        output = os.path.join(selected, OUTPUT_NAME)
        if os.path.exists(output):
            checks.fail("output", f"출력 파일이 이미 존재: {output}")
        else:
            checks.ok("output", f"출력 예정 경로 비어 있음: {output}")
        result["output"] = output
    else:
        checks.fail("run_dir", "사용 가능한 새 RUN_DIR 후보가 없음")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="T4 STEP 1 read-only preflight")
    parser.add_argument("--target", default=DEFAULT_TARGET)
    parser.add_argument("--impactor", default=DEFAULT_IMPACTOR)
    parser.add_argument("--conversion", default=DEFAULT_CONVERSION)
    parser.add_argument("--run-dir", default=DEFAULT_RUN_DIR)
    parser.add_argument("--json-out", default="/tmp/t4_write_preflight.json")
    args = parser.parse_args(argv)

    checks = Checks()
    print("==== T4 STEP 1 PREFLIGHT (READ-ONLY) ====")
    print(f"started_utc: {datetime.now(timezone.utc).isoformat()}")
    report = {
        "script": "t4_write_preflight.py",
        "script_version": "2026-12-02.1",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "target": args.target,
        "impactor": args.impactor,
        "conversion": args.conversion,
        "run_dir": args.run_dir,
    }
    report["git"] = {
        "swift": check_git(checks, "/home/soulm/SWIFT"),
        "settling": check_git(checks, "/home/soulm/SWIFT-settling-build"),
        "swift0": check_git(checks, "/home/soulm/SWIFT_0"),
    }
    report["python"] = check_python(checks)
    report["conversion_check"] = check_conversion(checks, args.conversion)
    report["inputs"] = {
        "target": inspect_input(
            checks, args.target, "input target", TARGET_SHA, TARGET_N
        ),
        "impactor": inspect_input(
            checks, args.impactor, "input impactor", IMPACTOR_SHA, IMPACTOR_N
        ),
    }
    report["run_dir_check"] = check_run_dir(checks, args.run_dir)
    try:
        usage = shutil.disk_usage(os.path.dirname(args.run_dir))
        report["disk"] = {
            "total_bytes": usage.total,
            "free_bytes": usage.free,
            "free_gib": round(usage.free / 1024**3, 2),
        }
        if usage.free > 1 * 1024**3:
            checks.ok("disk", f"여유 공간 {usage.free / 1024**3:.2f} GiB")
        else:
            checks.warn("disk", f"여유 공간 부족 가능: {usage.free / 1024**3:.2f} GiB")
    except Exception as exc:
        checks.warn("disk", f"확인 실패: {type(exc).__name__}: {exc}")

    # Re-hash inputs after all read-only inspection.  This proves the
    # preflight itself did not modify the T10 sources.
    after = {
        "target": sha256(args.target) if os.path.isfile(args.target) else None,
        "impactor": sha256(args.impactor) if os.path.isfile(args.impactor) else None,
    }
    before = {
        "target": report["inputs"]["target"].get("sha256"),
        "impactor": report["inputs"]["impactor"].get("sha256"),
    }
    report["inputs_sha_unchanged"] = {
        "target": before["target"] == after["target"],
        "impactor": before["impactor"] == after["impactor"],
        "after": after,
    }
    for key in ("target", "impactor"):
        if not report["inputs"][key].get("exists"):
            report["inputs_sha_unchanged"][key] = False
            checks.fail("input_sha", f"{key} 입력이 없어 불변성을 확인할 수 없음")
        elif report["inputs_sha_unchanged"][key]:
            checks.ok("input_sha", f"{key} 사전·사후 동일")
        else:
            checks.fail("input_sha", f"{key} 사전·사후 불일치")

    counts = checks.counts()
    report["checks"] = checks.rows
    report["counts"] = counts
    report["status"] = "PASS" if counts["FAIL"] == 0 else "FAIL"
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    with open(args.json_out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("==== SUMMARY ====")
    print(
        f"PASS={counts['PASS']} FAIL={counts['FAIL']} "
        f"WARN={counts['WARN']} INFO={counts['INFO']}"
    )
    print(f"json={args.json_out}")
    print(f"status={report['status']}")
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
