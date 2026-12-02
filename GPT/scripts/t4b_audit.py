#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
T4-2 dry-run auditor (read-only).

Compares a T4-2 combined-IC builder DRY-RUN report with the T4-1 combined
HDF5.  The T4-1 file is only read; no output is written except the optional
JSON audit report.  The audit verifies that enlarging BoxSize to 254.84 code
(254,840 km) is a pure translation of the same physical configuration:

  * COM at the new box centre, zero total momentum, all particles inside;
  * particle count, mass and MaterialID histogram unchanged;
  * target/impactor COM offsets, bulk velocities, separation and relative
    velocity unchanged from T4-1 within float32/float64 tolerance.

Exit codes: 0 = no FAIL, 2 = FAIL or read error.
"""
import argparse
import hashlib
import json
import os
import sys

import h5py
import numpy as np

TOL_POS = 1e-9          # code length (1 mm)
TOL_VEL = 1e-7          # code velocity (0.1 m/s)
TOL_COM_REL = 1e-9      # relative to box
TOL_MASS_REL = 1e-6
# The builder already enforces a float32-aware zero-momentum check.  This is
# an independent sanity ceiling for the dry-run report, not a new physics
# acceptance criterion.
TOL_MOM = 1e-9


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def vec(text):
    return np.array([float(x) for x in str(text).strip("[]").split(",")], dtype=float)


def mass_weighted(x, v, m):
    mt = float(np.sum(m, dtype=np.float64))
    com = np.einsum("ij,i->j", x, m) / mt
    mom = np.einsum("ij,i->j", v.astype(np.float64), m)
    return com, mom, mt


def read_combined(path):
    with h5py.File(path, "r") as f:
        box = float(np.asarray(f["Header"].attrs["BoxSize"]).reshape(-1)[0])
        g = f["PartType0"]
        x = g["Coordinates"][...].astype(np.float64)
        v = g["Velocities"][...].astype(np.float64)
        m = g["Masses"][...].astype(np.float64)
        pid = g["ParticleIDs"][...].astype(np.uint64)
        mat = g["MaterialIDs"][...].astype(np.int64)
    return {"box": box, "x": x, "v": v, "m": m, "pid": pid, "mat": mat}


def main(argv=None):
    p = argparse.ArgumentParser(description="T4-2 dry-run audit (read-only)")
    p.add_argument("--report", required=True, help="T4-2 builder dry-run JSON")
    p.add_argument("--t41-combined", required=True, help="T4-1 combined HDF5 (read-only)")
    p.add_argument("--expected-box-code", type=float, required=True)
    p.add_argument("--expected-t41-sha", default=None)
    p.add_argument("--json-out", default=None)
    args = p.parse_args(argv)

    checks = []

    def check(name, ok, detail=""):
        checks.append({"name": name, "status": "PASS" if ok else "FAIL", "detail": str(detail)})

    try:
        with open(args.report, "r", encoding="utf-8") as f:
            rep = json.load(f)
    except Exception as exc:
        print(f"FAIL: cannot read report: {exc}", file=sys.stderr)
        return 2

    expected = float(args.expected_box_code)
    header = rep.get("header", {})
    box = float(header.get("box_size_code", float("nan")))
    box_km = float(header.get("box_size_km", float("nan")))
    com_rel = vec(rep.get("com_relative_to_box_centre", "[nan,nan,nan]"))
    com_abs = vec(rep.get("com_code", "[nan,nan,nan]"))
    p_norm = float(rep.get("momentum_norm", float("nan")))
    dom = rep.get("domain_check", {})
    n_total = int(rep.get("n_total", -1))
    mass_total = float(rep.get("mass_total_code", float("nan")))
    mat_counts = {int(k): int(v) for k, v in rep.get("material_id_counts", {}).items()}
    pid_info = rep.get("particle_id", {})
    geo = rep.get("geometry_code", {})

    check("report status is DRY-RUN", rep.get("status") == "DRY-RUN", rep.get("status"))
    check("no combined HDF5 written", not os.path.exists(rep.get("output", "")), rep.get("output", ""))
    check("BoxSize equals requested value", np.isclose(box, expected, rtol=1e-12, atol=0.0), f"{box!r} vs {expected!r}")
    check("BoxSize in km", np.isclose(box_km, expected * 1000.0, rtol=1e-12, atol=0.0), f"{box_km!r} km")
    check("COM at new box centre", np.linalg.norm(com_rel) <= TOL_COM_REL * max(1.0, box), f"|rel|={np.linalg.norm(com_rel):.3e}")
    check("zero total momentum", p_norm <= TOL_MOM, f"|p|={p_norm:.3e}")
    check("all particles inside box", bool(dom.get("all_particles_inside_box", False)), dom.get("all_particles_inside_box"))
    xmin = vec(dom.get("coords_min_code", "[nan,nan,nan]"))
    xmax = vec(dom.get("coords_max_code", "[nan,nan,nan]"))
    check("coordinate minimum >= 0", bool(np.all(xmin >= 0.0)), xmin)
    check("coordinate maximum <= BoxSize", bool(np.all(xmax <= box)), xmax)

    # T4-1 reference file.
    try:
        t41 = read_combined(args.t41_combined)
        t41_sha = sha256_file(args.t41_combined)
    except Exception as exc:
        print(f"FAIL: cannot read T4-1 combined file: {exc}", file=sys.stderr)
        return 2

    check(
        "T4-1 SHA-256 unchanged",
        args.expected_t41_sha is None or t41_sha == args.expected_t41_sha,
        f"{t41_sha}" + ("" if args.expected_t41_sha is None else f" (expected {args.expected_t41_sha})"),
    )
    check("T4-1 particle count matches", len(t41["pid"]) == n_total, f"{len(t41['pid'])} vs {n_total}")
    m41 = float(np.sum(t41["m"], dtype=np.float64))
    check("T4-1 mass matches", np.isclose(m41, mass_total, rtol=TOL_MASS_REL, atol=0.0), f"{m41:.12e} vs {mass_total:.12e}")
    com41, p41, _ = mass_weighted(t41["x"], t41["v"], t41["m"])
    check("T4-1 COM at its box centre", np.linalg.norm(com41 - t41["box"] / 2.0) <= 1e-6 * t41["box"], f"|rel|={np.linalg.norm(com41 - t41['box']/2.0):.3e}")
    check("T4-1 all particles inside", bool(t41["x"].min() >= 0 and t41["x"].max() <= t41["box"]), f"[{t41['x'].min():.3e},{t41['x'].max():.3e}] box={t41['box']:.6e}")

    mat41 = {int(k): int(v) for k, v in zip(*np.unique(t41["mat"], return_counts=True))}
    check("MaterialID histogram unchanged", mat41 == mat_counts, f"{mat41} vs {mat_counts}")

    # Split T4-1 by the ID ranges recorded by the builder.  MaterialID does not
    # separate the two bodies (target contains both 400 and 402).
    tmax = int(pid_info.get("target_max", -1))
    imin = int(pid_info.get("impactor_new_min", -1))
    mask_t = t41["pid"] <= np.uint64(tmax)
    mask_i = t41["pid"] >= np.uint64(imin)
    check("target/impactor ID split is complete", bool(np.all(mask_t | mask_i)) and not bool(np.any(mask_t & mask_i)), f"t={mask_t.sum()} i={mask_i.sum()}")
    check("target particle count matches", int(mask_t.sum()) == int(rep.get("inputs", {}).get("target", {}).get("n", -1)), f"{mask_t.sum()}")
    check("impactor particle count matches", int(mask_i.sum()) == int(rep.get("inputs", {}).get("impactor", {}).get("n", -1)), f"{mask_i.sum()}")

    com_t, _, mt = mass_weighted(t41["x"][mask_t], t41["v"][mask_t], t41["m"][mask_t])
    com_i, _, mi = mass_weighted(t41["x"][mask_i], t41["v"][mask_i], t41["m"][mask_i])
    v_t = np.einsum("ij,i->j", t41["v"][mask_t], t41["m"][mask_t]) / mt
    v_i = np.einsum("ij,i->j", t41["v"][mask_i], t41["m"][mask_i]) / mi
    place_t = com_t - com41
    place_i = com_i - com41
    r0 = float(np.linalg.norm(place_i - place_t))
    v_rel = float(np.linalg.norm(v_i - v_t))

    def cmp_vec(name, observed, expected_text, tol):
        exp = vec(expected_text)
        diff = float(np.max(np.abs(observed - exp)))
        check(name, diff <= tol, f"max|diff|={diff:.3e} tol={tol:.1e} observed={observed} expected={exp}")

    cmp_vec("target COM offset unchanged", place_t, geo.get("target_place", "[nan,nan,nan]"), TOL_POS)
    cmp_vec("impactor COM offset unchanged", place_i, geo.get("impactor_place", "[nan,nan,nan]"), TOL_POS)
    cmp_vec("target bulk velocity unchanged", v_t, geo.get("target_bulk_vel", "[nan,nan,nan]"), TOL_VEL)
    cmp_vec("impactor bulk velocity unchanged", v_i, geo.get("impactor_bulk_vel", "[nan,nan,nan]"), TOL_VEL)
    check("initial separation unchanged", np.isclose(r0, float(geo.get("r0_code", float("nan"))), rtol=1e-6, atol=TOL_POS), f"{r0:.12e} vs {geo.get('r0_code')}")
    check("relative velocity unchanged", np.isclose(v_rel, float(geo.get("v_rel_code", float("nan"))), rtol=1e-6, atol=TOL_VEL), f"{v_rel:.12e} vs {geo.get('v_rel_code')}")

    n_fail = sum(1 for c in checks if c["status"] == "FAIL")
    out = {
        "audit": "T4-2 dry-run",
        "report": os.path.abspath(args.report),
        "t41_combined": os.path.abspath(args.t41_combined),
        "t41_sha256": t41_sha,
        "expected_box_code": expected,
        "observed_box_code": box,
        "n_checks": len(checks),
        "n_fail": n_fail,
        "verdict": "PASS" if n_fail == 0 else "FAIL",
        "checks": checks,
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
            f.write("\n")
    return 0 if n_fail == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
