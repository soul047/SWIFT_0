#!/usr/bin/env python3
"""T2: validate the proto-Earth / Theia impact initial conditions.

Read-only. Prints the body masses, centres of mass, relative orbit,
impact angle and (optionally) an ANEOS pressure consistency check.

Usage:
    python3 validate_t2_ic.py demo_impact_n50.hdf5
    python3 validate_t2_ic.py demo_impact_n50.hdf5 --eos-dir examples/Planetary/EoSTables

Requires h5py and numpy. The EOS check reproduces the bilinear
interpolation of SWIFT's src/equation_of_state/planetary/sesame.h.
"""
import argparse
import json

import numpy as np
import h5py

G = 6.67430e-11  # m^3 kg^-1 s^-2
M_E = 5.9724e24  # kg
R_E = 6.3710e6   # m


def load_ic(path):
    f = h5py.File(path, "r")
    p = f["PartType0"]
    hdr, units = f["Header"].attrs, f["Units"].attrs
    sc = lambda k: float(np.asarray(units[k]).reshape(-1)[0])
    u_m = sc("Unit mass in cgs (U_M)") * 1e-3
    u_l = sc("Unit length in cgs (U_L)") * 1e-2
    u_t = sc("Unit time in cgs (U_t)")
    u_v = u_l / u_t
    pos = (p["Coordinates"][()].astype(np.float64) - 0.5 * hdr["BoxSize"]) * u_l
    return dict(
        pos=pos,
        vel=p["Velocities"][()].astype(np.float64) * u_v,
        m=p["Masses"][()].astype(np.float64) * u_m,
        rho=p["Densities"][()].astype(np.float64) * (u_m / u_l ** 3),
        u=p["InternalEnergies"][()].astype(np.float64) * u_v ** 2,
        pres=p["Pressures"][()].astype(np.float64) * (u_m / (u_l * u_t ** 2)),
        mat=p["MaterialIDs"][()],
        flag_entropy=int(np.asarray(hdr["Flag_Entropy_ICs"]).reshape(-1)[0]),
        has_entropies="Entropies" in p,
    )


def com(p, m):
    return (m[:, None] * p).sum(0) / m.sum()


def metrics(d, n_t, r_t=1.000 * R_E, r_i=0.566 * R_E):
    pt, pi = d["pos"][:n_t], d["pos"][n_t:]
    vt, vi = d["vel"][:n_t], d["vel"][n_t:]
    mt, mi = d["m"][:n_t], d["m"][n_t:]
    ct, ci = com(pt, mt), com(pi, mi)
    dr, dv = ci - ct, com(vi, mi) - com(vt, mt)
    dist, vrel = np.linalg.norm(dr), np.linalg.norm(dv)
    m_tot = mt.sum() + mi.sum()
    h = np.linalg.norm(np.cross(dr, dv))
    r_c = r_t + r_i
    b = h / np.sqrt(2 * G * m_tot / r_c)
    q = h ** 2 / (2 * G * m_tot)

    # time to contact from RK4 integration of the relative motion
    r, v = dr.copy(), dv.copy()
    acc = lambda x: -G * m_tot * x / np.linalg.norm(x) ** 3
    dt, t = 0.5, 0.0
    while np.linalg.norm(r) > r_c and t < 20000:
        k1v, k1r = acc(r), v
        k2v, k2r = acc(r + 0.5 * dt * k1r), v + 0.5 * dt * k1v
        k3v, k3r = acc(r + 0.5 * dt * k2r), v + 0.5 * dt * k2v
        k4v, k4r = acc(r + dt * k3r), v + dt * k3v
        v, r = v + dt / 6 * (k1v + 2 * k2v + 2 * k3v + k4v), r + dt / 6 * (k1r + 2 * k2r + 2 * k3r + k4r)
        t += dt

    def frac(mids, mm):
        return {int(k): float(mm[mids == k].sum() / mm.sum()) for k in np.unique(mids)}

    return dict(
        n_target=int(n_t), n_impactor=int(d["m"].size - n_t),
        m_target_ME=float(mt.sum() / M_E), m_impactor_ME=float(mi.sum() / M_E),
        com_target_m=ct.tolist(), com_impactor_m=ci.tolist(),
        v_target_ms=com(vt, mt).tolist(), v_impactor_ms=com(vi, mi).tolist(),
        separation_m=float(dist), v_rel_ms=float(vrel),
        v_esc_at_d_ms=float(np.sqrt(2 * G * m_tot / dist)),
        time_to_contact_s=float(t), impact_parameter_m=float(b),
        b_over_Rcontact=float(b / r_c), impact_angle_deg=float(np.degrees(np.arcsin(b / r_c))),
        perihelion_m=float(q),
        v_contact_ms=float(np.sqrt(2 * G * m_tot / r_c)),
        frac_target=frac(d["mat"][:n_t], mt), frac_impactor=frac(d["mat"][n_t:], mi),
        flag_entropy=d["flag_entropy"], has_entropies=d["has_entropies"],
    )


