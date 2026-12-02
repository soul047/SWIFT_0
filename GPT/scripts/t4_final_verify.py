#!/usr/bin/env python3
"""T4 final verification (read-only).

Verifies the completed T4 R99 impact run:
  - SWIFT exit code and time_end
  - snapshot cadence and restart files
  - input SHA-256 invariants
  - mass / particle / MaterialID balance including boundary removals
  - removed-particle momentum, kinetic and internal energy
  - approximate potential energy of removed particles
  - escape classification (outward and unbound vs bound)

No file in the run directory is modified.
"""

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter

import h5py
import numpy as np

# ---- expected values (T4 R99, approved) --------------------------------
N0 = 118327
M0 = 6.077070236206055
MAT0 = {400: 82843, 402: 35484}
COMBINED_SHA = "af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28"
YAML_SHA = "cea49271295e7c195daa0c41836e7324a4266dd69bf72042976c12007ef6e7a2"
BINARY_SHA = "0b6c02127ae3bd52d7e129c6b0d3e290565fcff574ba08fae9d61d404869e19d"
TIME_END = 86400.0
SNAP_DT = 3600.0
G = 6.6743e-5  # SWIFT internal gravitational constant
EPS = 0.16  # Plummer-equivalent softening (code units)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_header(path):
    with h5py.File(path, "r") as f:
        h = f["Header"].attrs
        box = h["BoxSize"]
        box = [float(x) for x in np.atleast_1d(box)]
        if len(box) == 1:
            box *= 3
        return {
            "time": float(np.atleast_1d(h["Time"])[0]),
            "box": box,
            "n": int(np.sum(h["NumPart_Total"])),
        }


def read_part(path):
    with h5py.File(path, "r") as f:
        g = f["PartType0"]
        out = {
            "x": g["Coordinates"][:].astype(np.float64),
            "v": g["Velocities"][:].astype(np.float64),
            "m": g["Masses"][:].astype(np.float64),
            "mat": g["MaterialIDs"][:].astype(np.int64),
            "pid": g["ParticleIDs"][:].astype(np.int64),
            "u": g["InternalEnergies"][:].astype(np.float64),
            "phi": g["Potentials"][:].astype(np.float64),
        }
    out["n"] = len(out["m"])
    out["mass"] = float(out["m"].sum())
    out["ke"] = float(0.5 * np.sum(out["m"] * np.sum(out["v"] ** 2, axis=1)))
    out["eint"] = float(np.sum(out["m"] * out["u"]))
    out["epot"] = float(0.5 * np.sum(out["m"] * out["phi"]))
    out["mom"] = (out["m"][:, None] * out["v"]).sum(axis=0)
    out["com"] = (out["m"][:, None] * out["x"]).sum(axis=0) / out["mass"]
    out["vbulk"] = out["mom"] / out["mass"]
    out["mat_counts"] = {int(k): int(v) for k, v in Counter(out["mat"]).items()}
    out["finite"] = bool(
        np.isfinite(out["x"]).all()
        and np.isfinite(out["v"]).all()
        and np.isfinite(out["m"]).all()
        and np.isfinite(out["u"]).all()
        and np.isfinite(out["phi"]).all()
    )
    return out


def parse_statistics(path):
    rows = []
    with open(path, errors="replace") as f:
        for line in f:
            if line.lstrip().startswith("#"):
                continue
            tok = line.split()
            if len(tok) < 16:
                continue
            try:
                step = int(tok[0])
                vals = [float(x) for x in tok[1:16]]
            except ValueError:
                continue
            rows.append(
                {
                    "step": step,
                    "time": vals[0],
                    "mass": vals[3],
                    "e_kin": vals[12],
                    "e_int": vals[13],
                    "e_pot": vals[14],
                }
            )
    return rows


REMOVED_RE = re.compile(r"^## Removed particle:")


