#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
T4 STEP 4 independent validation of the combined HDF5 (read-only).

This script deliberately does not import t4_build_combined_ic.py.  It reads
the two T10 inputs and the new combined file and checks conservation,
identifiers, fields, Header/Units, BoxSize, COM/momentum, input immutability,
and the ProgenitorParticleIDs caveat.

Exit codes: 0 = no FAIL (WARN allowed), 2 = FAIL.
Writes only /tmp/t4_validation_report.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import h5py
import numpy as np

TARGET_SHA = "594d18919ea0cae8e5809b5ea18517a693f4377b479c5901b16ec3e5a29306ae"
IMPACTOR_SHA = "cc6c255ecdedc26827d4e15fe2a264ed06891822f19ad0713894e1e6f7062080"
TARGET_N = 101131
IMPACTOR_N = 17196
N_TOTAL = TARGET_N + IMPACTOR_N
TARGET_MATERIALS = {"400": 70792, "402": 30339}
IMPACTOR_MATERIALS = {"400": 12051, "402": 5145}
COMBINED_MATERIALS = {"400": 82843, "402": 35484}
UNITS = (
    "Unit length in cgs (U_L)",
    "Unit mass in cgs (U_M)",
    "Unit time in cgs (U_t)",
    "Unit current in cgs (U_I)",
    "Unit temperature in cgs (U_T)",
)
RENAME = {
    "SmoothingLengths": "SmoothingLength",
    "InternalEnergies": "InternalEnergy",
    "Densities": "Density",
}
REQUIRED = (
    "Coordinates",
    "Velocities",
    "Masses",
    "SmoothingLength",
    "InternalEnergy",
    "ParticleIDs",
    "MaterialIDs",
)
OPTIONAL = ("Density", "Entropies")
G_SI = 6.67430e-11


class ValidationError(Exception):
    pass


class Checks:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, status: str, label: str, detail: str) -> None:
        self.rows.append({"status": status, "label": label, "detail": str(detail)})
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


def fmt_vec(v) -> str:
    return "[" + ", ".join(f"{float(x):.9e}" for x in np.asarray(v).reshape(-1)) + "]"


def read_h5(path: str, label: str) -> dict:
    if not os.path.isfile(path):
        raise ValidationError(f"{label}: file not found: {path}")
    with h5py.File(path, "r") as f:
        if "Header" not in f:
            raise ValidationError(f"{label}: /Header missing")
        if "Units" not in f:
            raise ValidationError(f"{label}: /Units missing")
        if "PartType0" not in f:
            raise ValidationError(f"{label}: /PartType0 missing")
        header = {k: f["Header"].attrs[k] for k in f["Header"].attrs}
        units = {k: float(scalar(f["Units"].attrs[k])) for k in f["Units"].attrs}
        raw = {k: f["PartType0"][k][...] for k in f["PartType0"]}
        runtime = (
            {k: f["RuntimePars"].attrs[k] for k in f["RuntimePars"].attrs}
            if "RuntimePars" in f
            else {}
        )
    fields = {}
    for name, arr in raw.items():
        fields[RENAME.get(name, name)] = np.asarray(arr)
    n = int(fields["Coordinates"].shape[0]) if "Coordinates" in fields else -1
    if n <= 0:
        raise ValidationError(f"{label}: Coordinates missing or empty")
    return {
        "path": path,
        "label": label,
        "header": header,
        "units": units,
        "runtime": runtime,
        "raw_names": sorted(raw),
        "fields": fields,
        "n": n,
        "size": os.path.getsize(path),
    }


def mass_stats(x: np.ndarray, v: np.ndarray, m: np.ndarray) -> dict:
    x = np.asarray(x, dtype=np.float64)
    v = np.asarray(v, dtype=np.float64)
    m = np.asarray(m, dtype=np.float64)
    mt = float(m.sum())
    com = np.einsum("ij,i->j", x, m) / mt
    vcom = np.einsum("ij,i->j", v, m) / mt
    dv = v - vcom
    ke_int = float(0.5 * np.sum(m * np.sum(dv * dv, axis=1)))
    vrms = float(np.sqrt(np.mean(np.sum(dv * dv, axis=1))))
    return {
        "n": int(len(m)),
        "mass_code": mt,
        "com_code": com,
        "vcom_code": vcom,
        "ke_internal_code": ke_int,
        "v_internal_rms_code": vrms,
    }


