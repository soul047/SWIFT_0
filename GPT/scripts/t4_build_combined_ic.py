#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
T4 combined initial-condition builder (DRAFT).

Reads two T10 settling snapshots (target + impactor), converts SWIFT output
field names to SWIFT input field names, places the bodies on a WoMa impact
trajectory in their common centre-of-mass frame, renumbers only the impactor
ParticleIDs, and writes a new HDF5 file.

Safety defaults
---------------
* Dry-run is the default.  Nothing is written unless --write is given.
* --write additionally requires --accept-unconfirmed because the impact
  geometry (45 deg, 1 v_esc, 3600 s, R99) is NOT yet an approved T4 condition.
* Existing output files are never overwritten.
* Input files are opened read-only and are never modified.

This script does not run SWIFT and does not modify T10 outputs.
"""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import h5py

G_CGS = 6.67430e-8  # cm^3 g^-1 s^-2 (only used for reporting; WoMa does geometry)

REQUIRED_FIELDS = (
    "Coordinates",
    "Velocities",
    "Masses",
    "SmoothingLength",
    "InternalEnergy",
    "ParticleIDs",
    "MaterialIDs",
)
# SWIFT output name -> SWIFT input name.
RENAME = {
    "SmoothingLengths": "SmoothingLength",
    "InternalEnergies": "InternalEnergy",
    "Densities": "Density",
}
# Fields that SWIFT's Planetary IC reader consumes (for report only).
SWIFT_INPUT_FIELDS = (
    "Coordinates",
    "Velocities",
    "Masses",
    "SmoothingLength",
    "InternalEnergy",
    "ParticleIDs",
    "MaterialIDs",
    "Density",
    "Entropies",
)
UNIT_KEYS = (
    "Unit length in cgs (U_L)",
    "Unit mass in cgs (U_M)",
    "Unit time in cgs (U_t)",
    "Unit current in cgs (U_I)",
    "Unit temperature in cgs (U_T)",
)
HEADER_REQUIRED = (
    "BoxSize",
    "NumPart_Total",
    "NumPart_Total_HighWord",
    "Flag_Entropy_ICs",
)


class ConversionError(Exception):
    pass


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def attr_scalar(value):
    a = np.asarray(value)
    if a.size == 0:
        raise ConversionError("empty HDF5 attribute")
    return a.reshape(-1)[0]


def read_units(f, path):
    if "Units" not in f:
        raise ConversionError(f"{path}: /Units group missing")
    units = {}
    for k in UNIT_KEYS:
        if k not in f["Units"].attrs:
            raise ConversionError(f"{path}: Units attr missing: {k}")
        units[k] = float(attr_scalar(f["Units"].attrs[k]))
    for k, v in units.items():
        if not np.isfinite(v) or v <= 0:
            raise ConversionError(f"{path}: invalid unit {k}={v}")
    return units


def read_header(f, path):
    if "Header" not in f:
        raise ConversionError(f"{path}: /Header group missing")
    header = {k: f["Header"].attrs[k] for k in f["Header"].attrs}
    for k in HEADER_REQUIRED:
        if k not in header:
            raise ConversionError(f"{path}: Header attr missing: {k}")
    return header


def read_body(path):
    if not os.path.isfile(path):
        raise ConversionError(f"input not found: {path}")
    with h5py.File(path, "r") as f:
        if "PartType0" not in f:
            raise ConversionError(f"{path}: /PartType0 group missing")
        units = read_units(f, path)
        header = read_header(f, path)
        grp = f["PartType0"]
        names = list(grp.keys())
        if not names:
            raise ConversionError(f"{path}: PartType0 has no datasets")
        raw = {}
        for name in names:
            ds = grp[name]
            if not isinstance(ds, h5py.Dataset):
                raise ConversionError(f"{path}: PartType0/{name} is not a dataset")
            raw[name] = ds[...]
        runtime_pars = {}
        if "RuntimePars" in f:
            runtime_pars = {k: f["RuntimePars"].attrs[k] for k in f["RuntimePars"].attrs}
    n = int(raw["Coordinates"].shape[0]) if "Coordinates" in raw else -1
    if n <= 0:
        raise ConversionError(f"{path}: Coordinates missing or empty")
    for name, arr in raw.items():
        if arr.ndim == 0 or arr.shape[0] != n:
            raise ConversionError(
                f"{path}: dataset {name} first dimension {arr.shape} != N={n}"
            )
    return {
        "path": path,
        "units": units,
        "header": header,
        "runtime_pars": runtime_pars,
        "raw": raw,
        "n": n,
    }


def pick_field(body, singular, plural, required=True):
    raw = body["raw"]
    if singular == plural:
        if singular in raw:
            return np.asarray(raw[singular]), singular
        if required:
            raise ConversionError(f"{body['path']}: missing {singular}")
        return None, None
    if singular in raw and plural in raw:
        raise ConversionError(
            f"{body['path']}: both {singular} and {plural} exist; ambiguous"
        )
    if singular in raw:
        return np.asarray(raw[singular]), singular
    if plural in raw:
        return np.asarray(raw[plural]), plural
    if required:
        raise ConversionError(f"{body['path']}: missing {singular}/{plural}")
    return None, None


def as_float(arr, name, path, ndim):
    a = np.asarray(arr)
    if a.ndim != ndim:
        raise ConversionError(f"{path}: {name} must be {ndim}D, got {a.ndim}D")
    a = a.astype(np.float64, copy=False)
    if not np.all(np.isfinite(a)):
        raise ConversionError(f"{path}: {name} contains NaN/Inf")
    return a


def validate_and_normalise(body):
    path = body["path"]
    raw = body["raw"]
    coords, _ = pick_field(body, "Coordinates", "Coordinates")
    vel, _ = pick_field(body, "Velocities", "Velocities")
    mass, _ = pick_field(body, "Masses", "Masses")
    h, _ = pick_field(body, "SmoothingLength", "SmoothingLengths")
    u, _ = pick_field(body, "InternalEnergy", "InternalEnergies")
    pid, _ = pick_field(body, "ParticleIDs", "ParticleIDs")
    mat, _ = pick_field(body, "MaterialIDs", "MaterialIDs")

    coords = as_float(coords, "Coordinates", path, 2)
    vel = as_float(vel, "Velocities", path, 2)
    if coords.shape[1] != 3 or vel.shape[1] != 3:
        raise ConversionError(f"{path}: Coordinates/Velocities must be (N,3)")
    mass = as_float(mass, "Masses", path, 1)
    h = as_float(h, "SmoothingLength", path, 1)
    u = as_float(u, "InternalEnergy", path, 1)
    if np.any(mass <= 0):
        raise ConversionError(f"{path}: non-positive Masses")
    if np.any(h <= 0):
        raise ConversionError(f"{path}: non-positive SmoothingLength")
    if np.any(u < 0):
        raise ConversionError(f"{path}: negative InternalEnergy")

    pid = np.asarray(pid)
    if pid.ndim != 1 or pid.shape[0] != body["n"]:
        raise ConversionError(f"{path}: ParticleIDs shape mismatch")
    if not np.issubdtype(pid.dtype, np.integer):
        raise ConversionError(f"{path}: ParticleIDs must be integer")
    pid = pid.astype(np.uint64, copy=False)
    if len(np.unique(pid)) != len(pid):
        raise ConversionError(f"{path}: duplicate ParticleIDs within body")
    if np.any(pid > np.iinfo(np.uint64).max - 1):
        raise ConversionError(f"{path}: ParticleID overflow")

    mat = np.asarray(mat)
    if mat.ndim != 1 or mat.shape[0] != body["n"]:
        raise ConversionError(f"{path}: MaterialIDs shape mismatch")
    if not np.issubdtype(mat.dtype, np.integer):
        raise ConversionError(f"{path}: MaterialIDs must be integer")
    mat = mat.astype(np.int32, copy=False)
    if np.any(mat < 0):
        raise ConversionError(f"{path}: negative MaterialIDs")

    ent, ent_name = pick_field(body, "Entropies", "Entropies", required=False)
    if ent is not None:
        ent = as_float(ent, "Entropies", path, 1)

    out = dict(body)
    out.update(
        {
            "coords": coords,
            "vel": vel,
            "mass": mass,
            "h": h,
            "u": u,
            "pid": pid,
            "mat": mat,
            "ent": ent,
            "ent_name": ent_name,
        }
    )
    return out


def check_units(target, impactor):
    for k in UNIT_KEYS:
        a = target["units"][k]
        b = impactor["units"][k]
        if not np.isclose(a, b, rtol=1e-12, atol=0.0):
            raise ConversionError(
                f"Units mismatch {k}: target={a:.16e} impactor={b:.16e}"
            )


def check_header(target, impactor):
    tflag = int(np.asarray(target["header"]["Flag_Entropy_ICs"]).reshape(-1)[0])
    iflag = int(np.asarray(impactor["header"]["Flag_Entropy_ICs"]).reshape(-1)[0])
    if tflag != iflag:
        raise ConversionError(
            f"Flag_Entropy_ICs mismatch: target={tflag} impactor={iflag}"
        )
    if tflag not in (0, 1):
        raise ConversionError(f"Flag_Entropy_ICs must be 0 or 1, got {tflag}")
    for body in (target, impactor):
        nt = np.asarray(body["header"]["NumPart_Total"]).reshape(-1)
        if nt.size < 1:
            raise ConversionError(f"{body['path']}: empty NumPart_Total")
        if int(nt[0]) != body["n"]:
            raise ConversionError(
                f"{body['path']}: Header NumPart_Total[0]={nt[0]} != N={body['n']}"
            )
        if np.any(nt[1:] != 0):
            raise ConversionError(f"{body['path']}: non-zero non-gas NumPart_Total")
        box = np.asarray(body["header"]["BoxSize"]).reshape(-1)
        if box.size < 1 or not np.all(np.isfinite(box.astype(float))):
            raise ConversionError(f"{body['path']}: invalid BoxSize")
        if np.any(box.astype(float) < 0):
            raise ConversionError(f"{body['path']}: negative BoxSize")
        mt = body["header"].get("MassTable")
        if mt is not None:
            mt = np.asarray(mt).reshape(-1)
            if mt.size and float(mt[0]) != 0.0:
                raise ConversionError(
                    f"{body['path']}: MassTable[0]={mt[0]} (must be 0 for explicit Masses)"
                )
        if "PeriodicBoundariesOn" in body["runtime_pars"]:
            periodic = int(
                np.asarray(body["runtime_pars"]["PeriodicBoundariesOn"]).reshape(-1)[0]
            )
            if periodic != 0:
                raise ConversionError(
                    f"{body['path']}: PeriodicBoundariesOn={periodic} (T4 requires 0)"
                )
    return tflag


def mass_weighted_com(coords, vel, mass):
    m = mass.astype(np.float64)
    mt = float(m.sum())
    return (
        np.einsum("ij,i->j", coords, m) / mt,
        np.einsum("ij,i->j", vel, m) / mt,
        mt,
    )


def radius_enclosing(coords, mass, frac):
    """Radius enclosing a mass fraction, measured from the mass-weighted COM."""
    com, _, mt = mass_weighted_com(coords, np.zeros_like(coords), mass)
    r = np.linalg.norm(coords - com, axis=1)
    order = np.argsort(r)
    cum = np.cumsum(mass[order].astype(np.float64))
    target = frac * mt
    idx = int(np.searchsorted(cum, target, side="left"))
    idx = min(idx, len(r) - 1)
    return float(r[order][idx]), com, float(r.max())


def fmt_vec(v):
    return "[" + ", ".join(f"{x:.9e}" for x in np.asarray(v).reshape(-1)) + "]"


def si_velocity_to_code(v_si, unit_length_cgs, unit_time_s):
    """Convert SI m/s to SWIFT code velocity.

    SWIFT code velocity is U_L/U_t in cm/s.  A velocity in m/s therefore
    becomes:  v_code = v_SI * 100 [cm/m] * U_t / U_L.
    The factor 100 is essential; omitting it makes all bulk velocities 100x
    too small (E-048).
    """
    v = np.asarray(v_si, dtype=float) * 100.0 * float(unit_time_s) / float(unit_length_cgs)
    return float(v) if v.ndim == 0 else v


def build(target, impactor, args):
    check_units(target, impactor)
    flag = check_header(target, impactor)
    if flag == 1:
        if target["ent"] is None or impactor["ent"] is None:
            raise ConversionError("Flag_Entropy_ICs=1 but Entropies missing")
    elif target["ent"] is None or impactor["ent"] is None:
        print("INFO: Entropies absent (Flag_Entropy_ICs=0); continuing", file=sys.stderr)

    if args.radius_mode == "r99":
        frac = 0.99
    elif args.radius_mode == "r90":
        frac = 0.90
    elif args.radius_mode == "r50":
        frac = 0.50
    elif args.radius_mode == "rmax":
        frac = 1.0
    else:
        raise ConversionError(f"unknown radius mode {args.radius_mode}")

    rt, com_t, rmax_t = radius_enclosing(target["coords"], target["mass"], frac)
    ri, com_i, rmax_i = radius_enclosing(impactor["coords"], impactor["mass"], frac)
    _, vcom_t, mt = mass_weighted_com(target["coords"], target["vel"], target["mass"])
    _, vcom_i, mi = mass_weighted_com(impactor["coords"], impactor["vel"], impactor["mass"])

    ul = target["units"]["Unit length in cgs (U_L)"]
    um = target["units"]["Unit mass in cgs (U_M)"]
    ut = target["units"]["Unit time in cgs (U_t)"]
    # SI for WoMa: m, kg, s.
    mt_kg = mt * um / 1000.0
    mi_kg = mi * um / 1000.0
    rt_m = rt * ul / 100.0
    ri_m = ri * ul / 100.0

    try:
        import woma
    except Exception as exc:
        raise ConversionError(f"cannot import woma: {exc}")
    if not hasattr(woma, "impact_pos_vel_b_v_c_t"):
        raise ConversionError("woma.impact_pos_vel_b_v_c_t not found")

    pos_i_rel, vel_i_rel = woma.impact_pos_vel_b_v_c_t(
        b=np.sin(np.radians(args.impact_angle_deg)),
        v_c=args.v_contact_vesc,
        t=args.time_to_contact_s,
        R_t=rt_m,
        R_i=ri_m,
        M_t=mt_kg,
        M_i=mi_kg,
        units_b="b",
        units_v_c="v_esc",
    )
    pos_i_rel = np.asarray(pos_i_rel, dtype=np.float64).reshape(3)
    vel_i_rel = np.asarray(vel_i_rel, dtype=np.float64).reshape(3)
    # Convert impactor-relative-to-target SI vectors to code units.
    pos_i_rel_code = pos_i_rel / (ul / 100.0)
    # WoMa returns SI m/s.  Convert m -> cm (x100) before dividing by the
    # SWIFT code velocity unit U_L/U_t (cm/s).  See E-048.
    vel_i_rel_code = si_velocity_to_code(vel_i_rel, ul, ut)

    mtot = mt + mi
    # Target at rest at origin, impactor at pos_i_rel. Shift to COM.
    pcom = mi * pos_i_rel_code / mtot
    vcom = mi * vel_i_rel_code / mtot
    place_t = -pcom
    place_i = pos_i_rel_code - pcom
    bvel_t = -vcom
    bvel_i = vel_i_rel_code - vcom

    x_t = target["coords"] - com_t + place_t
    x_i = impactor["coords"] - com_i + place_i
    v_t = target["vel"] - vcom_t + bvel_t
    v_i = impactor["vel"] - vcom_i + bvel_i

    # Domain: positive box, all particles inside [0, box].  BoxSize is a
    # numerical domain bound, not an impact parameter.
    all_x = np.vstack([x_t, x_i])
    lo = all_x.min(axis=0)
    hi = all_x.max(axis=0)
    max_abs = float(np.max(np.abs(all_x)))
    margin = 0.05 * max(rmax_t, rmax_i)
    box_from_particles = 2.0 * (max_abs + margin)
    boxes = []
    for body in (target, impactor):
        b = np.asarray(body["header"]["BoxSize"]).reshape(-1).astype(float)
        boxes.append(float(np.max(b)))
    box = max([box_from_particles] + boxes)
    box_override = getattr(args, "box_size_code", None)
    if box_override is not None:
        if not np.isfinite(box_override) or box_override <= 0:
            raise ConversionError("--box-size-code must be finite and positive")
        box = max(box, float(box_override))
    if not np.isfinite(box) or box <= 0:
        raise ConversionError("computed BoxSize is not positive")
    shift = box / 2.0
    x_t += shift
    x_i += shift

    # Global IDs: preserve target, renumber impactor deterministically.
    pid_t = target["pid"].copy()
    start = int(pid_t.max()) + 1
    if start + impactor["n"] - 1 > np.iinfo(np.uint64).max:
        raise ConversionError("impactor ID range overflows uint64")
    pid_i = np.arange(start, start + impactor["n"], dtype=np.uint64)

    # Fields: concatenate in target, impactor order.  Rename known output
    # fields; preserve every other dataset as passthrough.
    fields = {}
    provenance = {}
    chunks = {}
    for body in (target, impactor):
        for name, arr in body["raw"].items():
            out_name = RENAME.get(name, name)
            if name == "ParticleIDs":
                data = pid_t if body is target else pid_i
            else:
                data = np.asarray(arr)
            chunks.setdefault(out_name, []).append(data)
            provenance[out_name] = name
    for out_name, parts in chunks.items():
        if len(parts) != 2:
            raise ConversionError(f"output field {out_name} not present in both bodies")
        fields[out_name] = np.concatenate(parts, axis=0)

    # Enforce SWIFT input dtypes for the required fields.
    fields["Coordinates"] = np.vstack([x_t, x_i]).astype(np.float64, copy=False)
    fields["Velocities"] = np.vstack([v_t, v_i]).astype(np.float32, copy=False)
    for name in ("Masses", "SmoothingLength", "InternalEnergy"):
        fields[name] = fields[name].astype(np.float32, copy=False)
    fields["ParticleIDs"] = np.concatenate([pid_t, pid_i]).astype(np.uint64, copy=False)
    fields["MaterialIDs"] = fields["MaterialIDs"].astype(np.int32, copy=False)
    if "Entropies" in fields:
        fields["Entropies"] = fields["Entropies"].astype(np.float32, copy=False)
    if "Density" in fields:
        fields["Density"] = fields["Density"].astype(np.float32, copy=False)

    n = target["n"] + impactor["n"]
    for name, arr in fields.items():
        if arr.ndim == 0 or arr.shape[0] != n:
            raise ConversionError(f"output field {name} shape {arr.shape} != ({n},...)")
        if np.issubdtype(arr.dtype, np.floating) and not np.all(np.isfinite(arr)):
            raise ConversionError(f"output field {name} has NaN/Inf")

    # Conservation / geometry checks on the transformed arrays.
    total_mass = float(fields["Masses"].sum(dtype=np.float64))
    com_out, p_out, _ = mass_weighted_com(
        fields["Coordinates"], fields["Velocities"], fields["Masses"]
    )
    com_rel = com_out - shift
    p_norm = float(np.linalg.norm(p_out))
    m_scale = float(fields["Masses"].sum(dtype=np.float64))
    v_scale = float(np.sqrt(np.mean(np.sum(fields["Velocities"].astype(np.float64) ** 2, axis=1))))
    if np.linalg.norm(com_rel) > 1e-9 * max(1.0, box):
        raise ConversionError(f"output COM not at box centre: {fmt_vec(com_rel)}")
    # Velocities are stored as float32, so the zero-momentum check must allow
    # for float32 round-off, not only float64 arithmetic.
    p_tol = 100.0 * np.finfo(np.float32).eps * max(1.0, m_scale * v_scale)
    if p_norm > p_tol:
        raise ConversionError(f"output momentum not zero: {p_norm:.6e}")

    # Overlap before renumbering.
    overlap = int(np.intersect1d(target["pid"], impactor["pid"], assume_unique=True).size)
    all_ids = fields["ParticleIDs"]
    if len(np.unique(all_ids)) != n:
        raise ConversionError("global ParticleIDs are not unique after renumbering")

    report = {
        "status": "DRY-RUN" if not args.write else "WRITTEN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "target": {"path": os.path.abspath(target["path"]), "sha256": sha256_file(target["path"]), "n": target["n"]},
            "impactor": {"path": os.path.abspath(impactor["path"]), "sha256": sha256_file(impactor["path"]), "n": impactor["n"]},
        },
        "output": os.path.abspath(args.output),
        "n_total": n,
        "mass_total_code": total_mass,
        "mass_target_code": mt,
        "mass_impactor_code": mi,
        "com_code": fmt_vec(com_out),
        "com_relative_to_box_centre": fmt_vec(com_rel),
        "momentum_code": fmt_vec(p_out),
        "momentum_norm": p_norm,
        "particle_id": {
            "target_preserved": True,
            "target_min": int(pid_t.min()),
            "target_max": int(pid_t.max()),
            "impactor_old_min": int(impactor["pid"].min()),
            "impactor_old_max": int(impactor["pid"].max()),
            "impactor_new_min": int(pid_i.min()),
            "impactor_new_max": int(pid_i.max()),
            "overlap_before": overlap,
            "global_unique": True,
            "strategy": "target IDs unchanged; impactor = max(target)+1 + arange(N_i)",
        },
        "header": {
            "flag_entropy_ics": flag,
            "box_size_code": box,
            "box_size_km": box * ul / 1e5,
            "box_size_override_code": box_override,
            "box_size_source": (
                "max(2*(max|x|+5%Rmax), max input BoxSize, --box-size-code)"
                if box_override is not None
                else "max(2*(max|x|+5%Rmax), max input BoxSize)"
            ),
            "num_part_total": int(n),
            "periodic": int(np.asarray(target["runtime_pars"].get("PeriodicBoundariesOn", 0)).reshape(-1)[0]),
        },
        "domain_check": {
            "coords_min_code": fmt_vec(np.min(np.vstack([x_t, x_i]), axis=0)),
            "coords_max_code": fmt_vec(np.max(np.vstack([x_t, x_i]), axis=0)),
            "all_particles_inside_box": bool(
                np.all(x_t >= 0) and np.all(x_t <= box)
                and np.all(x_i >= 0) and np.all(x_i <= box)
            ),
            "com_distance_from_centre_code": float(np.linalg.norm(com_rel)),
            "max_abs_before_shift_code": max_abs,
        },
        "units": target["units"],
        "radii_code": {
            "target": {"mode": args.radius_mode, "r_enclosing": rt, "r_max": rmax_t},
            "impactor": {"mode": args.radius_mode, "r_enclosing": ri, "r_max": rmax_i},
        },
        "geometry_assumptions_unconfirmed": {
            "impact_angle_deg": args.impact_angle_deg,
            "impact_parameter_b": float(np.sin(np.radians(args.impact_angle_deg))),
            "v_contact_vesc": args.v_contact_vesc,
            "time_to_contact_s": args.time_to_contact_s,
            "radius_mode": args.radius_mode,
            "note": "NOT approved T4 conditions; for design regression only",
        },
        "geometry_code": {
            "target_place": fmt_vec(place_t),
            "impactor_place": fmt_vec(place_i),
            "target_bulk_vel": fmt_vec(bvel_t),
            "impactor_bulk_vel": fmt_vec(bvel_i),
            "r0_code": float(np.linalg.norm(pos_i_rel_code)),
            "v_rel_code": float(np.linalg.norm(vel_i_rel_code)),
        },
        "velocity_conversion": {
            "woma_velocity_si_m_s": fmt_vec(vel_i_rel),
            "code_velocity_unit_cm_s": ul / ut,
            "si_m_s_to_code_factor": 100.0 * ut / ul,
            "formula": "v_code = v_SI[m/s] * 100[cm/m] * U_t / U_L",
            "note": "WoMa returns SI m/s; missing the 100 cm/m factor caused E-048",
        },
        "fields": {k: {"source": provenance[k], "dtype": str(v.dtype), "shape": list(v.shape)} for k, v in fields.items()},
        "swift_input_fields_present": [k for k in SWIFT_INPUT_FIELDS if k in fields],
        "material_id_counts": {str(int(k)): int(v) for k, v in zip(*np.unique(fields["MaterialIDs"], return_counts=True))},
    }
    return fields, report, box, flag


def write_output(path, fields, header, units, runtime_pars, box, flag, n):
    parent = os.path.dirname(os.path.abspath(path)) or "."
    if not os.path.isdir(parent):
        raise ConversionError(f"output parent directory does not exist: {parent}")
    if os.path.exists(path):
        raise ConversionError(f"refusing to overwrite existing output: {path}")
    tmp = path + f".tmp.{os.getpid()}"
    if os.path.exists(tmp):
        raise ConversionError(f"temporary path exists: {tmp}")
    try:
        with h5py.File(tmp, "w") as f:
            hg = f.create_group("Header")
            for k, v in header.items():
                hg.attrs[k] = v
            # Update counts, box, time.
            npt = np.asarray(header["NumPart_Total"]).reshape(-1).copy()
            npt[:] = 0
            npt[0] = n
            hg.attrs["NumPart_Total"] = npt
            nph = np.asarray(header["NumPart_Total_HighWord"]).reshape(-1).copy()
            nph[:] = 0
            hg.attrs["NumPart_Total_HighWord"] = nph
            if "NumPart_ThisFile" in header:
                ntf = np.asarray(header["NumPart_ThisFile"]).reshape(-1).copy()
                ntf[:] = 0
                ntf[0] = n
                hg.attrs["NumPart_ThisFile"] = ntf
            hg.attrs["BoxSize"] = np.array([box, box, box], dtype=np.float64)
            hg.attrs["NumFilesPerSnapshot"] = np.array([1], dtype=np.int32)
            hg.attrs["Time"] = np.array([0.0], dtype=np.float64)
            hg.attrs["Flag_Entropy_ICs"] = np.asarray(header["Flag_Entropy_ICs"])
            ug = f.create_group("Units")
            for k, v in units.items():
                ug.attrs[k] = v
            if runtime_pars:
                rg = f.create_group("RuntimePars")
                for k, v in runtime_pars.items():
                    rg.attrs[k] = v
            pg = f.create_group("PartType0")
            for name, arr in fields.items():
                pg.create_dataset(
                    name,
                    data=arr,
                    compression="gzip",
                    compression_opts=4,
                    shuffle=True,
                )
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def parse_args(argv):
    p = argparse.ArgumentParser(description="T4 combined IC builder (draft)")
    p.add_argument("--target", required=True, help="T10 target snapshot HDF5")
    p.add_argument("--impactor", required=True, help="T10 impactor snapshot HDF5")
    p.add_argument("--output", required=True, help="new combined HDF5 path")
    p.add_argument("--write", action="store_true", help="write output (default: dry-run)")
    p.add_argument(
        "--accept-unconfirmed",
        action="store_true",
        help="required with --write; acknowledges unapproved impact geometry",
    )
    p.add_argument("--impact-angle-deg", type=float, default=45.0)
    p.add_argument("--v-contact-vesc", type=float, default=1.0)
    p.add_argument("--time-to-contact-s", type=float, default=3600.0)
    p.add_argument("--radius-mode", choices=("r99", "r90", "r50", "rmax"), default="r99")
    p.add_argument(
        "--box-size-code",
        type=float,
        default=None,
        help="optional minimum BoxSize in code units (T4-2 domain enlargement)",
    )
    p.add_argument("--json-report", default=None)
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        if args.write and not args.accept_unconfirmed:
            raise ConversionError(
                "--write requires --accept-unconfirmed (T4 impact geometry is not approved)"
            )
        if args.write and os.path.exists(args.output):
            raise ConversionError(f"refusing to overwrite existing output: {args.output}")
        if args.write and os.path.abspath(args.output) in (
            os.path.abspath(args.target),
            os.path.abspath(args.impactor),
        ):
            raise ConversionError("output must differ from both inputs")

        target = validate_and_normalise(read_body(args.target))
        impactor = validate_and_normalise(read_body(args.impactor))
        fields, report, box, flag = build(target, impactor, args)

        if args.write:
            write_output(
                args.output,
                fields,
                target["header"],
                target["units"],
                target["runtime_pars"],
                box,
                flag,
                report["n_total"],
            )
            report["output_sha256"] = sha256_file(args.output)
            report["output_size_bytes"] = os.path.getsize(args.output)

        print(json.dumps(report, indent=2, ensure_ascii=False))
        if args.json_report:
            with open(args.json_report, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
                f.write("\n")
        if not args.write:
            print("DRY-RUN: no output written", file=sys.stderr)
        return 0
    except ConversionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
