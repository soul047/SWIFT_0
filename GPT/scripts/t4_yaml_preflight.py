#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
T4 YAML preflight (READ-ONLY).

Purpose
-------
Before a T4 YAML is finalized, compare:
  * the T4 YAML draft (with <RUN_ID> rendered in memory only),
  * the official SWIFT DemoImpact YAML,
  * the actual combined T4 HDF5 (Header/Units/PartType0),
  * the EOS tables and the impact SWIFT binary/config,
  * the SWIFT source code paths that consume periodic, entropy and
    ProgenitorParticleIDs.

This script NEVER writes a YAML, never writes/edits an HDF5, and never runs
the SWIFT binary. The only file it writes is the JSON report requested with
--json-out.

Exit code:
  0 : no FAIL (WARN allowed)
  1 : one or more FAIL
  2 : script/usage error
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_VERSION = "2026-12-02.2"

EXPECTED_COMBINED_SHA = "af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28"
EXPECTED_COMBINED_SIZE = 5_586_659
EXPECTED_N = 118_327
EXPECTED_MASS_CODE = 6.07707027991637

# Official SWIFT YAMLs sometimes carry this derived value. SWIFT itself does
# not read it: hydro_properties.c computes it from SPH:resolution_eta and
# SPH:h_tolerance. Its absence from the T4 draft is therefore not a defect.
DERIVED_KEYS = {"SPH.delta_neighbours"}

KNOWN_EOS_SHA = {
    "ANEOS_forsterite_S19.txt": "81ca291e96262aea8f1006233a01764f96bac703d37533c65b27d7ed4013f1c7",
    "ANEOS_Fe85Si15_S20.txt": "db28af227d7f9f8be58dac5f55581122966a8a05ee7caee035a2a02c91cf44a4",
}

UNIT_PAIRS = [
    ("UnitMass_in_cgs", "Unit mass in cgs (U_M)"),
    ("UnitLength_in_cgs", "Unit length in cgs (U_L)"),
    ("UnitCurrent_in_cgs", "Unit current in cgs (U_I)"),
    ("UnitTemp_in_cgs", "Unit temperature in cgs (U_T)"),
]

# Keys whose draft value is intentionally different from the official demo.
# value = (status, reason)
EXPECTED_DIFFS = {
    "InitialConditions.file_name": ("INFO", "T4 combined IC filename"),
    "Snapshots.basename": ("INFO", "T4 output basename"),
    "TimeIntegration.time_end": ("WARN", "PROPOSAL: 24 h vs official 54000 s; not approved"),
    "Snapshots.delta_time": ("WARN", "PROPOSAL: hourly snapshots vs official 2000 s; not approved"),
    "Statistics.delta_time": ("WARN", "PROPOSAL: 600 s vs official 1000 s; not approved"),
    "Restarts.enable": ("WARN", "PROPOSAL: 1 vs official 0; not approved"),
}


class Report:
    def __init__(self) -> None:
        self.checks: list[dict[str, str]] = []

    def add(self, status: str, name: str, detail: str) -> None:
        self.checks.append({"status": status, "name": name, "detail": detail})
        print(f"{status:4s} | {name} | {detail}")

    def p(self, name: str, detail: str) -> None:
        self.add("PASS", name, detail)

    def f(self, name: str, detail: str) -> None:
        self.add("FAIL", name, detail)

    def w(self, name: str, detail: str) -> None:
        self.add("WARN", name, detail)

    def i(self, name: str, detail: str) -> None:
        self.add("INFO", name, detail)

    def counts(self) -> dict[str, int]:
        out = {"PASS": 0, "FAIL": 0, "WARN": 0, "INFO": 0}
        for c in self.checks:
            out[c["status"]] += 1
        return out


def strip_comment(line: str) -> str:
    """Strip a YAML comment outside quotes (SWIFT YAML values are simple)."""
    quote = None
    out = []
    for ch in line:
        if ch in ("'", '"'):
            if quote is None:
                quote = ch
            elif quote == ch:
                quote = None
        if ch == "#" and quote is None:
            break
        out.append(ch)
    return "".join(out)


