#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T4 radius-sensitivity report from t4_build_combined_ic.py JSON reports.

Read-only: reads r50/r90/r99/rmax JSON files and prints a comparison table.
It does not read T10 HDF5 files, does not write a combined HDF5, and does not
run SWIFT.

Usage:
  python3 t4_radius_report.py /tmp/T4_RADIUS_COMPARE.xxxx
  python3 t4_radius_report.py /tmp/T4_RADIUS_COMPARE.xxxx --json-out /tmp/t4_radius_summary.json
"""

import argparse
import json
import math
import os
import sys

import numpy as np

G_SI = 6.67430e-11  # same constant as t4_actual_dryrun.py
M_EARTH_KG = 5.9722e24
MODES = ("r50", "r90", "r99", "rmax")


def vec(s):
    return np.array([float(x) for x in str(s).strip("[]").split(",")], dtype=float)


def time_to_contact(mu, r0, v0, rc):
    """Point-mass time until separation rc, starting at r0 with v0."""
    if np.linalg.norm(r0) <= rc:
        return 0.0, "already overlapping"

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

    try:
        from scipy.integrate import solve_ivp

        def ev(t, y):
            return np.linalg.norm(y[:3]) - rc

        ev.terminal = True
        ev.direction = -1
        sol = solve_ivp(
            lambda t, y: rhs(y),
            (0.0, 1.0e7),
            np.r_[r0, v0],
            events=ev,
            rtol=1e-10,
            atol=1e-6,
            max_step=20.0,
        )
        if sol.t_events[0].size:
            return float(sol.t_events[0][0]), "solve_ivp"
        return None, "no contact within 1e7 s (solve_ivp)"
    except Exception:
        pass

    y = np.r_[r0, v0]
    t = 0.0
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
            return t + hi, "adaptive RK4"
        t += dt
        y = y_new
        rn = r_new
        if t > 1.0e7:
            break
    return None, "no contact within 1e7 s (RK4)"


def load_report(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def analyze(mode, d):
    u = d["units"]
    UL = float(u["Unit length in cgs (U_L)"])
    UM = float(u["Unit mass in cgs (U_M)"])
    UT = float(u["Unit time in cgs (U_t)"])
    mt = float(d["mass_target_code"]) * UM / 1000.0
    mi = float(d["mass_impactor_code"]) * UM / 1000.0
    rt = float(d["radii_code"]["target"]["r_enclosing"]) * UL / 100.0
    ri = float(d["radii_code"]["impactor"]["r_enclosing"]) * UL / 100.0
    rmax_t = float(d["radii_code"]["target"]["r_max"]) * UL / 100.0
    rmax_i = float(d["radii_code"]["impactor"]["r_max"]) * UL / 100.0
    rc = rt + ri
    mu = G_SI * (mt + mi)
    vesc = math.sqrt(2.0 * mu / rc)

    g = d["geometry_code"]
    r = vec(g["impactor_place"]) * UL / 100.0 - vec(g["target_place"]) * UL / 100.0
    v = vec(g["impactor_bulk_vel"]) * (UL / UT) / 100.0 - vec(g["target_bulk_vel"]) * (UL / UT) / 100.0
    r0 = float(np.linalg.norm(r))
    v0 = float(np.linalg.norm(v))
    h = np.cross(r, v)
    hn = float(np.linalg.norm(h))
    eps = 0.5 * v0 * v0 - mu / r0
    a = -mu / (2.0 * eps) if eps != 0 else float("inf")
    evec = np.cross(v, h) / mu - r / r0
    e = float(np.linalg.norm(evec))
    rp = hn * hn / (mu * (1.0 + e)) if (1.0 + e) != 0 else float("nan")
    vc2 = 2.0 * (eps + mu / rc)
    v_contact = math.sqrt(vc2) if vc2 >= 0 else float("nan")
    b_contact = hn / v_contact if np.isfinite(v_contact) and v_contact > 0 else float("inf")
    b_norm = b_contact / rc
    B = math.degrees(math.asin(min(1.0, b_norm))) if b_norm <= 1.0 else None
    contact_ok = bool(np.isfinite(rp) and rp <= rc and np.isfinite(v_contact))
    tc, tc_method = time_to_contact(mu, r, v, rc)

    return {
        "mode": mode,
        "target_r_m": rt,
        "impactor_r_m": ri,
        "contact_r_m": rc,
        "target_rmax_m": rmax_t,
        "impactor_rmax_m": rmax_i,
        "mass_target_kg": mt,
        "mass_impactor_kg": mi,
        "mass_target_me": mt / M_EARTH_KG,
        "mass_impactor_me": mi / M_EARTH_KG,
        "mu_si": mu,
        "v_escape_m_s": vesc,
        "r0_m": r0,
        "v_rel_m_s": v0,
        "specific_energy_j_kg": eps,
        "sma_m": a,
        "eccentricity": e,
        "periapsis_m": rp,
        "v_contact_m_s": v_contact,
        "impact_parameter_contact_m": b_contact,
        "impact_parameter_initial_m": hn / v0 if v0 > 0 else float("inf"),
        "impact_parameter_initial_normalized": (hn / v0 / rc) if v0 > 0 else float("inf"),
        "impact_parameter_normalized": b_norm,
        "impact_angle_deg": B,
        "contact_possible": contact_ok,
        "time_to_contact_s": tc,
        "time_to_contact_method": tc_method,
        "design_B_deg": d.get("geometry_assumptions_unconfirmed", {}).get("impact_angle_deg"),
        "design_vc_vesc": d.get("geometry_assumptions_unconfirmed", {}).get("v_contact_vesc"),
        "design_t_s": d.get("geometry_assumptions_unconfirmed", {}).get("time_to_contact_s"),
    }


def fmt(x, nd=3):
    if x is None:
        return "N/A"
    if isinstance(x, float) and not math.isfinite(x):
        return "N/A"
    return f"{x:.{nd}f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", help="directory containing r50.json, r90.json, r99.json, rmax.json")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()

    rows = []
    missing = []
    for mode in MODES:
        p = os.path.join(args.dir, f"{mode}.json")
        if not os.path.isfile(p):
            missing.append(p)
            continue
        rows.append(analyze(mode, load_report(p)))
    if missing:
        print("MISSING:", *missing, sep="\n  ")
        if not rows:
            return 2

    by = {r["mode"]: r for r in rows}
    r99 = by.get("r99")

    print("T4 radius sensitivity report")
    print("dir:", os.path.abspath(args.dir))
    print("G_SI:", G_SI)
    print()
    print("| mode | target R (km) | impactor R (km) | contact R (km) | v_esc (m/s) | r0 (km) | b0/rc | v_rel (m/s) | b_c/rc | B (deg) | t_contact (s) | rp (km) |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        print(
            f"| {r['mode']} | {fmt(r['target_r_m']/1e3, 1)} | {fmt(r['impactor_r_m']/1e3, 1)} | "
            f"{fmt(r['contact_r_m']/1e3, 1)} | {fmt(r['v_escape_m_s'], 1)} | {fmt(r['r0_m']/1e3, 1)} | "
            f"{fmt(r['impact_parameter_initial_normalized'], 6)} | {fmt(r['v_rel_m_s'], 1)} | {fmt(r['impact_parameter_normalized'], 6)} | "
            f"{fmt(r['impact_angle_deg'], 4)} | {fmt(r['time_to_contact_s'], 3)} | {fmt(r['periapsis_m']/1e3, 1)} |"
        )

    print()
    print("| mode | target rmax (km) | impactor rmax (km) | rmax/R99 target | rmax/R99 impactor | mass target (M_E) | mass impactor (M_E) | contact possible |")
    print("|---|---:|---:|---:|---:|---:|---:|---|")
    for r in rows:
        if r99:
            rt_ratio = r["target_rmax_m"] / r99["target_r_m"] if r99["target_r_m"] else float("nan")
            ri_ratio = r["impactor_rmax_m"] / r99["impactor_r_m"] if r99["impactor_r_m"] else float("nan")
        else:
            rt_ratio = ri_ratio = float("nan")
        print(
            f"| {r['mode']} | {fmt(r['target_rmax_m']/1e3, 1)} | {fmt(r['impactor_rmax_m']/1e3, 1)} | "
            f"{fmt(rt_ratio, 4)} | {fmt(ri_ratio, 4)} | {fmt(r['mass_target_me'], 5)} | "
            f"{fmt(r['mass_impactor_me'], 5)} | {r['contact_possible']} |"
        )

    print()
    print("Design consistency (all values are from the same dry-run JSON):")
    for r in rows:
        print(
            f"{r['mode']}: B_design={fmt(r['design_B_deg'], 4)} deg, "
            f"v_c/vesc={fmt(r['v_contact_m_s']/r['v_escape_m_s'], 6) if r['v_escape_m_s'] else 'N/A'}, "
            f"t_design={fmt(r['design_t_s'], 3)} s, t_actual={fmt(r['time_to_contact_s'], 3)} s, "
            f"method={r['time_to_contact_method']}"
        )

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump({"dir": os.path.abspath(args.dir), "rows": rows}, f, indent=2)
        print("\nJSON summary:", os.path.abspath(args.json_out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