def parse_removed(log_path, box):
    rows = []
    with open(log_path, errors="replace") as f:
        lines = f.read().splitlines()
    for i, line in enumerate(lines[:-1]):
        if not REMOVED_RE.match(line):
            continue
        vals = [x.strip() for x in lines[i + 1].split(",")]
        if len(vals) < 14:
            continue
        try:
            rows.append(
                {
                    "id": int(vals[0]),
                    "x": np.array([float(vals[1]), float(vals[2]), float(vals[3])]),
                    "v": np.array([float(vals[4]), float(vals[5]), float(vals[6])]),
                    "m": float(vals[7]),
                    "u": float(vals[8]),
                    "p": float(vals[9]),
                    "rho": float(vals[10]),
                    "h": float(vals[11]),
                    "mat": int(vals[12]),
                    "t": float(vals[13]),
                }
            )
        except ValueError:
            continue
    if not rows:
        return {
            "n": 0,
            "unique": 0,
            "dup": 0,
            "mass": 0.0,
            "mat_counts": {},
            "mom": np.zeros(3),
            "ke": 0.0,
            "eint": 0.0,
            "t_min": None,
            "t_max": None,
            "faces": {},
            "outward_frac": None,
            "unbound_frac": None,
            "bound_mass_frac": None,
        }
    ids = [r["id"] for r in rows]
    faces = ["x_min", "y_min", "z_min", "x_max", "y_max", "z_max"]
    face_counts = Counter()
    for r in rows:
        d = [r["x"][0], r["x"][1], r["x"][2],
             box[0] - r["x"][0], box[1] - r["x"][1], box[2] - r["x"][2]]
        face_counts[faces[int(np.argmin(d))]] += 1
    return {
        "n": len(rows),
        "unique": len(set(ids)),
        "dup": len(ids) - len(set(ids)),
        "mass": float(sum(r["m"] for r in rows)),
        "mat_counts": {int(k): int(v) for k, v in Counter(r["mat"] for r in rows).items()},
        "mom": np.array([sum(r["m"] * r["v"][i] for r in rows) for i in range(3)]),
        "ke": float(sum(0.5 * r["m"] * np.dot(r["v"], r["v"]) for r in rows)),
        "eint": float(sum(r["m"] * r["u"] for r in rows)),
        "t_min": float(min(r["t"] for r in rows)),
        "t_max": float(max(r["t"] for r in rows)),
        "faces": dict(face_counts),
        "rows": rows,
    }