def parse_scalar_yaml_text(text: str) -> tuple[dict[str, Any], list[str], list[str]]:
    """
    Parse the simple nested-key SWIFT YAML subset into a dict.

    Returns (tree, duplicate_keys, errors). It intentionally does not implement
    full YAML: all SWIFT parameter files in this project are scalar key/value
    blocks with indentation.
    """
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = []
    duplicates: list[str] = []
    errors: list[str] = []

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = strip_comment(raw).rstrip()
        if not line.strip():
            continue
        if line.strip() in ("---", "..."):
            continue
        leading = line[: len(line) - len(line.lstrip(" "))]
        if "\t" in leading:
            errors.append(f"line {lineno}: tab indentation")
            continue
        indent = len(leading)
        body = line.strip()
        key, sep, value = body.partition(":")
        if not sep or not key.strip():
            errors.append(f"line {lineno}: not a key:value line: {body!r}")
            continue
        key = key.strip()
        value = value.strip()

        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1] if stack else root

        if value == "":
            child: dict[str, Any] = {}
            if key in parent:
                duplicates.append(f"line {lineno}: duplicate key {key!r}")
            parent[key] = child
            stack.append((indent, child))
        else:
            if key in parent:
                duplicates.append(f"line {lineno}: duplicate key {key!r}")
            parent[key] = value

    return root, duplicates, errors


def parse_scalar_yaml(path: Path) -> tuple[dict[str, Any], list[str], list[str]]:
    return parse_scalar_yaml_text(path.read_text(encoding="utf-8", errors="strict"))


def flatten(tree: dict[str, Any], prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in tree.items():
        full = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(flatten(value, full))
        else:
            out[full] = str(value)
    return out


def get_path(tree: dict[str, Any], dotted: str, default: Any = None) -> Any:
    cur: Any = tree
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def as_float(value: Any) -> float | None:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def rel_close(a: float, b: float, tol: float = 1e-12) -> bool:
    if a == b:
        return True
    return abs(a - b) <= tol * max(abs(a), abs(b), 1.0)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def json_safe(value: Any) -> Any:
    import numpy as np

    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, np.ndarray):
        return json_safe(value.tolist())
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def read_hdf5(path: Path) -> dict[str, Any]:
    import h5py
    import numpy as np

    with h5py.File(path, "r") as f:
        header = json_safe(dict(f["Header"].attrs))
        units = json_safe(dict(f["Units"].attrs))
        fields = sorted(f["PartType0"].keys())
        pt = f["PartType0"]

        def arr(name: str) -> Any:
            return np.asarray(pt[name][...])

        coords = arr("Coordinates")
        pids = arr("ParticleIDs").reshape(-1)
        mids = arr("MaterialIDs").reshape(-1)
        prog = arr("ProgenitorParticleIDs").reshape(-1) if "ProgenitorParticleIDs" in pt else None
        masses = arr("Masses").reshape(-1)

        mid_unique, mid_counts = np.unique(mids, return_counts=True)
        pid_unique = np.unique(pids)
        prog_dups = 0 if prog is None else int(prog.size - np.unique(prog).size)

        return {
            "header": header,
            "units": units,
            "fields": fields,
            "n_particles": int(pids.size),
            "num_part_total": json_safe(header.get("NumPart_Total")),
            "flag_entropy_ics": int(np.asarray(header.get("Flag_Entropy_ICs", -1)).reshape(-1)[0]),
            "box_size": json_safe(header.get("BoxSize")),
            "time": float(np.asarray(header.get("Time", float("nan"))).reshape(-1)[0]),
            "coords_min": json_safe(coords.min(axis=0)),
            "coords_max": json_safe(coords.max(axis=0)),
            "total_mass": float(masses.sum(dtype=np.float64)),
            "material_counts": {str(int(k)): int(v) for k, v in zip(mid_unique, mid_counts)},
            "pid_unique": int(pid_unique.size),
            "pid_duplicates": int(pids.size - pid_unique.size),
            "progenitor_duplicates": prog_dups,
            "has_runtime_pars": "RuntimePars" in f,
            "has_entropies": "Entropies" in pt,
            "has_internal_energy": "InternalEnergy" in pt,
            "has_smoothing_length": "SmoothingLength" in pt,
            "has_density": "Density" in pt,
        }


