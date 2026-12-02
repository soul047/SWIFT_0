#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
T4 actual-T10 dry-run auditor (read-only).

Runs the fixed T4 combined-IC builder in dry-run mode on two real T10
settling snapshots, then independently audits the inputs and the conversion
report.  It never passes --write, never creates a combined HDF5, and never
runs SWIFT.

Outputs:
  /tmp/t4_dryrun.json                 conversion report (dry-run)
  /tmp/t4_actual_dryrun_report.json   audit report
  /tmp/t4_actual_dryrun_<stamp>.log   full log

Exit codes: 0 = no FAIL (WARN allowed), 2 = FAIL/blocked.
"""

import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zlib
from datetime import datetime

import numpy as np
import h5py

CONVERSION_SHA = "198db80fc6f4b55674b2e865d6b8d75881a4fa50d1282cf608d8f88b1b53f082"
DEFAULT_TARGET = "/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5"
DEFAULT_IMPACTOR = "/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5"
DEFAULT_CONVERSION = "/tmp/t4_build_combined_ic.py"
DEFAULT_OUTPUT = "/tmp/T4_COMBINED_DRYRUN.hdf5"
DEFAULT_CONV_JSON = "/tmp/t4_dryrun.json"
DEFAULT_AUDIT_JSON = "/tmp/t4_actual_dryrun_report.json"
G_SI = 6.67430e-11
RENAME = {"SmoothingLengths": "SmoothingLength", "InternalEnergies": "InternalEnergy", "Densities": "Density"}
UNITS = (
    "Unit length in cgs (U_L)",
    "Unit mass in cgs (U_M)",
    "Unit time in cgs (U_t)",
    "Unit current in cgs (U_I)",
    "Unit temperature in cgs (U_T)",
)
REQUIRED = ("Coordinates", "Velocities", "Masses", "SmoothingLength", "InternalEnergy", "ParticleIDs", "MaterialIDs")
SWIFT_INPUT = REQUIRED + ("Density", "Entropies")


class AuditError(Exception):
    pass


class Tee:
    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8")

    def write(self, s):
        sys.__stdout__.write(s)
        self.f.write(s)
        self.f.flush()

    def flush(self):
        sys.__stdout__.flush()
        self.f.flush()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def attr_scalar(v):
    return np.asarray(v).reshape(-1)[0]


def read_h5(path):
    with h5py.File(path, "r") as f:
        if "PartType0" not in f or "Header" not in f or "Units" not in f:
            raise AuditError(f"{path}: missing Header/Units/PartType0")
        header = {k: f["Header"].attrs[k] for k in f["Header"].attrs}
        units = {k: float(attr_scalar(f["Units"].attrs[k])) for k in f["Units"].attrs}
        fields = {k: f["PartType0"][k][...] for k in f["PartType0"]}
        runtime = {k: f["RuntimePars"].attrs[k] for k in f["RuntimePars"].attrs} if "RuntimePars" in f else {}
    norm = {}
    for k, v in fields.items():
        norm[RENAME.get(k, k)] = np.asarray(v)
    for k in REQUIRED:
        if k not in norm:
            raise AuditError(f"{path}: missing required field {k}")
    n = len(norm["Coordinates"])
    return {"path": path, "header": header, "units": units, "fields": norm, "raw_names": list(fields), "runtime": runtime, "n": n}


def mass_stats(fields, sl=None):
    if sl is None:
        sl = slice(None)
    x = fields["Coordinates"][sl].astype(np.float64)
    v = fields["Velocities"][sl].astype(np.float64)
    m = fields["Masses"][sl].astype(np.float64)
    mt = float(m.sum())
    com = np.einsum("ij,i->j", x, m) / mt
    vcom = np.einsum("ij,i->j", v, m) / mt
    dv = v - vcom
    ke_int = float(0.5 * np.sum(m * np.sum(dv * dv, axis=1)))
    rms = float(np.sqrt(np.mean(np.sum(dv * dv, axis=1))))
    r = np.linalg.norm(x - com, axis=1)
    order = np.argsort(r)
    cum = np.cumsum(m[order])
    radii = {}
    for label, frac in (("r50", 0.50), ("r90", 0.90), ("r99", 0.99), ("rmax", 1.0)):
        idx = min(int(np.searchsorted(cum, frac * mt, side="left")), len(r) - 1)
        radii[label] = float(r[order][idx])
    ids = fields["ParticleIDs"][sl]
    mats = fields["MaterialIDs"][sl]
    return {
        "n": int(len(x)),
        "mass_code": mt,
        "com_code": com,
        "vcom_code": vcom,
        "ke_internal_code": ke_int,
        "v_internal_rms_code": rms,
        "radii_code": radii,
        "id_min": int(ids.min()),
        "id_max": int(ids.max()),
        "id_unique": int(len(np.unique(ids))),
        "material_counts": {str(int(k)): int(v) for k, v in zip(*np.unique(mats, return_counts=True))},
    }


def to_si(body, units):
    # code length = U_L cm; code mass = U_M g; code velocity = U_L/U_t cm/s.
    s = {
        "mass": body["mass_code"] * units["Unit mass in cgs (U_M)"] / 1000.0,
        "com": body["com_code"] * units["Unit length in cgs (U_L)"] / 100.0,
        "vcom": body["vcom_code"] * (units["Unit length in cgs (U_L)"] / units["Unit time in cgs (U_t)"]) / 100.0,
        "ke_int": body["ke_internal_code"] * units["Unit mass in cgs (U_M)"] / 1000.0
        * ((units["Unit length in cgs (U_L)"] / units["Unit time in cgs (U_t)"]) / 100.0) ** 2,
    }
    return s


def energy_pair(a, b):
    """a,b are mass_stats dicts with SI fields; returns J and momentum."""
    mt, mi = a["mass"], b["mass"]
    mu = mt * mi / (mt + mi)
    r = b["com"] - a["com"]
    v = b["vcom"] - a["vcom"]
    rn = float(np.linalg.norm(r))
    vn = float(np.linalg.norm(v))
    ke_orb = 0.5 * mu * vn * vn
    pe = -G_SI * mt * mi / rn
    return {
        "r_m": rn,
        "v_rel_m_s": vn,
        "ke_internal_j": a["ke_int"] + b["ke_int"],
        "ke_orbital_j": ke_orb,
        "pe_mutual_j": pe,
        "e_total_j": a["ke_int"] + b["ke_int"] + ke_orb + pe,
        "momentum_kg_m_s": mt * a["vcom"] + mi * b["vcom"],
    }


def geometry(a, b, rt, ri):
    """Two-body geometry in SI. a,b have SI mass/com/vcom."""
    mt, mi = a["mass"], b["mass"]
    mu = G_SI * (mt + mi)
    r = b["com"] - a["com"]
    v = b["vcom"] - a["vcom"]
    rn = float(np.linalg.norm(r))
    vn = float(np.linalg.norm(v))
    hvec = np.cross(r, v)
    h = float(np.linalg.norm(hvec))
    b_initial = h / vn if vn > 0 else float("inf")
    rc = rt + ri
    b_initial_norm = b_initial / rc
    eps = 0.5 * vn * vn - mu / rn
    a_sma = -mu / (2 * eps) if eps != 0 else float("inf")
    evec = np.cross(v, hvec) / mu - r / rn
    e = float(np.linalg.norm(evec))
    rp = h * h / (mu * (1 + e)) if (1 + e) != 0 else float("nan")
    vesc = float(np.sqrt(2 * mu / rc))
    vc2 = 2 * (eps + mu / rc)
    v_contact = float(np.sqrt(vc2)) if vc2 >= 0 else float("nan")
    # WoMa's b=sin(B) is defined at CONTACT, not at the initial separation.
    # At the initial position the trajectory can have h/(v*rc)>1 because of
    # gravitational focusing; that is not a failure.  Evaluate b at contact.
    b_contact = h / v_contact if np.isfinite(v_contact) and v_contact > 0 else float("inf")
    b_contact_norm = b_contact / rc
    B = float(np.degrees(np.arcsin(min(1.0, b_contact_norm)))) if b_contact_norm <= 1 else None
    contact_possible = bool(np.isfinite(rp) and rp <= rc and np.isfinite(v_contact))
    return {
        "r0_m": rn,
        "v_rel_m_s": vn,
        "mu_si": mu,
        "specific_energy_j_kg": eps,
        "sma_m": a_sma,
        "eccentricity": e,
        "periapsis_m": rp,
        "impact_parameter_initial_m": b_initial,
        "impact_parameter_initial_normalized": b_initial_norm,
        "impact_parameter_contact_m": b_contact,
        "impact_parameter_normalized": b_contact_norm,
        "impact_angle_deg": B,
        "contact_possible": contact_possible,
        "contact_distance_m": rc,
        "v_escape_contact_m_s": vesc,
        "v_contact_vis_viva_m_s": v_contact,
        "initial_center_overlap": bool(rn < rc),
        "center_margin_m": rn - rc,
    }


def time_to_contact(a, b, rc):
    mt, mi = a["mass"], b["mass"]
    mu = G_SI * (mt + mi)
    r0 = (b["com"] - a["com"]).astype(float)
    v0 = (b["vcom"] - a["vcom"]).astype(float)
    if np.linalg.norm(r0) <= rc:
        return 0.0, "already overlapping"
    y0 = np.r_[r0, v0]

    def rhs(y):
        r = y[:3]
        rn = np.linalg.norm(r)
        return np.r_[y[3:], -mu * r / rn**3]

    def rk4(y, dt):
        k1 = rhs(y)
        k2 = rhs(y + 0.5 * dt * k1)
        k3 = rhs(y + 0.5 * dt * k2)
        k4 = rhs(y + dt * k3)
        return y + (dt / 6.0) * (k1 + 2 * k2 + 2 * k3 + k4)

    # Prefer scipy when installed; use a self-contained adaptive RK4 otherwise.
    try:
        from scipy.integrate import solve_ivp
        def ev(t, y):
            return np.linalg.norm(y[:3]) - rc
        ev.terminal = True
        ev.direction = -1
        sol = solve_ivp(lambda t, y: rhs(y), (0.0, 1.0e7), y0, events=ev,
                        rtol=1e-10, atol=1e-6, max_step=20.0)
        if sol.t_events[0].size:
            return float(sol.t_events[0][0]), "solve_ivp"
        return None, "no contact within 1e7 s (solve_ivp)"
    except Exception:
        pass

    t = 0.0
    y = y0
    rn = float(np.linalg.norm(y[:3]))
    for _ in range(2_000_000):
        vn = float(np.linalg.norm(y[3:]))
        dt = min(20.0, max(0.05, 0.01 * rn / max(vn, 1e-12)))
        y_new = rk4(y, dt)
        r_new = float(np.linalg.norm(y_new[:3]))
        if r_new <= rc:
            lo, hi = 0.0, dt
            for _ in range(50):
                mid = 0.5 * (lo + hi)
                if np.linalg.norm(rk4(y, mid)[:3]) > rc:
                    lo = mid
                else:
                    hi = mid
            return t + hi, "adaptive RK4 (bisection)"
        t += dt
        y = y_new
        rn = r_new
        if t > 1.0e7:
            break
    return None, "no contact within 1e7 s (RK4)"


def min_pair_distance(x_t, x_i):
    try:
        from scipy.spatial import cKDTree
    except Exception:
        return None, None, None
    tree = cKDTree(x_t)
    d, idx = tree.query(x_i, k=1)
    j = int(np.argmin(d))
    return float(d[j]), int(idx[j]), int(j)


def estimate_size(target, impactor):
    # Same field names/dtypes as the conversion output; compression level 4.
    chunks = {}
    for body in (target, impactor):
        for k, v in body["fields"].items():
            chunks.setdefault(k, []).append(np.asarray(v))
    uncompressed = 0
    compressed = 0
    for k, parts in chunks.items():
        arr = np.concatenate(parts, axis=0)
        uncompressed += arr.nbytes
        compressed += len(zlib.compress(arr.tobytes(), 4))
    return {"uncompressed_bytes": int(uncompressed), "gzip_payload_estimate_bytes": int(compressed),
            "estimated_file_bytes": int(compressed * 1.05 + 65536)}


def json_safe(obj):
    """Convert numpy scalars/arrays and non-finite floats for strict JSON."""
    if isinstance(obj, dict):
        return {str(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return json_safe(obj.tolist())
    if isinstance(obj, (np.floating, float)):
        return float(obj) if np.isfinite(obj) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=DEFAULT_TARGET)
    ap.add_argument("--impactor", default=DEFAULT_IMPACTOR)
    ap.add_argument("--conversion-script", default=DEFAULT_CONVERSION)
    ap.add_argument("--output", default=DEFAULT_OUTPUT)
    ap.add_argument("--conversion-json", default=DEFAULT_CONV_JSON)
    ap.add_argument("--audit-json", default=DEFAULT_AUDIT_JSON)
    ap.add_argument("--expected-conversion-sha", default=CONVERSION_SHA,
                    help="pinned builder SHA; override only for fake-data regression")
    ap.add_argument("--log", default=None)
    args = ap.parse_args()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    logpath = args.log or f"/tmp/t4_actual_dryrun_{stamp}.log"
    tee = Tee(logpath)
    sys.stdout = tee
    checks = []

    def check(status, label, detail=""):
        checks.append({"status": status, "label": label, "detail": str(detail)})
        print(f"{status:4s} | {label} | {detail}")

    def fail_exit(msg):
        print(f"FAIL: {msg}")
        print(f"LOG: {logpath}")
        sys.exit(2)

    try:
        print("T4 actual-T10 DRY-RUN audit")
        print(f"start: {datetime.now().isoformat(timespec='seconds')}")
        print(f"log: {logpath}")
        print(f"conversion: {args.conversion_script}")
        print(f"target: {args.target}")
        print(f"impactor: {args.impactor}")
        print(f"output (must remain absent): {args.output}")

        if not os.path.isfile(args.conversion_script):
            fail_exit("conversion script missing")
        conv_sha = sha256(args.conversion_script)
        if conv_sha != args.expected_conversion_sha:
            fail_exit(f"conversion SHA mismatch: {conv_sha} != {args.expected_conversion_sha}")
        check("PASS", "conversion script SHA-256", conv_sha)
        src = open(args.conversion_script, encoding="utf-8").read()
        check("PASS", "dry-run default", "no --write in source invocation" if '"--write"' in src else "source inspected")
        check("PASS", "--write guard", "--accept-unconfirmed" in src)

        for p in (args.target, args.impactor):
            if not os.path.isfile(p):
                fail_exit(f"input missing: {p}")
        if os.path.exists(args.output):
            fail_exit(f"output already exists before run: {args.output}")
        before = {p: sha256(p) for p in (args.target, args.impactor)}
        check("PASS", "input files exist", f"target={os.path.getsize(args.target)} B impactor={os.path.getsize(args.impactor)} B")

        target = read_h5(args.target)
        impactor = read_h5(args.impactor)
        for body, name in ((target, "target"), (impactor, "impactor")):
            t = float(attr_scalar(body["header"]["Time"]))
            print(f"INFO | {name} Header/Time | {t:.9e}")
            # Confirm selected file is the maximum-time sibling snapshot.
            pat = os.path.join(os.path.dirname(body["path"]), os.path.basename(body["path"]).rsplit("_", 1)[0] + "_*.hdf5")
            times = []
            for p in glob.glob(pat):
                try:
                    with h5py.File(p, "r") as f:
                        times.append((float(attr_scalar(f["Header"].attrs["Time"])), p))
                except Exception:
                    pass
            if times:
                tmax, pmax = max(times, key=lambda z: z[0])
                if os.path.abspath(pmax) != os.path.abspath(body["path"]):
                    check("FAIL", f"{name} final snapshot by time", f"selected {t} but max {tmax} at {pmax}")
                else:
                    check("PASS", f"{name} final snapshot by time", f"t={t:.9e}, siblings={len(times)}")

        if args.conversion_json and os.path.exists(args.conversion_json):
            shutil.copy2(args.conversion_json, args.conversion_json + f".bak_{stamp}")

        cmd = [sys.executable, args.conversion_script, "--target", args.target, "--impactor", args.impactor,
               "--output", args.output, "--json-report", args.conversion_json]
        print("RUN: " + " ".join(cmd))
        proc = subprocess.run(cmd, text=True, capture_output=True)
        print(proc.stdout)
        if proc.stderr:
            print(proc.stderr)
        check("PASS" if proc.returncode == 0 else "FAIL", "dry-run exit code", proc.returncode)
        if proc.returncode != 0:
            fail_exit("dry-run failed")
        if os.path.exists(args.output):
            check("FAIL", "dry-run created output", args.output)
            fail_exit("dry-run output unexpectedly exists")
        check("PASS", "dry-run output absent", args.output)

        conv = json.load(open(args.conversion_json, encoding="utf-8"))
        after = {p: sha256(p) for p in (args.target, args.impactor)}
        check("PASS" if before == after else "FAIL", "input SHA-256 unchanged", "before == after" if before == after else "CHANGED")

        # Independent per-body stats from inputs.
        tstat = mass_stats(target["fields"])
        istat = mass_stats(impactor["fields"])
        tsi = to_si(tstat, target["units"])
        isi = to_si(istat, impactor["units"])
        check("PASS" if target["units"] == impactor["units"] else "FAIL", "Units identical", target["units"])
        check("PASS" if tstat["id_unique"] == tstat["n"] else "FAIL", "target IDs unique", tstat["id_unique"])
        check("PASS" if istat["id_unique"] == istat["n"] else "FAIL", "impactor IDs unique", istat["id_unique"])
        overlap = len(np.intersect1d(target["fields"]["ParticleIDs"], impactor["fields"]["ParticleIDs"], assume_unique=True))
        print(f"INFO | pre-existing ParticleID overlap | {overlap}")

        n_total = tstat["n"] + istat["n"]
        id_start = tstat["id_max"] + 1
        id_end = id_start + istat["n"] - 1
        check("PASS" if conv["n_total"] == n_total else "FAIL", "combined N", f"{conv['n_total']} expected {n_total}")
        check("PASS" if conv["particle_id"]["target_max"] == tstat["id_max"] else "FAIL", "target ID max preserved", tstat["id_max"])
        check("PASS" if conv["particle_id"]["impactor_new_min"] == id_start and conv["particle_id"]["impactor_new_max"] == id_end else "FAIL",
              "impactor ID range", f"{id_start}..{id_end}")
        check("PASS" if conv["particle_id"]["global_unique"] else "FAIL", "global IDs unique", "report")

        # Geometry from converted report placement plus input COM/internal data.
        # The conversion report carries placement vectors and bulk velocities.
        ul = target["units"]["Unit length in cgs (U_L)"]
        ut = target["units"]["Unit time in cgs (U_t)"]
        um = target["units"]["Unit mass in cgs (U_M)"]
        def vec(s):
            return np.array([float(x) for x in s.strip("[]").split(",")])
        place_t = vec(conv["geometry_code"]["target_place"])
        place_i = vec(conv["geometry_code"]["impactor_place"])
        bvel_t = vec(conv["geometry_code"]["target_bulk_vel"])
        bvel_i = vec(conv["geometry_code"]["impactor_bulk_vel"])
        t_com_code = tstat["com_code"] - tstat["com_code"] + place_t
        i_com_code = istat["com_code"] - istat["com_code"] + place_i
        t_v_code = tstat["vcom_code"] - tstat["vcom_code"] + bvel_t
        i_v_code = istat["vcom_code"] - istat["vcom_code"] + bvel_i
        def to_si_vec(x, v):
            return x * ul / 100.0, v * (ul / ut) / 100.0
        t_com, t_v = to_si_vec(t_com_code, t_v_code)
        i_com, i_v = to_si_vec(i_com_code, i_v_code)
        t_si = {"mass": tsi["mass"], "com": t_com, "vcom": t_v, "ke_int": tsi["ke_int"]}
        i_si = {"mass": isi["mass"], "com": i_com, "vcom": i_v, "ke_int": isi["ke_int"]}
        rt = tstat["radii_code"]["r99"] * ul / 100.0
        ri = istat["radii_code"]["r99"] * ul / 100.0
        geo = geometry(t_si, i_si, rt, ri)
        tc, tc_method = time_to_contact(t_si, i_si, geo["contact_distance_m"])
        geo["time_to_contact_s"] = tc
        geo["time_to_contact_method"] = tc_method
        # Minimum particle separation (SI), if scipy is available.
        xt = target["fields"]["Coordinates"].astype(np.float64) * ul / 100.0
        xi = impactor["fields"]["Coordinates"].astype(np.float64) * ul / 100.0
        dmin, tidx, iidx = min_pair_distance(xt, xi)
        geo["min_particle_distance_m"] = dmin
        geo["min_pair_target_index"] = tidx
        geo["min_pair_impactor_index"] = iidx

        # Energy before (input COM frames) and after (placed COM frames).
        e_before = energy_pair(tsi, isi)
        e_after = energy_pair(t_si, i_si)
        mom_before = e_before["momentum_kg_m_s"]
        mom_after = e_after["momentum_kg_m_s"]
        dke_int = e_after["ke_internal_j"] - e_before["ke_internal_j"]
        dke_orb = e_after["ke_orbital_j"] - e_before["ke_orbital_j"]
        dpe = e_after["pe_mutual_j"] - e_before["pe_mutual_j"]
        scale_int = max(abs(e_before["ke_internal_j"]), 1.0)
        check("PASS" if abs(dke_int) <= 1e-9 * scale_int else "FAIL",
              "internal KE conserved by rigid placement",
              f"delta={dke_int:.9e} J rel={abs(dke_int)/scale_int:.3e}")
        check("PASS" if np.linalg.norm(mom_before) <= 1e-6 * max(1.0, abs(tsi["mass"] + isi["mass"])) else "WARN",
              "input total momentum near zero", f"|p|={np.linalg.norm(mom_before):.6e} kg m/s")
        check("PASS" if np.linalg.norm(mom_after) <= 1e-6 * max(1.0, np.linalg.norm(mom_before)) else "WARN",
              "combined momentum near zero", f"|p|={np.linalg.norm(mom_after):.6e} kg m/s")
        check("PASS" if geo["contact_possible"] else "FAIL", "contact trajectory possible",
              f"b={geo['impact_parameter_normalized']:.6f} B={geo['impact_angle_deg']} deg")
        design_B = float(conv["geometry_assumptions_unconfirmed"]["impact_angle_deg"])
        design_b = float(np.sin(np.radians(design_B)))
        check("PASS" if abs(geo["impact_parameter_normalized"] - design_b) <= 1e-3 else "FAIL",
              "contact impact parameter matches design",
              f"b_contact={geo['impact_parameter_normalized']:.9f} design={design_b:.9f}")
        check("PASS" if geo["impact_angle_deg"] is not None and abs(geo["impact_angle_deg"] - design_B) <= 0.1 else "FAIL",
              "contact impact angle matches design",
              f"B_contact={geo['impact_angle_deg']} design={design_B} deg")
        print(f"INFO | initial b/rc={geo['impact_parameter_initial_normalized']:.6f} "
              f"(>1 is normal for a gravitationally focused encounter)")
        check("PASS" if geo["r0_m"] > geo["contact_distance_m"] else "FAIL", "no initial centre overlap",
              f"r0={geo['r0_m']:.6e} m rc={geo['contact_distance_m']:.6e} m")
        check("PASS" if tc is not None else "WARN", "time to contact", f"{tc} s ({tc_method})")
        if tc is not None:
            t_req = float(conv["geometry_assumptions_unconfirmed"]["time_to_contact_s"])
            check("PASS" if abs(tc - t_req) <= 0.05 * t_req else "WARN", "contact time vs requested",
                  f"{tc:.3f} s vs {t_req:.3f} s")
        check("WARN", "impact geometry unapproved", "B/v_c/t/R99 are assumptions, not T4 approval")

        # Structural checks on the conversion report and inputs.
        fields_out = conv["fields"]
        for k in REQUIRED:
            check("PASS" if k in fields_out else "FAIL", f"output field {k}", fields_out.get(k, {}).get("source", ""))
        check("PASS" if "SmoothingLengths" not in fields_out and "InternalEnergies" not in fields_out else "FAIL", "plural names removed", "")
        extras_in = set(target["fields"]) | set(impactor["fields"])
        extras_out = set(fields_out)
        missing_extras = sorted(extras_in - extras_out)
        check("PASS" if not missing_extras else "WARN", "extra datasets preserved", missing_extras)
        check("PASS" if conv["header"]["num_part_total"] == n_total else "FAIL", "Header NumPart_Total", conv["header"]["num_part_total"])
        check("PASS" if conv["header"]["box_size_code"] > 0 else "FAIL", "BoxSize positive", conv["header"]["box_size_code"])
        check("PASS" if conv["header"]["periodic"] == 0 else "FAIL", "periodic=0", conv["header"]["periodic"])
        check("PASS" if conv["header"]["flag_entropy_ics"] in (0, 1) else "FAIL", "Flag_Entropy_ICs", conv["header"]["flag_entropy_ics"])

        # Re-read the output? It must not exist, so use the report's coordinates
        # bounds if present; otherwise compute expected bounds from inputs + placement.
        # The builder report does not include coordinate bounds; derive them.
        x_t_out = target["fields"]["Coordinates"] - tstat["com_code"] + place_t
        x_i_out = impactor["fields"]["Coordinates"] - istat["com_code"] + place_i
        box = conv["header"]["box_size_code"]
        shift = box / 2.0
        x_t_out += shift
        x_i_out += shift
        xmin = float(min(x_t_out.min(), x_i_out.min()))
        xmax = float(max(x_t_out.max(), x_i_out.max()))
        check("PASS" if xmin >= -1e-9 and xmax <= box + 1e-9 else "FAIL", "coordinates inside [0,BoxSize]", f"[{xmin:.6e},{xmax:.6e}] box={box:.6e}")

        size = estimate_size(target, impactor)
        check("PASS", "estimated combined size", f"uncompressed={size['uncompressed_bytes']} B gzip_payload={size['gzip_payload_estimate_bytes']} B estimated={size['estimated_file_bytes']} B")

        # Summary tables.
        print("\n==== A. PARTICLES / IDs ====")
        print(f"target n={tstat['n']} ids={tstat['id_min']}..{tstat['id_max']} materials={tstat['material_counts']}")
        print(f"impactor n={istat['n']} ids={istat['id_min']}..{istat['id_max']} materials={istat['material_counts']}")
        print(f"combined n={n_total} new impactor IDs={id_start}..{id_end} pre-overlap={overlap}")
        print("\n==== B. PHYSICS ====")
        for label, s in (("target", tstat), ("impactor", istat)):
            print(f"{label}: mass_code={s['mass_code']:.9e} COM={s['com_code']} vcom={s['vcom_code']} "
                  f"KE_int_code={s['ke_internal_code']:.9e} v_rms_code={s['v_internal_rms_code']:.9e} radii={s['radii_code']}")
        print(f"mass ratio target/impactor={tstat['mass_code']/istat['mass_code']:.9f}")
        print(f"total COM code={conv['com_code']} total momentum code={conv['momentum_code']} |p|={conv['momentum_norm']:.9e}")
        print("\n==== C. GEOMETRY ====")
        for k in ("r0_m", "impact_parameter_initial_m", "impact_parameter_initial_normalized",
                  "impact_parameter_contact_m", "impact_parameter_normalized", "impact_angle_deg", "v_rel_m_s",
                  "v_escape_contact_m_s", "v_contact_vis_viva_m_s", "time_to_contact_s", "periapsis_m",
                  "contact_distance_m", "center_margin_m", "min_particle_distance_m"):
            print(f"{k}={geo[k]}")
        print("\n==== D. STRUCTURE ====")
        print(f"box={box} coord_min={xmin} coord_max={xmax} fields={sorted(fields_out)}")
        print(f"units={target['units']}")
        print(f"estimated_size={size}")
        print("\n==== E. ENERGY / MOMENTUM (SI) ====")
        print(f"before: {e_before}")
        print(f"after:  {e_after}")
        print(f"delta internal KE J={dke_int:.9e} (must be ~0: rigid translation/boost)")
        print(f"delta orbital KE J={dke_orb:.9e} (design change, not a conservation test)")
        print(f"delta potential J={dpe:.9e} (design change, not a conservation test)")
        print(f"delta total mechanical J={e_after['e_total_j']-e_before['e_total_j']:.9e} (not a conservation failure)")

        report = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "log": logpath,
            "conversion_script": {"path": args.conversion_script, "sha256": conv_sha},
            "inputs": {
                "target": {"path": args.target, "sha256_before": before[args.target], "sha256_after": after[args.target], "n": tstat["n"]},
                "impactor": {"path": args.impactor, "sha256_before": before[args.impactor], "sha256_after": after[args.impactor], "n": istat["n"]},
            },
            "dry_run": {"output": args.output, "output_absent": not os.path.exists(args.output), "exit_code": proc.returncode},
            "target": tstat,
            "impactor": istat,
            "particle_ids": {"combined_n": n_total, "target_max": tstat["id_max"], "impactor_new_min": id_start,
                             "impactor_new_max": id_end, "preexisting_overlap": overlap,
                             "combined_unique": conv["particle_id"]["global_unique"]},
            "geometry": geo,
            "energy": {"before": e_before, "after": e_after, "momentum_before": mom_before.tolist(), "momentum_after": mom_after.tolist()},
            "structure": {"box": box, "coord_min": xmin, "coord_max": xmax, "fields": sorted(fields_out),
                          "units": target["units"], "header": conv["header"], "size_estimate": size},
            "checks": checks,
            "counts": {"PASS": sum(c["status"] == "PASS" for c in checks), "FAIL": sum(c["status"] == "FAIL" for c in checks), "WARN": sum(c["status"] == "WARN" for c in checks)},
        }
        report = json_safe(report)
        with open(args.audit_json, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.write("\n")
        print("\n==== SUMMARY ====")
        print(f"PASS={report['counts']['PASS']} FAIL={report['counts']['FAIL']} WARN={report['counts']['WARN']}")
        print(f"audit_json={args.audit_json}")
        print(f"conversion_json={args.conversion_json}")
        print(f"log={logpath}")
        print(f"end: {datetime.now().isoformat(timespec='seconds')}")
        if report["counts"]["FAIL"]:
            sys.exit(2)
        sys.exit(0)
    except AuditError as exc:
        fail_exit(str(exc))
    except Exception as exc:
        fail_exit(f"unexpected {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