def load_table(path):
    with open(path) as f:
        lines = [ln for ln in f if not ln.lstrip().startswith("#")]
    n_rho, n_T = map(int, lines[1].split())
    rho = np.array(lines[2].split(), dtype=np.float64)
    data = np.array([ln.split() for ln in lines[4:]], dtype=np.float64)
    u = data[:, 0].reshape(n_T, n_rho)
    p = data[:, 1].reshape(n_T, n_rho)
    for j in range(n_rho):  # enforce monotonic u in T, as SWIFT does
        for i in range(n_T - 1, 0, -1):
            if u[i, j] < u[i - 1, j]:
                u[i - 1, j] = u[i, j]
    return np.log(rho), np.log(u), p


def eos_error(d, mat_id, table_path):
    lrho, lu, pg = load_table(table_path)
    sel = d["mat"] == mat_id
    lr, lv = np.log(d["rho"][sel]), np.log(d["u"][sel])
    ir = np.clip(np.searchsorted(lrho, lr) - 1, 0, lrho.size - 2)
    iu1 = np.array([np.searchsorted(lu[:, k], x) - 1 for k, x in zip(ir, lv)])
    iu2 = np.array([np.searchsorted(lu[:, k], x) - 1 for k, x in zip(ir + 1, lv)])
    iu1 = np.clip(iu1, 0, lu.shape[0] - 2)
    iu2 = np.clip(iu2, 0, lu.shape[0] - 2)
    k = np.arange(lr.size)
    tr = (lr - lrho[ir]) / (lrho[ir + 1] - lrho[ir])
    t1 = (lv - lu[iu1, ir]) / (lu[iu1 + 1, ir] - lu[iu1, ir])
    t2 = (lv - lu[iu2, ir + 1]) / (lu[iu2 + 1, ir + 1] - lu[iu2, ir + 1])
    p1, p2 = pg[iu1, ir], pg[iu1 + 1, ir]
    p3, p4 = pg[iu2, ir + 1], pg[iu2 + 1, ir + 1]
    p_int = (p1 + t1 * (p2 - p1)) * (1 - tr) + (p3 + t2 * (p4 - p3)) * tr
    err = np.abs(p_int - d["pres"][sel]) / d["pres"][sel]
    return dict(n=int(sel.sum()), median=float(np.median(err)), p99=float(np.percentile(err, 99)), max=float(err.max()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ic")
    ap.add_argument("--eos-dir", default=None)
    ap.add_argument("--split-index", type=int, default=None)
    args = ap.parse_args()

    d = load_ic(args.ic)
    n_t = args.split_index if args.split_index else int(np.argmax(np.abs(np.diff(d["pos"][:, 0])))) + 1
    out = metrics(d, n_t)
    if args.eos_dir:
        out["eos"] = {}
        for mid, name in [(400, "ANEOS_forsterite_S19.txt"), (402, "ANEOS_Fe85Si15_S20.txt")]:
            out["eos"][str(mid)] = eos_error(d, mid, f"{args.eos_dir}/{name}")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