def read_text_if_exists(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="T4 YAML preflight (READ-ONLY)")
    ap.add_argument("--official-yaml", default="/home/soulm/SWIFT/examples/Planetary/DemoImpact/demo_impact_n50.yml")
    ap.add_argument("--draft", required=True, help="T4_YAML_DRAFT.yml.txt")
    ap.add_argument("--combined", default="/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_combined_r99.hdf5")
    ap.add_argument("--run-dir", default=None, help="default: directory containing --combined")
    ap.add_argument("--run-id", default="r99")
    ap.add_argument("--proposed-yaml", default=None, help="default: RUN_DIR/t4_impact_<RUN_ID>.yml")
    ap.add_argument("--swift", default="/home/soulm/SWIFT/swift")
    ap.add_argument("--config", default="/home/soulm/SWIFT/config.h")
    ap.add_argument("--source-dir", default="/home/soulm/SWIFT")
    ap.add_argument("--json-out", default="/tmp/t4_yaml_preflight.json")
    ap.add_argument("--expected-combined-sha", default=EXPECTED_COMBINED_SHA)
    ap.add_argument("--expected-combined-size", type=int, default=EXPECTED_COMBINED_SIZE)
    args = ap.parse_args(argv)

    rep = Report()
    result: dict[str, Any] = {
        "script_version": SCRIPT_VERSION,
        "read_only": True,
        "yaml_written": False,
        "swift_run": False,
        "run_id": args.run_id,
        "args": vars(args),
        "checks": rep.checks,
    }

    draft_path = Path(args.draft)
    combined_path = Path(args.combined)
    run_dir = Path(args.run_dir) if args.run_dir else combined_path.parent
    proposed_yaml = Path(args.proposed_yaml) if args.proposed_yaml else run_dir / f"t4_impact_{args.run_id}.yml"
    source_dir = Path(args.source_dir)
    swift_path = Path(args.swift)
    config_path = Path(args.config)

    official_path = Path(args.official_yaml)
    if not official_path.is_file():
        alt = Path("/home/soulm/SWIFT/examples/Planetary/DemoImpactRun2/demo_impact_n50.yml")
        if alt.is_file():
            rep.w("official YAML", f"{official_path} 없음 → 대체 사용: {alt}")
            official_path = alt
        else:
            rep.f("official YAML", f"파일 없음: {official_path}")
    else:
        rep.p("official YAML", str(official_path))

    for label, path in [("draft YAML", draft_path), ("combined HDF5", combined_path)]:
        if path.is_file():
            rep.p(label, f"{path} ({path.stat().st_size} B)")
        else:
            rep.f(label, f"파일 없음: {path}")

    if not run_dir.is_dir():
        rep.f("run dir", f"디렉터리 없음: {run_dir}")
    else:
        rep.p("run dir", str(run_dir))

    # ------------------------------------------------------------------
    # YAML parsing and in-memory <RUN_ID> rendering
    # ------------------------------------------------------------------
    draft_text = read_text_if_exists(draft_path)
    rendered_text = draft_text.replace("<RUN_ID>", args.run_id)
    n_render = draft_text.count("<RUN_ID>")
    result["run_id_placeholder_count"] = n_render
    result["rendered_in_memory"] = True

    if n_render == 0:
        rep.w("draft placeholder", "<RUN_ID> 없음: 이미 확정된 파일일 수 있음")
    else:
        rep.p("draft placeholder", f"<RUN_ID> {n_render}개를 메모리에서 '{args.run_id}'로 치환")

    # Parse the rendered text directly in memory. No YAML file is written.
    draft_tree, draft_dups, draft_errors = parse_scalar_yaml_text(rendered_text)

    official_tree, official_dups, official_errors = parse_scalar_yaml(official_path)
    draft_flat = flatten(draft_tree)
    official_flat = flatten(official_tree)
    result["draft_flat"] = draft_flat
    result["official_flat"] = official_flat
    result["draft_duplicates"] = draft_dups
    result["draft_parse_errors"] = draft_errors
    result["official_duplicates"] = official_dups
    result["official_parse_errors"] = official_errors

    if draft_errors:
        rep.f("draft YAML parse", "; ".join(draft_errors[:5]))
    else:
        rep.p("draft YAML parse", f"{len(draft_flat)} scalar keys")
    if draft_dups:
        rep.f("draft duplicate keys", "; ".join(draft_dups[:5]))
    else:
        rep.p("draft duplicate keys", "없음")
    if official_errors:
        rep.w("official YAML parse", "; ".join(official_errors[:5]))
    else:
        rep.p("official YAML parse", f"{len(official_flat)} scalar keys")
    if official_dups:
        rep.w("official duplicate keys", "; ".join(official_dups[:5]))

    # Key set comparison
    missing = sorted(set(official_flat) - set(draft_flat))
    missing_required = [k for k in missing if k not in DERIVED_KEYS]
    missing_derived = [k for k in missing if k in DERIVED_KEYS]
    extra = sorted(set(draft_flat) - set(official_flat))
    if missing_required:
        rep.f("YAML missing keys", ", ".join(missing_required))
    else:
        rep.p("YAML missing keys", "없음")
    if missing_derived:
        rep.i(
            "YAML derived keys",
            ", ".join(missing_derived)
            + " — 공식 YAML에 있으나 SWIFT가 파생 계산하므로 T4 초안에 불필요",
        )
    expected_extra = {"Restarts.delta_hours", "Restarts.onexit"}
    unexpected_extra = [k for k in extra if k not in expected_extra]
    if unexpected_extra:
        rep.w("YAML extra keys", ", ".join(unexpected_extra))
    else:
        rep.p("YAML extra keys", ", ".join(extra) if extra else "없음")

    # Value differences
    diff_keys = sorted(set(draft_flat) & set(official_flat))
    changed = [(k, official_flat[k], draft_flat[k]) for k in diff_keys if official_flat[k] != draft_flat[k]]
    result["yaml_changes"] = [{"key": k, "official": o, "draft": d} for k, o, d in changed]
    for key, old, new in changed:
        status, reason = EXPECTED_DIFFS.get(key, ("FAIL", "unexpected change"))
        if status == "FAIL":
            rep.f(f"YAML change {key}", f"{old!r} → {new!r}: {reason}")
        elif status == "WARN":
            rep.w(f"YAML change {key}", f"{old!r} → {new!r}: {reason}")
        else:
            rep.i(f"YAML change {key}", f"{old!r} → {new!r}: {reason}")
    if not changed:
        rep.p("YAML changes", "공식 YAML과 차이 없음")

    # ------------------------------------------------------------------
    # Expected T4 values (rendered draft)
    # ------------------------------------------------------------------
    def check_eq(key: str, expected: Any, label: str | None = None, status: str = "FAIL") -> None:
        got = get_path(draft_tree, key)
        label = label or key
        if str(got) == str(expected):
            rep.p(label, f"{got}")
        else:
            (rep.f if status == "FAIL" else rep.w)(label, f"기대 {expected!r}, 실제 {got!r}")

    check_eq("InitialConditions.file_name", combined_path.name, "IC file_name ↔ combined filename")
    check_eq("InitialConditions.periodic", "0", "IC periodic=0")
    check_eq("Snapshots.subdir", "snapshots", "Snapshots.subdir")
    check_eq("Snapshots.basename", f"t4_impact_{args.run_id}", "Snapshots.basename")
    check_eq("Snapshots.time_first", "0", "Snapshots.time_first")
    check_eq("Snapshots.delta_time", "3600", "Snapshots.delta_time proposal")
    check_eq("TimeIntegration.time_begin", "0", "TimeIntegration.time_begin")
    check_eq("TimeIntegration.time_end", "86400", "TimeIntegration.time_end proposal")
    check_eq("TimeIntegration.dt_min", "0.000001", "TimeIntegration.dt_min")
    check_eq("TimeIntegration.dt_max", "1000", "TimeIntegration.dt_max")
    check_eq("Statistics.time_first", "0", "Statistics.time_first")
    check_eq("Statistics.delta_time", "600", "Statistics.delta_time proposal")
    check_eq("Restarts.enable", "1", "Restarts.enable proposal")
    check_eq("Restarts.delta_hours", "1.0", "Restarts.delta_hours proposal")
    check_eq("Restarts.onexit", "1", "Restarts.onexit proposal")

    # ------------------------------------------------------------------
    # HDF5 vs YAML
    # ------------------------------------------------------------------
    h5: dict[str, Any] | None = None
    if combined_path.is_file():
        try:
            h5 = read_hdf5(combined_path)
            result["hdf5"] = h5
            rep.p("HDF5 read", f"N={h5['n_particles']}, fields={len(h5['fields'])}")
        except Exception as exc:  # noqa: BLE001
            rep.f("HDF5 read", f"{type(exc).__name__}: {exc}")

    if h5 is not None:
        size = combined_path.stat().st_size
        digest = sha256_file(combined_path)
        result["combined_sha256"] = digest
        result["combined_size"] = size
        if size == args.expected_combined_size:
            rep.p("combined size", f"{size} B")
        else:
            rep.f("combined size", f"기대 {args.expected_combined_size}, 실제 {size}")
        if digest == args.expected_combined_sha:
            rep.p("combined SHA-256", digest)
        else:
            rep.f("combined SHA-256", f"기대 {args.expected_combined_sha}, 실제 {digest}")

        if h5["n_particles"] == EXPECTED_N:
            rep.p("HDF5 particle count", str(h5["n_particles"]))
        else:
            rep.f("HDF5 particle count", f"기대 {EXPECTED_N}, 실제 {h5['n_particles']}")

        npt = h5["num_part_total"]
        if isinstance(npt, list) and npt and int(npt[0]) == EXPECTED_N:
            rep.p("Header NumPart_Total", str(npt))
        else:
            rep.f("Header NumPart_Total", f"기대 [0]={EXPECTED_N}, 실제 {npt}")

        if rel_close(h5["total_mass"], EXPECTED_MASS_CODE, 1e-6):
            rep.p("HDF5 total mass", f"{h5['total_mass']:.15g} code")
        else:
            rep.w("HDF5 total mass", f"기대 {EXPECTED_MASS_CODE:.15g}, 실제 {h5['total_mass']:.15g}")

        if h5["flag_entropy_ics"] == 0:
            rep.p("Flag_Entropy_ICs=0", "InternalEnergy → entropy 변환 경로 사용")
        else:
            rep.f("Flag_Entropy_ICs", f"기대 0, 실제 {h5['flag_entropy_ics']}")

        for field in ["Coordinates", "Velocities", "Masses", "SmoothingLength", "InternalEnergy", "ParticleIDs", "MaterialIDs"]:
            if field in h5["fields"]:
                rep.p(f"HDF5 field {field}", "존재")
            else:
                rep.f(f"HDF5 field {field}", "없음")

        if h5["has_entropies"]:
            rep.i("HDF5 Entropies", "존재하지만 Planetary impact 리더는 사용하지 않음 (Flag=0)")
        else:
            rep.i("HDF5 Entropies", "없음 (현재 impact 빌드에서는 문제 없음)")

        if h5["pid_duplicates"] == 0:
            rep.p("ParticleID unique", f"{h5['pid_unique']} unique")
        else:
            rep.f("ParticleID unique", f"중복 {h5['pid_duplicates']}")

        if h5["material_counts"].get("400") and h5["material_counts"].get("402"):
            rep.p("MaterialID 400/402", str(h5["material_counts"]))
        else:
            rep.f("MaterialID 400/402", str(h5["material_counts"]))

        if h5["progenitor_duplicates"] == 0:
            rep.p("ProgenitorParticleIDs unique", "중복 0")
        else:
            rep.w("ProgenitorParticleIDs duplicate", f"{h5['progenitor_duplicates']}개 (원본 ID 보존 설계)")

        if h5["has_runtime_pars"]:
            rep.i("HDF5 RuntimePars", "존재")
        else:
            rep.i("HDF5 RuntimePars", "없음 (SWIFT는 YAML InitialConditions:periodic 사용)")

        # Units vs YAML
        for yaml_key, h5_key in UNIT_PAIRS:
            yv = as_float(get_path(draft_tree, f"InternalUnitSystem.{yaml_key}"))
            hv = as_float(h5["units"].get(h5_key))
            if yv is None or hv is None:
                rep.f(f"Units {yaml_key}", f"YAML={yv}, HDF5={hv}")
            elif rel_close(yv, hv):
                rep.p(f"Units {yaml_key}", f"{hv:g}")
            else:
                rep.f(f"Units {yaml_key}", f"YAML={yv:g}, HDF5={hv:g}")

        ul = as_float(get_path(draft_tree, "InternalUnitSystem.UnitLength_in_cgs"))
        uv = as_float(get_path(draft_tree, "InternalUnitSystem.UnitVelocity_in_cgs"))
        h5_ut = as_float(h5["units"].get("Unit time in cgs (U_t)"))
        if ul and uv is not None:
            # SWIFT YAML has no UnitTime key: U_t is derived as U_L / U_Velocity.
            derived_ut = ul / uv
            if h5_ut is not None and rel_close(derived_ut, h5_ut):
                rep.p("UnitTime consistency", f"U_L/U_Velocity={derived_ut:g} == HDF5 U_t")
            else:
                rep.f("UnitTime consistency", f"U_L/U_Velocity={derived_ut:g}, HDF5 U_t={h5_ut}")
            if h5_ut is not None and rel_close(uv, ul / h5_ut):
                rep.p("UnitVelocity consistency", f"U_L/U_t={ul / h5_ut:g}")
            else:
                rep.f("UnitVelocity consistency", f"U_L/U_t={ul / h5_ut if h5_ut else None}, YAML={uv:g}")

        # Box and coordinates
        box = h5["box_size"]
        if isinstance(box, list) and len(box) == 3 and all(abs(float(b) - 63.71) < 1e-9 for b in box):
            rep.p("HDF5 BoxSize", str(box))
        else:
            rep.w("HDF5 BoxSize", str(box))
        cmin = h5["coords_min"]
        cmax = h5["coords_max"]
        if isinstance(box, list) and isinstance(cmin, list) and isinstance(cmax, list):
            inside = all(float(cmin[i]) >= 0.0 and float(cmax[i]) <= float(box[i]) for i in range(3))
            if inside:
                rep.p("HDF5 coordinate range", f"min={cmin}, max={cmax}")
            else:
                rep.f("HDF5 coordinate range", f"min={cmin}, max={cmax}, box={box}")

    # ------------------------------------------------------------------
    # EOS paths relative to the run directory
    # ------------------------------------------------------------------
    for key in ["EoS.planetary_ANEOS_forsterite_table_file", "EoS.planetary_ANEOS_Fe85Si15_table_file"]:
        rel = get_path(draft_tree, key)
        if not rel:
            rep.f(f"EOS {key}", "YAML 값 없음")
            continue
        p = (run_dir / str(rel)).resolve()
        if not p.is_file():
            rep.f(f"EOS {key}", f"파일 없음: {p}")
            continue
        size = p.stat().st_size
        digest = sha256_file(p)
        expected = KNOWN_EOS_SHA.get(p.name)
        if expected and digest == expected:
            rep.p(f"EOS {p.name}", f"{size} B, SHA-256 일치")
        elif expected:
            rep.f(f"EOS {p.name}", f"SHA-256 불일치: {digest}")
        else:
            rep.w(f"EOS {p.name}", f"{size} B, 알려진 SHA 없음: {digest}")
        head = read_text_if_exists(p)[:400]
        if "version_date" in head or "Version" in head:
            rep.i(f"EOS {p.name} header", "version/header 토큰 확인")
        else:
            rep.w(f"EOS {p.name} header", "version 토큰 미확인")

    # ------------------------------------------------------------------
    # Binary and config
    # ------------------------------------------------------------------
    if swift_path.is_file() and os.access(swift_path, os.X_OK):
        rep.p("swift binary", f"{swift_path} ({swift_path.stat().st_size} B, executable)")
        result["swift_sha256"] = sha256_file(swift_path)
    else:
        rep.f("swift binary", f"없거나 실행 권한 없음: {swift_path}")

    config_text = read_text_if_exists(config_path)
    if not config_text:
        rep.w("config.h", f"읽을 수 없음: {config_path}")
    else:
        if re.search(r"^\s*#define\s+EOS_PLANETARY\s+1\s*$", config_text, re.M):
            rep.p("config EOS_PLANETARY", "1")
        else:
            rep.f("config EOS_PLANETARY", "1 정의 없음")
        if re.search(r"^\s*#define\s+PLANETARY_FIXED_ENTROPY\s+1\s*$", config_text, re.M):
            rep.f("config PLANETARY_FIXED_ENTROPY", "정의됨: impact 빌드에 부적절")
        else:
            rep.p("config PLANETARY_FIXED_ENTROPY", "미정의 (impact 빌드 정상)")

    # ------------------------------------------------------------------
    # SWIFT source checks for residual WARNs
    # ------------------------------------------------------------------
    swift_c = read_text_if_exists(source_dir / "swift.c")
    if 'parser_get_param_int(params, "InitialConditions:periodic")' in swift_c:
        rep.p("source InitialConditions:periodic", "swift.c에서 YAML 값을 직접 읽음")
    else:
        rep.w("source InitialConditions:periodic", "패턴 미확인")

    hydro_io = read_text_if_exists(source_dir / "src/hydro/Planetary/hydro_io.h")
    if 'io_make_input_field("InternalEnergy"' in hydro_io and 'io_make_input_field("Entropies"' in hydro_io:
        if "#ifdef PLANETARY_FIXED_ENTROPY" in hydro_io and "#else" in hydro_io:
            rep.p("source Planetary hydro fields", "InternalEnergy 필수, Entropies는 FIXED_ENTROPY에서만 필수")
        else:
            rep.w("source Planetary hydro fields", "필드 블록 구조 미확인")
    else:
        rep.w("source Planetary hydro fields", "필드 선언 패턴 미확인")

    engine_c = read_text_if_exists(source_dir / "src/engine.c")
    if "if (!flag_entropy_ICs)" in engine_c and "space_convert_quantities" in engine_c:
        rep.p("source entropy conversion", "Flag_Entropy_ICs=0 → space_convert_quantities")
    else:
        rep.w("source entropy conversion", "변환 경로 패턴 미확인")

    splitting_h = read_text_if_exists(source_dir / "src/particle_splitting.h")
    if 'io_make_input_field("ProgenitorParticleIDs"' not in splitting_h and 'io_make_output_field' in splitting_h:
        rep.p("source ProgenitorParticleIDs", "출력 전용, 입력 고유성 요구 없음")
    else:
        rep.w("source ProgenitorParticleIDs", "입력/출력 사용 패턴 확인 필요")

    # ------------------------------------------------------------------
    # Output-path safety
    # ------------------------------------------------------------------
    snapshots = run_dir / "snapshots"
    stats = run_dir / "statistics.txt"
    restart = run_dir / "restart"
    if snapshots.exists():
        entries = list(snapshots.iterdir())
        if entries:
            rep.f("snapshots dir empty", f"기존 항목 {len(entries)}개: {snapshots}")
        else:
            rep.w("snapshots dir", f"빈 디렉터리 존재: {snapshots}")
    else:
        rep.p("snapshots dir", "없음 (새 실행에서 생성 예정)")
    if stats.exists():
        rep.f("statistics.txt absent", f"이미 존재: {stats}")
    else:
        rep.p("statistics.txt absent", "없음")
    if restart.exists():
        rep.f("restart dir absent", f"이미 존재: {restart}")
    else:
        rep.p("restart dir absent", "없음")
    if proposed_yaml.exists():
        rep.f("proposed YAML absent", f"이미 존재: {proposed_yaml}")
    else:
        rep.p("proposed YAML absent", f"아직 없음: {proposed_yaml}")

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    counts = rep.counts()
    status = "PASS" if counts["FAIL"] == 0 else "FAIL"
    result["counts"] = counts
    result["status"] = status
    result["proposed_yaml"] = str(proposed_yaml)
    result["official_yaml"] = str(official_path)
    result["draft_yaml"] = str(draft_path)
    result["combined_hdf5"] = str(combined_path)
    result["run_dir"] = str(run_dir)

    print("\n==== SUMMARY ====")
    print(f"PASS={counts['PASS']} FAIL={counts['FAIL']} WARN={counts['WARN']} INFO={counts['INFO']}")
    print(f"STATUS={status}")
    print(f"proposed_yaml={proposed_yaml} (written=False)")
    print(f"json={args.json_out}")

    try:
        Path(args.json_out).write_text(json.dumps(json_safe(result), indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        print(f"JSON written: {args.json_out}")
    except OSError as exc:
        print(f"WARN: JSON write failed: {exc}", file=sys.stderr)

    return 0 if counts["FAIL"] == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001
        print(f"FATAL: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(2)