def potential_at(points, x, m):
    """Plummer-softened potential at points from masses x (code units)."""
    phi = np.zeros(len(points), dtype=np.float64)
    eps2 = EPS * EPS
    for start in range(0, len(points), 64):
        p = points[start:start + 64]
        dx = p[:, None, 0] - x[None, :, 0]
        dy = p[:, None, 1] - x[None, :, 1]
        dz = p[:, None, 2] - x[None, :, 2]
        r2 = dx * dx + dy * dy + dz * dz + eps2
        phi[start:start + len(p)] = -G * np.sum(m[None, :] / np.sqrt(r2), axis=1)
    return phi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--json-out", default="")
    ap.add_argument("--expect-snapshots", type=int, default=25)
    ap.add_argument("--tag", default="r99", help="file tag: r99 for T4-1, r99_box4 for T4-2")
    ap.add_argument("--yaml-sha", default=YAML_SHA)
    ap.add_argument("--combined-sha", default=COMBINED_SHA)
    ap.add_argument("--binary-sha", default=BINARY_SHA)
    ap.add_argument("--binary", default="/home/soulm/SWIFT/swift")
    args = ap.parse_args()

    run = args.run_dir
    log = os.path.join(run, "swift_run.log")
    stats_path = os.path.join(run, "statistics.txt")
    yaml_path = os.path.join(run, f"t4_impact_{args.tag}.yml")
    combined = os.path.join(run, f"t4_combined_{args.tag}.hdf5")
    binary = args.binary

    report = {"run_dir": run, "checks": [], "pass": 0, "fail": 0, "warn": 0}

    def check(name, ok, detail, level="PASS"):
        if ok:
            report["pass"] += 1
            status = "PASS"
        elif level == "WARN":
            report["warn"] += 1
            status = "WARN"
        else:
            report["fail"] += 1
            status = "FAIL"
        report["checks"].append({"name": name, "status": status, "detail": detail})
        print(f"{status} | {name} | {detail}")

    print("T4 final verification (read-only)")
    print("run:", run)

    # ---- inputs --------------------------------------------------------
    for name, path, expect in [
        ("YAML", yaml_path, args.yaml_sha),
        ("combined HDF5", combined, args.combined_sha),
        ("swift binary", binary, args.binary_sha),
    ]:
        if os.path.exists(path):
            got = sha256(path)
            check(f"{name} SHA-256", got == expect, got)
        else:
            check(f"{name} exists", False, path)

    # ---- log / exit ----------------------------------------------------
    log_text = open(log, errors="replace").read() if os.path.exists(log) else ""
    check("SWIFT_EXIT=0", "SWIFT_EXIT=0" in log_text,
          "found" if "SWIFT_EXIT=0" in log_text else "missing")
    check("main done", "main: done. Bye." in log_text,
          "found" if "main: done. Bye." in log_text else "missing")

    # ---- snapshots -----------------------------------------------------
    snap_dir = os.path.join(run, "snapshots")
    snaps = sorted(
        [f for f in os.listdir(snap_dir) if re.match(rf"t4_impact_{re.escape(args.tag)}_\d{{4}}\.hdf5$", f)]
    ) if os.path.isdir(snap_dir) else []
    headers = [read_header(os.path.join(snap_dir, f)) for f in snaps]
    times = [h["time"] for h in headers]
    check("snapshot count", len(snaps) == args.expect_snapshots,
          f"{len(snaps)} files (expected {args.expect_snapshots})")
    if times:
        cadence = np.diff(times)
        check("snapshot cadence", bool(np.allclose(cadence, SNAP_DT, atol=1e-3)),
              f"min={cadence.min():.3f} max={cadence.max():.3f}")
        check("snapshot final time", abs(times[-1] - TIME_END) < 1e-3, f"{times[-1]:.6f}")
    restarts = []
    rst_dir = os.path.join(run, "restart")
    if os.path.isdir(rst_dir):
        restarts = [f for f in os.listdir(rst_dir) if f.endswith(".rst")]
    check("restart file", len(restarts) >= 1, f"{len(restarts)} .rst files")

    # ---- statistics ----------------------------------------------------
    stats = parse_statistics(stats_path)
    check("statistics rows", len(stats) > 0, f"{len(stats)} rows")
    if stats:
        check("statistics final time", abs(stats[-1]["time"] - TIME_END) < 1e-3,
              f"{stats[-1]['time']:.6f}")
        s0, sf = stats[0], stats[-1]
        e0 = s0["e_kin"] + s0["e_int"] + s0["e_pot"]
        ef = sf["e_kin"] + sf["e_int"] + sf["e_pot"]
        report["stats"] = {
            "first": s0,
            "last": sf,
            "e_tot_first": e0,
            "e_tot_last": ef,
            "e_tot_rel": (ef - e0) / abs(e0) if e0 else None,
        }

    # ---- initial / final snapshots ------------------------------------
    ini = read_part(os.path.join(snap_dir, snaps[0]))
    fin = read_part(os.path.join(snap_dir, snaps[-1]))
    check("initial particle count", ini["n"] == N0, f"{ini['n']}")
    check("initial mass", abs(ini["mass"] - M0) < 1e-5, f"{ini['mass']:.9f}")
    check("initial MaterialID", ini["mat_counts"] == MAT0, str(ini["mat_counts"]))
    check("final finite", fin["finite"], "NaN/Inf absent" if fin["finite"] else "NaN/Inf found")

    # ---- removed particles --------------------------------------------
    rem = parse_removed(log, headers[0]["box"] if headers else ini["box"])
    check("removed IDs unique", rem["dup"] == 0,
          f"{rem['n']} events, {rem['dup']} duplicates")
    report["removed"] = {
        "n": rem["n"],
        "unique": rem["unique"],
        "dup": rem["dup"],
        "mass": rem["mass"],
        "mass_frac": rem["mass"] / ini["mass"],
        "mat_counts": rem["mat_counts"],
        "momentum": rem["mom"].tolist(),
        "ke": rem["ke"],
        "eint": rem["eint"],
        "t_min": rem["t_min"],
        "t_max": rem["t_max"],
        "faces": rem["faces"],
    }

    # ---- mass balance --------------------------------------------------
    dn = ini["n"] - (fin["n"] + rem["n"])
    dm = ini["mass"] - (fin["mass"] + rem["mass"])
    dm_rel = dm / ini["mass"]
    check("particle balance", dn == 0, f"N0 - (Nf + Nr) = {dn}")
    check("mass balance", abs(dm_rel) < 1e-6, f"rel = {dm_rel:.3e}")

    mat_bal = {}
    for mat, n0 in MAT0.items():
        nf = fin["mat_counts"].get(mat, 0)
        nr = rem["mat_counts"].get(mat, 0)
        mat_bal[mat] = {"initial": n0, "final": nf, "removed": nr, "residual": n0 - nf - nr}
        check(f"MaterialID {mat} balance", n0 == nf + nr,
              f"{nf} + {nr} = {nf + nr} (initial {n0})")
    report["balance"] = {
        "dn": dn,
        "dm": dm,
        "dm_rel": dm_rel,
        "material": mat_bal,
    }

    # ---- escape classification ----------------------------------------
    if rem["n"]:
        rows = rem["rows"]
        com = fin["com"]
        mtot = fin["mass"] + rem["mass"]
        unbound_mass = 0.0
        outward_mass = 0.0
        bound_mass = 0.0
        for r in rows:
            d = r["x"] - com
            rr = float(np.linalg.norm(d))
            vv = float(np.linalg.norm(r["v"]))
            vesc = float(np.sqrt(2.0 * G * mtot / rr)) if rr > 0 else 0.0
            vr = float(np.dot(d, r["v"]) / rr) if rr > 0 else 0.0
            if vr > 0:
                outward_mass += r["m"]
            if vv > vesc:
                unbound_mass += r["m"]
            else:
                bound_mass += r["m"]
        rem["unbound_frac"] = unbound_mass / rem["mass"]
        rem["outward_frac"] = outward_mass / rem["mass"]
        rem["bound_mass_frac"] = bound_mass / rem["mass"]
        report["removed"].update(
            {
                "unbound_mass_frac": rem["unbound_frac"],
                "outward_mass_frac": rem["outward_frac"],
                "bound_mass_frac": rem["bound_mass_frac"],
            }
        )
        check("removed mostly outward", rem["outward_frac"] > 0.9,
              f"{rem['outward_frac'] * 100:.1f}%")
        check("removed unbound fraction", rem["unbound_frac"] > 0.5,
              f"{rem['unbound_frac'] * 100:.1f}% (bound {rem['bound_mass_frac'] * 100:.1f}%)",
              level="WARN")

        # approximate potential energy of removed particles
        phi = potential_at(np.array([r["x"] for r in rows]), fin["x"], fin["m"])
        epot_rem = float(np.sum(np.array([r["m"] for r in rows]) * phi))
        report["removed"]["epot_approx"] = epot_rem

        # energy budget
        if stats:
            e0 = report["stats"]["e_tot_first"]
            ef = report["stats"]["e_tot_last"]
            escaped = rem["ke"] + rem["eint"] + epot_rem
            residual = (e0 - ef) - escaped
            rel = residual / abs(e0) if e0 else None
            report["energy_budget"] = {
                "e_tot_first": e0,
                "e_tot_last": ef,
                "delta_e_tot": ef - e0,
                "escaped_ke": rem["ke"],
                "escaped_eint": rem["eint"],
                "escaped_epot_approx": epot_rem,
                "escaped_total": escaped,
                "residual": residual,
                "residual_rel": rel,
            }
            check("energy budget closure", abs(rel) < 0.01 if rel is not None else False,
                  f"residual/E0 = {rel:.3e}" if rel is not None else "no E0", level="WARN")

    # ---- verdict -------------------------------------------------------
    eng_ok = report["fail"] == 0
    sci = "PASS"
    if rem["n"]:
        if rem["unbound_frac"] is not None and rem["unbound_frac"] < 0.5:
            sci = "FAIL"
        elif rem["unbound_frac"] is not None and rem["unbound_frac"] < 0.9:
            sci = "CONDITIONAL"
        if rem["mass"] / ini["mass"] > 0.01 and sci == "PASS":
            sci = "CONDITIONAL"
    report["verdict"] = {
        "engineering": "PASS" if eng_ok else "FAIL",
        "scientific": sci,
    }
    print("\n==== VERDICT ====")
    print("engineering:", report["verdict"]["engineering"])
    print("scientific :", report["verdict"]["scientific"])
    print(f"PASS={report['pass']} FAIL={report['fail']} WARN={report['warn']}")

    if args.json_out:
        def conv(o):
            if isinstance(o, (np.floating,)):
                return float(o)
            if isinstance(o, (np.integer,)):
                return int(o)
            if isinstance(o, np.ndarray):
                return o.tolist()
            raise TypeError(str(type(o)))
        with open(args.json_out, "w") as f:
            json.dump(report, f, indent=2, default=conv)
        print("json:", args.json_out)

    return 0 if eng_ok else 1


if __name__ == "__main__":
    sys.exit(main())