def material_counts(arr: np.ndarray) -> dict:
    unique, counts = np.unique(arr, return_counts=True)
    return {str(int(k)): int(v) for k, v in zip(unique, counts)}


def body_slices(n_t: int, n_i: int):
    return {
        "target": slice(0, n_t),
        "impactor": slice(n_t, n_t + n_i),
    }


def max_abs_diff(a, b) -> float:
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if a.shape != b.shape:
        return float("inf")
    return float(np.max(np.abs(a - b))) if a.size else 0.0


def json_safe(value):
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, np.ndarray):
        return json_safe(value.tolist())
    if isinstance(value, np.generic):
        return value.item()
    return value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="T4 STEP 4 independent validation")
    parser.add_argument("--target", required=True)
    parser.add_argument("--impactor", required=True)
    parser.add_argument("--combined", required=True)
    parser.add_argument("--expected-target-sha", default=TARGET_SHA)
    parser.add_argument("--expected-impactor-sha", default=IMPACTOR_SHA)
    parser.add_argument("--json-out", default="/tmp/t4_validation_report.json")
    args = parser.parse_args(argv)

    checks = Checks()
    print("==== T4 STEP 4 INDEPENDENT VALIDATION (READ-ONLY) ====")
    print(f"started_utc: {datetime.now(timezone.utc).isoformat()}")
    print(f"target:   {args.target}")
    print(f"impactor: {args.impactor}")
    print(f"combined: {args.combined}")

    report = {
        "script": "t4_validate_combined.py",
        "script_version": "2026-12-02.1",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "paths": {
            "target": args.target,
            "impactor": args.impactor,
            "combined": args.combined,
        },
    }

    before = {
        "target": sha256(args.target) if os.path.isfile(args.target) else None,
        "impactor": sha256(args.impactor) if os.path.isfile(args.impactor) else None,
    }
    report["input_sha_before"] = before
    for key, expected in (
        ("target", args.expected_target_sha),
        ("impactor", args.expected_impactor_sha),
    ):
        if before[key] is None:
            checks.fail("10 input SHA", f"{key}: 파일 없음")
        elif before[key] == expected:
            checks.ok("10 input SHA", f"{key} 기대값 일치: {before[key]}")
        else:
            checks.fail("10 input SHA", f"{key} 불일치: {before[key]} != {expected}")

    try:
        target = read_h5(args.target, "target")
        impactor = read_h5(args.impactor, "impactor")
        combined = read_h5(args.combined, "combined")
    except ValidationError as exc:
        checks.fail("read", str(exc))
        report["checks"] = checks.rows
        report["counts"] = checks.counts()
        report["status"] = "FAIL"
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"SUMMARY PASS={report['counts']['PASS']} FAIL={report['counts']['FAIL']} WARN={report['counts']['WARN']}")
        return 2

    n_t, n_i, n_o = target["n"], impactor["n"], combined["n"]
    report["particle_counts"] = {"target": n_t, "impactor": n_i, "combined": n_o}
    report["output"] = {
        "path": os.path.abspath(args.combined),
        "size_bytes": combined["size"],
        "sha256": sha256(args.combined),
    }
    checks.info("output", f"{combined['size']} bytes, SHA-256 {report['output']['sha256']}")

    # Fail early and cleanly if a required dataset is absent.  Dependent
    # conservation checks cannot run without these arrays.
    missing_required_early = [k for k in REQUIRED if k not in combined["fields"]]
    if missing_required_early:
        checks.fail("5 required fields", "missing: " + ", ".join(missing_required_early))
        report["checks"] = checks.rows
        report["counts"] = checks.counts()
        report["status"] = "FAIL"
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        report = json_safe(report)
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print("==== SUMMARY ====")
        print(f"PASS={report['counts']['PASS']} FAIL={report['counts']['FAIL']} WARN={report['counts']['WARN']} INFO={report['counts']['INFO']}")
        print("status=FAIL")
        print(f"json={args.json_out}")
        return 2

    # 1. Particle-count conservation and Header counts.
    if n_o == n_t + n_i:
        checks.ok("1 particle count", f"{n_t} + {n_i} = {n_o}")
        if n_t == TARGET_N and n_i == IMPACTOR_N:
            checks.ok("1 T10 particle count", f"target={TARGET_N}, impactor={IMPACTOR_N}")
        else:
            checks.warn(
                "1 T10 particle count",
                f"target={n_t}, impactor={n_i} (T10 expected {TARGET_N}/{IMPACTOR_N})",
            )
    else:
        checks.fail("1 particle count", f"{n_t} + {n_i} != {n_o}")
    npt = np.asarray(combined["header"].get("NumPart_Total", [])).reshape(-1)
    nph = np.asarray(combined["header"].get("NumPart_Total_HighWord", [])).reshape(-1)
    ntf = np.asarray(combined["header"].get("NumPart_ThisFile", [])).reshape(-1)
    if npt.size >= 1 and int(npt[0]) == n_o and np.all(npt[1:] == 0):
        checks.ok("1 Header NumPart_Total", f"[{int(npt[0])}, 0, ...]")
    else:
        checks.fail("1 Header NumPart_Total", fmt_vec(npt))
    if nph.size >= 1 and int(nph[0]) == 0 and np.all(nph[1:] == 0):
        checks.ok("1 Header NumPart_Total_HighWord", "all zero")
    else:
        checks.fail("1 Header NumPart_Total_HighWord", fmt_vec(nph))
    if ntf.size >= 1 and int(ntf[0]) == n_o and np.all(ntf[1:] == 0):
        checks.ok("1 Header NumPart_ThisFile", f"[{int(ntf[0])}, 0, ...]")
    else:
        checks.fail("1 Header NumPart_ThisFile", fmt_vec(ntf))

    # 2. Mass conservation, including exact per-body arrays.
    m_o = combined["fields"]["Masses"].astype(np.float64)
    m_t = target["fields"]["Masses"].astype(np.float64)
    m_i = impactor["fields"]["Masses"].astype(np.float64)
    mass_o = float(m_o.sum())
    mass_in = float(m_t.sum() + m_i.sum())
    rel_mass = abs(mass_o - mass_in) / max(abs(mass_in), 1e-300)
    if rel_mass <= 1e-9:
        checks.ok("2 total mass", f"{mass_o:.15e} code, rel_diff={rel_mass:.3e}")
    else:
        checks.fail("2 total mass", f"{mass_o:.15e} vs {mass_in:.15e}, rel_diff={rel_mass:.3e}")
    for label, sl, arr in (
        ("target", slice(0, n_t), m_t),
        ("impactor", slice(n_t, n_o), m_i),
    ):
        if np.array_equal(m_o[sl], arr):
            checks.ok(f"2 {label} masses", "입력 배열과 정확히 일치")
        else:
            checks.fail(
                f"2 {label} masses",
                f"max_abs_diff={max_abs_diff(m_o[sl], arr):.3e}",
            )

    # 3. Global ParticleID uniqueness and deterministic range.
    pid = combined["fields"]["ParticleIDs"]
    pid_t = target["fields"]["ParticleIDs"]
    pid_i = impactor["fields"]["ParticleIDs"]
    unique, counts = np.unique(pid, return_counts=True)
    if len(unique) == n_o and int(counts.max()) == 1:
        checks.ok("3 global ParticleIDs", f"unique={len(unique)}, duplicates=0")
    else:
        dup = int(n_o - len(unique))
        checks.fail("3 global ParticleIDs", f"unique={len(unique)}, duplicates={dup}")
    if np.array_equal(pid[:n_t], pid_t):
        checks.ok("3 target IDs preserved", f"{int(pid_t.min())}..{int(pid_t.max())}")
    else:
        checks.fail("3 target IDs preserved", "target ID 배열이 원본과 다름")
    start = int(pid_t.max()) + 1
    expected_i = np.arange(start, start + n_i, dtype=np.uint64)
    if np.array_equal(pid[n_t:n_o], expected_i):
        checks.ok("3 impactor IDs deterministic", f"{start}..{start + n_i - 1}")
    else:
        checks.fail(
            "3 impactor IDs deterministic",
            f"expected {start}..{start + n_i - 1}, got {int(pid[n_t])}..{int(pid[-1])}",
        )
    if len(np.intersect1d(pid_t, pid_i, assume_unique=True)) == 0:
        checks.ok("3 pre-existing ID overlap", "원본 target/impactor ID 교집합 0")
    else:
        checks.info("3 pre-existing ID overlap", "원본 ID 교집합 존재; 재부여로 해소됨")
    report["particle_id"] = {
        "combined_min": int(pid.min()),
        "combined_max": int(pid.max()),
        "unique": int(len(unique)),
        "duplicates": int(n_o - len(unique)),
        "target_min": int(pid_t.min()),
        "target_max": int(pid_t.max()),
        "impactor_new_min": int(start),
        "impactor_new_max": int(start + n_i - 1),
    }

    # 4. MaterialID conservation.
    mat = combined["fields"]["MaterialIDs"]
    mat_t = target["fields"]["MaterialIDs"]
    mat_i = impactor["fields"]["MaterialIDs"]
    counts_o = material_counts(mat)
    counts_in = material_counts(np.concatenate([mat_t, mat_i]))
    if counts_o == counts_in:
        checks.ok("4 MaterialID counts", str(counts_o))
        if counts_o == COMBINED_MATERIALS:
            checks.ok("4 T10 MaterialID counts", str(COMBINED_MATERIALS))
        else:
            checks.warn(
                "4 T10 MaterialID counts",
                f"{counts_o} (T10 expected {COMBINED_MATERIALS})",
            )
    else:
        checks.fail("4 MaterialID counts", f"output={counts_o} input={counts_in}")
    if np.array_equal(mat, np.concatenate([mat_t, mat_i])):
        checks.ok("4 MaterialID arrays", "입력 순서·값 정확히 보존")
    else:
        checks.fail("4 MaterialID arrays", "입력과 불일치")
    if set(counts_o).issubset({"400", "402"}):
        checks.ok("4 MaterialID set", "400/402 only")
    else:
        checks.warn("4 MaterialID set", f"예상 밖 ID: {sorted(set(counts_o) - {'400', '402'})}")
    report["material_id_counts"] = counts_o

    # 5. Required SWIFT input datasets and shapes.
    missing_required = [k for k in REQUIRED if k not in combined["fields"]]
    if not missing_required:
        checks.ok("5 required fields", ", ".join(REQUIRED))
    else:
        checks.fail("5 required fields", "missing: " + ", ".join(missing_required))
    for name in REQUIRED:
        if name not in combined["fields"]:
            continue
        arr = combined["fields"][name]
        if arr.ndim == 0 or arr.shape[0] != n_o:
            checks.fail(f"5 shape {name}", str(arr.shape))
        elif name in ("Coordinates", "Velocities") and arr.shape[1:] != (3,):
            checks.fail(f"5 shape {name}", str(arr.shape))
        else:
            checks.ok(f"5 shape {name}", str(arr.shape))
        if np.issubdtype(arr.dtype, np.floating) and not np.all(np.isfinite(arr)):
            checks.fail(f"5 finite {name}", "NaN/Inf 존재")
    for name in OPTIONAL:
        if name in combined["fields"]:
            checks.ok(f"5 optional {name}", "존재")
        else:
            checks.warn(f"5 optional {name}", "없음")

    # 6. Extra datasets preserved.
    expected_names = set()
    for body in (target, impactor):
        expected_names |= {RENAME.get(k, k) for k in body["raw_names"]}
    actual_names = set(combined["raw_names"])
    missing = sorted(expected_names - actual_names)
    unexpected = sorted(actual_names - expected_names)
    if not missing and not unexpected:
        checks.ok("6 extra datasets", f"{len(actual_names)}개, 입력 합집합과 정확히 일치")
    else:
        checks.fail("6 extra datasets", f"missing={missing}, unexpected={unexpected}")
    report["fields"] = {
        "output": sorted(actual_names),
        "expected": sorted(expected_names),
        "missing": missing,
        "unexpected": unexpected,
    }

    # 7. Header and Units.
    units = combined["units"]
    if units == target["units"] == impactor["units"]:
        checks.ok("7 Units", "target/impactor/combined 동일")
    else:
        checks.fail("7 Units", "입력과 불일치")
    box = np.asarray(combined["header"].get("BoxSize", [])).reshape(-1).astype(float)
    if box.size >= 1 and np.all(np.isfinite(box)) and np.all(box > 0):
        checks.ok("7 BoxSize positive", fmt_vec(box))
    else:
        checks.fail("7 BoxSize positive", fmt_vec(box))
    if box.size == 3 and np.allclose(box, box[0], rtol=0, atol=1e-12):
        checks.ok("7 BoxSize cubic", fmt_vec(box))
    else:
        checks.warn("7 BoxSize cubic", fmt_vec(box))
    t_out = float(scalar(combined["header"].get("Time", -1)))
    if abs(t_out) <= 1e-12:
        checks.ok("7 Header Time", f"{t_out:.6e} (initial condition)")
    else:
        checks.fail("7 Header Time", f"{t_out:.6e} (expected 0)")
    flag_o = int(scalar(combined["header"].get("Flag_Entropy_ICs", -1)))
    flag_t = int(scalar(target["header"].get("Flag_Entropy_ICs", -2)))
    if flag_o == flag_t:
        checks.ok("7 Flag_Entropy_ICs", f"{flag_o} (target와 동일)")
    else:
        checks.fail("7 Flag_Entropy_ICs", f"output={flag_o}, target={flag_t}")
    mt = np.asarray(combined["header"].get("MassTable", [])).reshape(-1)
    if mt.size and abs(float(mt[0])) <= 1e-15:
        checks.ok("7 MassTable[0]", "0")
    else:
        checks.warn("7 MassTable[0]", fmt_vec(mt))
    nfs = int(scalar(combined["header"].get("NumFilesPerSnapshot", -1)))
    if nfs == 1:
        checks.ok("7 NumFilesPerSnapshot", "1")
    else:
        checks.fail("7 NumFilesPerSnapshot", str(nfs))
    periodic = combined["runtime"].get("PeriodicBoundariesOn", None)
    if periodic is not None and int(scalar(periodic)) == 0:
        checks.ok("7 periodic", "0")
    elif periodic is None:
        checks.warn("7 periodic", "RuntimePars/PeriodicBoundariesOn 없음")
    else:
        checks.fail("7 periodic", str(scalar(periodic)))

    # 8. BoxSize / coordinate bounds and COM at box centre.
    x = combined["fields"]["Coordinates"].astype(np.float64)
    finite = bool(np.all(np.isfinite(x)))
    xmin, xmax = float(x.min()), float(x.max())
    tol = 1e-9 * max(1.0, float(box[0]) if box.size else 1.0)
    inside = xmin >= -tol and xmax <= float(box[0]) + tol
    if finite and inside:
        checks.ok("8 coordinate bounds", f"[{xmin:.9e}, {xmax:.9e}] inside [0, {box[0]:.9e}]")
    else:
        checks.fail("8 coordinate bounds", f"finite={finite}, min={xmin:.9e}, max={xmax:.9e}, box={box[0]:.9e}")
    stats_o = mass_stats(x, combined["fields"]["Velocities"], combined["fields"]["Masses"])
    com_rel = stats_o["com_code"] - float(box[0]) / 2.0
    com_norm = float(np.linalg.norm(com_rel))
    if com_norm <= 1e-9 * max(1.0, float(box[0])):
        checks.ok("9 COM at box centre", f"|COM-centre|={com_norm:.3e}")
    else:
        checks.fail("9 COM at box centre", f"|COM-centre|={com_norm:.3e}")

    # 9. Momentum and internal kinetic energy.
    sl = body_slices(n_t, n_i)
    p_code = stats_o["mass_code"] * stats_o["vcom_code"]
    v_scale = max(stats_o["v_internal_rms_code"], 1e-30)
    p_tol = 100.0 * np.finfo(np.float32).eps * max(1.0, stats_o["mass_code"] * v_scale)
    p_norm = float(np.linalg.norm(p_code))
    if p_norm <= p_tol:
        checks.ok("9 total momentum", f"|p|={p_norm:.6e} code (tol={p_tol:.3e})")
    else:
        checks.fail("9 total momentum", f"|p|={p_norm:.6e} code > tol={p_tol:.3e}")
    # Internal KE must be compared per body.  The global COM internal KE would
    # include the designed relative motion between target and impactor and is
    # therefore not a conservation check.
    ke_t_out = mass_stats(
        x[sl["target"]],
        combined["fields"]["Velocities"][sl["target"]],
        combined["fields"]["Masses"][sl["target"]],
    )["ke_internal_code"]
    ke_i_out = mass_stats(
        x[sl["impactor"]],
        combined["fields"]["Velocities"][sl["impactor"]],
        combined["fields"]["Masses"][sl["impactor"]],
    )["ke_internal_code"]
    ke_out = ke_t_out + ke_i_out
    ke_t = mass_stats(target["fields"]["Coordinates"], target["fields"]["Velocities"], target["fields"]["Masses"])["ke_internal_code"]
    ke_i = mass_stats(impactor["fields"]["Coordinates"], impactor["fields"]["Velocities"], impactor["fields"]["Masses"])["ke_internal_code"]
    ke_in = ke_t + ke_i
    rel_ke = abs(ke_out - ke_in) / max(abs(ke_in), 1e-300)
    if rel_ke <= 1e-5:
        checks.ok("9 internal KE", f"output={ke_out:.9e}, input={ke_in:.9e}, rel={rel_ke:.3e}")
    else:
        checks.fail("9 internal KE", f"output={ke_out:.9e}, input={ke_in:.9e}, rel={rel_ke:.3e}")
    report["mass_com_momentum"] = {
        "mass_code": stats_o["mass_code"],
        "com_code": stats_o["com_code"].tolist(),
        "com_relative_to_box_centre": com_rel.tolist(),
        "momentum_code": p_code.tolist(),
        "momentum_norm_code": p_norm,
        "momentum_tolerance_code": p_tol,
        "ke_internal_output_code": ke_out,
        "ke_internal_input_code": ke_in,
        "ke_internal_rel_diff": rel_ke,
        "ke_internal_target_output_code": ke_t_out,
        "ke_internal_impactor_output_code": ke_i_out,
    }

    # 10. Input immutability after all reads, and output identity.
    after = {
        "target": sha256(args.target),
        "impactor": sha256(args.impactor),
    }
    report["input_sha_after"] = after
    for key in ("target", "impactor"):
        if before[key] == after[key]:
            checks.ok("10 input SHA unchanged", f"{key}: {after[key]}")
        else:
            checks.fail("10 input SHA unchanged", f"{key}: {before[key]} -> {after[key]}")

    # ProgenitorParticleIDs: preserve by design, but report duplicate risk.
    prog = combined["fields"].get("ProgenitorParticleIDs")
    if prog is None:
        checks.warn("ProgenitorParticleIDs", "필드 없음")
        report["progenitor"] = {"present": False}
    else:
        pt = target["fields"].get("ProgenitorParticleIDs")
        pi = impactor["fields"].get("ProgenitorParticleIDs")
        report["progenitor"] = {
            "present": True,
            "dtype": str(prog.dtype),
            "n": int(prog.shape[0]),
            "min": int(prog.min()),
            "max": int(prog.max()),
            "unique": int(len(np.unique(prog))),
            "duplicates": int(prog.shape[0] - len(np.unique(prog))),
        }
        if pt is not None and pi is not None and np.array_equal(prog, np.concatenate([pt, pi])):
            checks.ok("ProgenitorParticleIDs preserved", "입력 순서·값 정확히 보존")
        else:
            checks.fail("ProgenitorParticleIDs preserved", "입력과 불일치")
        if pt is not None and pi is not None:
            overlap = int(np.intersect1d(pt, pi, assume_unique=False).size)
            report["progenitor"]["target_impactor_overlap_values"] = overlap
            report["progenitor"]["target_unique"] = int(len(np.unique(pt)))
            report["progenitor"]["impactor_unique"] = int(len(np.unique(pi)))
            if report["progenitor"]["duplicates"] > 0:
                checks.warn(
                    "ProgenitorParticleIDs duplicates",
                    f"전역 중복 {report['progenitor']['duplicates']}개; "
                    f"target/impactor 원본 ID 교집합 {overlap}개 (설계상 보존, FAIL 아님)",
                )
            else:
                checks.ok("ProgenitorParticleIDs duplicates", "전역 중복 0")
        pid_equal = int(np.sum(prog.astype(np.uint64) == pid))
        report["progenitor"]["equal_to_ParticleIDs_count"] = pid_equal
        checks.info("ProgenitorParticleIDs vs ParticleIDs", f"동일 {pid_equal}/{n_o}")

    # Geometry diagnostics: separation, relative speed, R99 contact distance.
    sl = body_slices(n_t, n_i)
    st = mass_stats(x[sl["target"]], combined["fields"]["Velocities"][sl["target"]], combined["fields"]["Masses"][sl["target"]])
    si = mass_stats(x[sl["impactor"]], combined["fields"]["Velocities"][sl["impactor"]], combined["fields"]["Masses"][sl["impactor"]])
    ul = target["units"]["Unit length in cgs (U_L)"]
    ut = target["units"]["Unit time in cgs (U_t)"]
    um = target["units"]["Unit mass in cgs (U_M)"]
    r_m = float(np.linalg.norm(si["com_code"] - st["com_code"])) * ul / 100.0
    v_m_s = float(np.linalg.norm(si["vcom_code"] - st["vcom_code"])) * (ul / ut) / 100.0
    # R99 radii are not stored in the HDF5; recompute from input mass fractions.
    def radius_enclosing(body, frac):
        xx = body["fields"]["Coordinates"].astype(np.float64)
        mm = body["fields"]["Masses"].astype(np.float64)
        com = mass_stats(xx, np.zeros_like(xx), mm)["com_code"]
        rr = np.linalg.norm(xx - com, axis=1)
        order = np.argsort(rr)
        cum = np.cumsum(mm[order])
        idx = min(int(np.searchsorted(cum, frac * mm.sum(), side="left")), len(rr) - 1)
        return float(rr[order][idx])

    rt = radius_enclosing(target, 0.99) * ul / 100.0
    ri = radius_enclosing(impactor, 0.99) * ul / 100.0
    contact = rt + ri
    report["geometry"] = {
        "com_separation_m": r_m,
        "relative_speed_m_s": v_m_s,
        "target_r99_m": rt,
        "impactor_r99_m": ri,
        "contact_distance_m": contact,
        "separation_over_contact": r_m / contact if contact else None,
        "mass_total_si_kg": stats_o["mass_code"] * um / 1000.0,
    }
    checks.info("geometry", f"r={r_m:.6e} m, v_rel={v_m_s:.6e} m/s, R99 contact={contact:.6e} m")

    counts = checks.counts()
    report["checks"] = checks.rows
    report["counts"] = counts
    report["status"] = "PASS" if counts["FAIL"] == 0 else "FAIL"
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    report = json_safe(report)
    with open(args.json_out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("==== SUMMARY ====")
    print(f"PASS={counts['PASS']} FAIL={counts['FAIL']} WARN={counts['WARN']} INFO={counts['INFO']}")
    print(f"status={report['status']}")
    print(f"json={args.json_out}")
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
