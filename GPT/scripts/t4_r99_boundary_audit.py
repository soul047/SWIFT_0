#!/usr/bin/env python3
"""T4 R99 boundary audit: read-only analysis of T10 target/impactor HDF5.

This script does not modify the input files. It reads PartType0 and Units,
computes the mass-weighted R50/R90/R99/Rmax, then characterises the outer 1%
(r > R99): mass, density, MaterialID, ParticleID, velocity, gravitational
boundness, smoothing lengths, local nearest-neighbour spacing, and a radial
density profile. It writes a JSON report and a short stdout summary.

Boundness definitions
---------------------
potential (primary):
    E_spec = 0.5 * |v - v_com|^2 + Phi
    bound if E_spec < 0.
    Phi is the HDF5 Potentials field converted to J/kg.
    This is gravitational boundness only; it does not include internal
    energy, pressure support, or the numerical floor.

pointmass (secondary, spherical proxy):
    E_pm = 0.5 * |v - v_com|^2 - G * M_enc(<r) / r
    bound if E_pm < 0.
    M_enc is the cumulative mass inside r. This is approximate for a
    non-spherical body and is reported for comparison only.

No direct SEAGen collar flag exists in the HDF5 fields used here. The script
reports ProgenitorParticleIDs/SplitCounts proxies and a low-density heuristic,
but marks collar membership as NOT_AVAILABLE unless a future field provides it.
"""

import argparse
import datetime as _dt
import hashlib
import json
import math
import os
import sys

import numpy as np

try:
    import h5py
except Exception as exc:  # pragma: no cover
    print(f"ERROR: h5py import failed: {exc}", file=sys.stderr)
    sys.exit(2)

G_SI = 6.67430e-11
M_EARTH_KG = 5.9722e24
SCRIPT_VERSION = "2026-12-02.3"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def as_float_array(ds, n, name, required=False):
    if ds is None:
        if required:
            raise RuntimeError(f"missing required dataset PartType0/{name}")
        return None
    a = np.asarray(ds, dtype=np.float64)
    if a.ndim == 2 and a.shape[1] == 1:
        a = a[:, 0]
    if a.ndim != 1 or a.shape[0] != n:
        raise RuntimeError(f"PartType0/{name}: shape {a.shape} != ({n},)")
    return a


def as_int_array(ds, n, name, required=False):
    if ds is None:
        if required:
            raise RuntimeError(f"missing required dataset PartType0/{name}")
        return None
    a = np.asarray(ds)
    if a.ndim == 2 and a.shape[1] == 1:
        a = a[:, 0]
    if a.ndim != 1 or a.shape[0] != n:
        raise RuntimeError(f"PartType0/{name}: shape {a.shape} != ({n},)")
    return a


def as_vec3(ds, n, name):
    if ds is None:
        raise RuntimeError(f"missing required dataset PartType0/{name}")
    a = np.asarray(ds, dtype=np.float64)
    if a.shape != (n, 3):
        raise RuntimeError(f"PartType0/{name}: shape {a.shape} != ({n}, 3)")
    return a


def unit_float(f, name):
    if "Units" not in f:
        raise RuntimeError("/Units group missing")
    if name not in f["Units"].attrs:
        raise RuntimeError(f"/Units attr missing: {name}")
    return float(np.asarray(f["Units"].attrs[name]).reshape(-1)[0])


def stats(a, prefix="", unit=""):
    """Return a JSON-safe summary of a 1-D array."""
    if a is None:
        return {"status": "NOT_AVAILABLE"}
    a = np.asarray(a, dtype=np.float64)
    a = a[np.isfinite(a)]
    if a.size == 0:
        return {"status": "EMPTY", "n": 0, "unit": unit}
    q = np.percentile(a, [10, 50, 90, 95, 99])
    return {
        "n": int(a.size),
        "unit": unit,
        "min": float(np.min(a)),
        "p10": float(q[0]),
        "median": float(q[1]),
        "mean": float(np.mean(a)),
        "std": float(np.std(a)),
        "p90": float(q[2]),
        "p95": float(q[3]),
        "p99": float(q[4]),
        "max": float(np.max(a)),
    }


def ratio(num, den):
    if num is None or den is None:
        return None
    den = float(den)
    if den == 0.0 or not math.isfinite(den):
        return None
    return float(num) / den


def py_scalar(v):
    if isinstance(v, (bytes, np.bytes_)):
        return bytes(v).decode("utf-8", errors="replace").rstrip("\x00")
    if isinstance(v, np.str_):
        return str(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, (complex, np.complexfloating)):
        return [float(np.real(v)), float(np.imag(v))]
    return v


def material_counts(mat, mask=None):
    if mat is None:
        return {"status": "NOT_AVAILABLE"}
    m = mat if mask is None else mat[mask]
    if m.size == 0:
        return {}
    vals, counts = np.unique(m, return_counts=True)
    return {str(int(v)): int(c) for v, c in zip(vals, counts)}


def body_audit(path, body_name, overlap_km, contact_dir):
    sha_before = sha256_file(path)
    with h5py.File(path, "r") as f:
        if "PartType0" not in f:
            raise RuntimeError(f"{path}: /PartType0 missing")
        g = f["PartType0"]
        n = int(g["Coordinates"].shape[0])

        ul = unit_float(f, "Unit length in cgs (U_L)")
        um = unit_float(f, "Unit mass in cgs (U_M)")
        ut = unit_float(f, "Unit time in cgs (U_t)")

        coords = as_vec3(g.get("Coordinates"), n, "Coordinates")
        vel = as_vec3(g.get("Velocities"), n, "Velocities")
        mass = as_float_array(g.get("Masses"), n, "Masses", required=True)
        dens = as_float_array(g.get("Densities"), n, "Densities")
        hml = as_float_array(g.get("SmoothingLengths"), n, "SmoothingLengths")
        pot = as_float_array(g.get("Potentials"), n, "Potentials")
        u_int = as_float_array(g.get("InternalEnergies"), n, "InternalEnergies")
        mat = as_int_array(g.get("MaterialIDs"), n, "MaterialIDs")
        pid = as_int_array(g.get("ParticleIDs"), n, "ParticleIDs")
        prog = as_int_array(g.get("ProgenitorParticleIDs"), n, "ProgenitorParticleIDs")
        split = as_int_array(g.get("SplitCounts"), n, "SplitCounts")
        split_tree = g.get("SplitTrees")

        header = {k: np.asarray(f["Header"].attrs[k]).tolist() for k in f["Header"].attrs}

    # Unit conversions: code -> km, m/s, kg, kg/m^3, J/kg.
    pos_km = coords * ul / 1.0e5
    vel_m_s = vel * ul / ut / 100.0
    mass_kg = mass * um / 1000.0
    dens_kg_m3 = dens * um / (ul ** 3) * 1000.0 if dens is not None else None
    h_km = hml * ul / 1.0e5 if hml is not None else None
    phi_J_kg = pot * (ul / ut) ** 2 * 1.0e-4 if pot is not None else None
    uint_J_kg = u_int * (ul / ut) ** 2 * 1.0e-4 if u_int is not None else None

    mtot = float(np.sum(mass_kg))
    if not np.isfinite(mtot) or mtot <= 0.0:
        raise RuntimeError(f"{path}: invalid total mass {mtot}")
    com_km = np.einsum("ij,i->j", pos_km, mass_kg) / mtot
    vcom_m_s = np.einsum("ij,i->j", vel_m_s, mass_kg) / mtot

    rel_km = pos_km - com_km
    r_km = np.linalg.norm(rel_km, axis=1)
    order = np.argsort(r_km)
    r_sorted = r_km[order]
    m_sorted = mass_kg[order]
    cum = np.cumsum(m_sorted)

    def r_enclosing(frac):
        target = frac * mtot
        idx = int(np.searchsorted(cum, target, side="left"))
        idx = min(max(idx, 0), n - 1)
        return float(r_sorted[idx])

    r50 = r_enclosing(0.50)
    r90 = r_enclosing(0.90)
    r99 = r_enclosing(0.99)
    rmax = float(r_sorted[-1])

    # Outer 1%: strictly outside R99.  The boundary particle at R99 is excluded.
    outer = r_km > r99
    outer_inclusive = r_km >= r99
    n_outer = int(np.sum(outer))
    m_outer = float(np.sum(mass_kg[outer]))
    m_outer_incl = float(np.sum(mass_kg[outer_inclusive]))

    rel_vel = vel_m_s - vcom_m_s
    speed = np.linalg.norm(rel_vel, axis=1)
    r_hat = np.zeros_like(rel_km)
    good_r = r_km > 0
    r_hat[good_r] = rel_km[good_r] / r_km[good_r, None]
    v_rad = np.einsum("ij,ij->i", rel_vel, r_hat)
    v_tan_vec = rel_vel - v_rad[:, None] * r_hat
    v_tan = np.linalg.norm(v_tan_vec, axis=1)

    # Cumulative mass inside r for the point-mass proxy.
    m_enc = np.interp(r_km, r_sorted, cum)

    def boundness(mask):
        if not np.any(mask):
            return {
                "potential": {"status": "EMPTY", "n": 0},
                "pointmass": {"status": "EMPTY", "n": 0},
            }
        out = {}
        if phi_J_kg is not None:
            e_pot = 0.5 * speed[mask] ** 2 + phi_J_kg[mask]
            b_pot = e_pot < 0.0
            phi_med = float(np.median(phi_J_kg[mask]))
            out["potential"] = {
                "definition": "0.5*|v-vcom|^2 + Phi (HDF5 Potentials), J/kg; bound if < 0",
                "phi_J_kg": stats(phi_J_kg[mask], unit="J/kg"),
                "phi_median_sign": "negative" if phi_med < 0 else "positive",
                "e_spec_J_kg": stats(e_pot, unit="J/kg"),
                "bound_number_fraction": float(np.mean(b_pot)) if b_pot.size else None,
                "bound_mass_fraction": (
                    float(np.sum(mass_kg[mask][b_pot]) / np.sum(mass_kg[mask]))
                    if b_pot.size and np.sum(mass_kg[mask]) > 0 else None
                ),
            }
        else:
            out["potential"] = {"status": "NOT_AVAILABLE", "reason": "PartType0/Potentials missing"}

        r_m = r_km[mask] * 1000.0
        e_pm = 0.5 * speed[mask] ** 2 - G_SI * m_enc[mask] / np.maximum(r_m, 1.0)
        b_pm = e_pm < 0.0
        out["pointmass"] = {
            "definition": "0.5*|v-vcom|^2 - G*M_enc(<r)/r, J/kg; bound if < 0 (spherical proxy)",
            "e_spec_J_kg": stats(e_pm, unit="J/kg"),
            "bound_number_fraction": float(np.mean(b_pm)) if b_pm.size else None,
            "bound_mass_fraction": (
                float(np.sum(mass_kg[mask][b_pm]) / np.sum(mass_kg[mask]))
                if b_pm.size and np.sum(mass_kg[mask]) > 0 else None
            ),
        }
        return out

    outer_stats = {
        "definition": "r > R99 (strict; boundary particle at R99 excluded)",
        "n": n_outer,
        "n_fraction": float(n_outer / n) if n else None,
        "mass_kg": m_outer,
        "mass_fraction": float(m_outer / mtot),
        "mass_Me": float(m_outer / M_EARTH_KG),
        "r_min_km": float(np.min(r_km[outer])) if n_outer else None,
        "r_max_km": float(np.max(r_km[outer])) if n_outer else None,
        "r99_km": r99,
        "rmax_km": rmax,
        "radial_thickness_km": float(rmax - r99),
        "inclusive": {
            "definition": "r >= R99",
            "n": int(np.sum(outer_inclusive)),
            "mass_kg": m_outer_incl,
            "mass_fraction": float(m_outer_incl / mtot),
        },
        "density_kg_m3": stats(dens_kg_m3[outer] if dens_kg_m3 is not None else None, unit="kg/m^3"),
        "density_ratio_to_body_median": (
            ratio(float(np.median(dens_kg_m3[outer])), float(np.median(dens_kg_m3)))
            if n_outer and dens_kg_m3 is not None else None
        ),
        "material_counts": material_counts(mat, outer),
        "particle_id_min": int(np.min(pid[outer])) if n_outer and pid is not None else None,
        "particle_id_max": int(np.max(pid[outer])) if n_outer and pid is not None else None,
        "particle_id_unique": int(np.unique(pid[outer]).size) if n_outer and pid is not None else None,
        "speed_m_s": stats(speed[outer], unit="m/s"),
        "radial_velocity_m_s": stats(v_rad[outer], unit="m/s"),
        "tangential_velocity_m_s": stats(v_tan[outer], unit="m/s"),
        "boundness": boundness(outer),
    }

    # Collar / provenance proxies.  There is no direct collar flag in these fields.
    collar = {
        "direct_collar_flag": "NOT_AVAILABLE",
        "note": (
            "HDF5 has no collar membership field. ProgenitorParticleIDs and SplitCounts "
            "are provenance/split proxies, not collar flags. Low-density candidates are "
            "a heuristic only."
        ),
    }
    if prog is not None and pid is not None:
        eq = prog == pid
        collar["progenitor_equals_particle_id_fraction"] = float(np.mean(eq))
        collar["progenitor_equals_particle_id_outer_fraction"] = float(np.mean(eq[outer])) if n_outer else None
        collar["progenitor_id_min"] = int(np.min(prog))
        collar["progenitor_id_max"] = int(np.max(prog))
        collar["progenitor_id_unique"] = int(np.unique(prog).size)
    else:
        collar["progenitor_equals_particle_id_fraction"] = None
        collar["progenitor_equals_particle_id_outer_fraction"] = None
        collar["progenitor_id_min"] = None
        collar["progenitor_id_max"] = None
        collar["progenitor_id_unique"] = None
    if split is not None:
        collar["splitcounts_nonzero"] = int(np.sum(split != 0))
        collar["splitcounts_nonzero_outer"] = int(np.sum(split[outer] != 0)) if n_outer else 0
        collar["splitcounts_max"] = int(np.max(split))
    else:
        collar["splitcounts_nonzero"] = None
        collar["splitcounts_nonzero_outer"] = None
        collar["splitcounts_max"] = None
    if split_tree is not None:
        try:
            collar["splittrees_shape"] = list(split_tree.shape)
            collar["splittrees_dtype"] = str(split_tree.dtype)
        except Exception:
            # SWIFT may store SplitTrees as a group rather than a dataset.
            if hasattr(split_tree, "keys"):
                collar["splittrees_shape"] = [f"group:{k}" for k in split_tree.keys()]
                collar["splittrees_dtype"] = "GROUP"
            else:
                collar["splittrees_shape"] = None
                collar["splittrees_dtype"] = type(split_tree).__name__
    else:
        collar["splittrees_shape"] = None
        collar["splittrees_dtype"] = None

    if n_outer and dens_kg_m3 is not None:
        body_med = float(np.median(dens_kg_m3))
        low = dens_kg_m3[outer] < 0.01 * body_med
        collar["low_density_candidate_definition"] = "outer density < 1% of body median density"
        collar["low_density_candidate_count"] = int(np.sum(low))
        collar["low_density_candidate_mass_fraction_of_outer"] = (
            float(np.sum(mass_kg[outer][low]) / m_outer) if m_outer > 0 else None
        )
    else:
        collar["low_density_candidate_definition"] = None
        collar["low_density_candidate_count"] = None
        collar["low_density_candidate_mass_fraction_of_outer"] = None

    # Smoothing-length statistics (all and outer).
    h_all_stats = stats(h_km, unit="km")
    h_outer_stats = stats(h_km[outer] if h_km is not None and n_outer else None, unit="km")
    overlap = float(overlap_km)
    body_overlap = float(rmax - r99)
    h_ratios = {
        "overlap_km": overlap,
        "body_overlap_km": body_overlap,
        "body": {
            "h_median": ratio(body_overlap, h_all_stats.get("median")),
            "h_p90": ratio(body_overlap, h_all_stats.get("p90")),
            "h_p99": ratio(body_overlap, h_all_stats.get("p99")),
            "h_max": ratio(body_overlap, h_all_stats.get("max")),
        },
        "all": {
            "h_median": ratio(overlap, h_all_stats.get("median")),
            "h_p90": ratio(overlap, h_all_stats.get("p90")),
            "h_p99": ratio(overlap, h_all_stats.get("p99")),
            "h_max": ratio(overlap, h_all_stats.get("max")),
        },
        "outer": {
            "h_median": ratio(overlap, h_outer_stats.get("median")),
            "h_p90": ratio(overlap, h_outer_stats.get("p90")),
            "h_p99": ratio(overlap, h_outer_stats.get("p99")),
            "h_max": ratio(overlap, h_outer_stats.get("max")),
        },
    }

    # Local nearest-neighbour spacing for the outer set.
    nn = {"status": "NOT_AVAILABLE"}
    h_over_nn = {"status": "NOT_AVAILABLE"}
    if n_outer >= 2:
        try:
            from scipy.spatial import cKDTree
            pts = pos_km[outer]
            tree = cKDTree(pts)
            dist, _ = tree.query(pts, k=2, workers=1)
            nn_dist = dist[:, 1]
            nn = stats(nn_dist, unit="km")
            if h_km is not None:
                h_over_nn = stats(h_km[outer] / np.maximum(nn_dist, 1e-12), unit="dimensionless")
        except ImportError as exc:
            nn = {"status": "NOT_AVAILABLE", "reason": f"scipy not installed: {exc}"}
        except Exception as exc:
            nn = {"status": "ERROR", "error": str(exc)}
    elif n_outer == 1:
        nn = {"status": "SINGLE_PARTICLE", "n": 1}

    # Radial density profile from 0.9*R99 to Rmax, 20 bins.
    profile = []
    if n_outer and dens_kg_m3 is not None and rmax > r99:
        lo = 0.9 * r99
        edges = np.linspace(lo, rmax, 21)
        for i in range(20):
            a, b = edges[i], edges[i + 1]
            sel = (r_km >= a) & (r_km < b) if i < 19 else (r_km >= a) & (r_km <= b)
            ns = int(np.sum(sel))
            if ns == 0:
                profile.append({"bin": i, "r_lo_km": float(a), "r_hi_km": float(b), "n": 0})
                continue
            ms = float(np.sum(mass_kg[sel]))
            bd = boundness(sel) if ns else None
            profile.append({
                "bin": i,
                "r_lo_km": float(a),
                "r_hi_km": float(b),
                "r_mid_km": float(0.5 * (a + b)),
                "n": ns,
                "mass_kg": ms,
                "mass_fraction_of_body": float(ms / mtot),
                "density_median_kg_m3": float(np.median(dens_kg_m3[sel])),
                "density_p10_kg_m3": float(np.percentile(dens_kg_m3[sel], 10)),
                "density_p90_kg_m3": float(np.percentile(dens_kg_m3[sel], 90)),
                "h_median_km": float(np.median(h_km[sel])) if h_km is not None else None,
                "bound_mass_fraction_potential": (
                    bd["potential"].get("bound_mass_fraction") if bd and "potential" in bd else None
                ),
            })

    # Optional directional analysis around the E-049 contact direction.
    direction = None
    if contact_dir is not None and n_outer:
        direction = np.asarray(contact_dir, dtype=np.float64)
        norm = np.linalg.norm(direction)
        if norm > 0:
            direction = direction / norm
        else:
            direction = None
    directional = {"status": "NOT_REQUESTED"}
    if direction is not None:
        # For the impactor, the contact point is opposite the target->impactor direction.
        d = direction if body_name == "target" else -direction
        cosang = np.einsum("ij,j->i", rel_km, d) / np.maximum(r_km, 1e-12)
        fwd = outer & (cosang > 0.5)
        bwd = outer & (cosang < -0.5)
        def dir_stats(mask):
            if not np.any(mask):
                return {"n": 0}
            bd = boundness(mask)
            return {
                "n": int(np.sum(mask)),
                "mass_fraction_of_outer": float(np.sum(mass_kg[mask]) / m_outer) if m_outer > 0 else None,
                "density_median_kg_m3": float(np.median(dens_kg_m3[mask])) if dens_kg_m3 is not None else None,
                "h_median_km": float(np.median(h_km[mask])) if h_km is not None else None,
                "bound_mass_fraction_potential": bd["potential"].get("bound_mass_fraction") if "potential" in bd else None,
                "bound_mass_fraction_pointmass": bd["pointmass"].get("bound_mass_fraction") if "pointmass" in bd else None,
            }
        directional = {
            "status": "OK",
            "contact_direction_source": (
                "E-049 R99 contact position (7,080,105.59, 6,498,240.43, 0) m normalized; "
                "approximate for R50/R90/Rmax. Target uses +dir, impactor uses -dir."
            ),
            "direction_used": d.tolist(),
            "forward_definition": "cos(angle) > 0.5 (within 60 deg of contact direction)",
            "backward_definition": "cos(angle) < -0.5",
            "forward": dir_stats(fwd),
            "backward": dir_stats(bwd),
            "cos_angle": stats(cosang[outer], unit="dimensionless"),
        }

    sha_after = sha256_file(path)
    return {
        "path": os.path.abspath(path),
        "sha256_before": sha_before,
        "sha256_after": sha_after,
        "sha256_same": sha_before == sha_after,
        "units": {
            "U_L_cm": ul,
            "U_M_g": um,
            "U_t_s": ut,
        },
        "header": header,
        "n": n,
        "mass_kg": mtot,
        "mass_Me": mtot / M_EARTH_KG,
        "com_km": com_km.tolist(),
        "vcom_m_s": vcom_m_s.tolist(),
        "r50_km": r50,
        "r90_km": r90,
        "r99_km": r99,
        "rmax_km": rmax,
        "outer": outer_stats,
        "collar": collar,
        "smoothing_length_km": {
            "all": h_all_stats,
            "outer": h_outer_stats,
        },
        "overlap_ratios": h_ratios,
        "nearest_neighbor_outer": nn,
        "h_over_nearest_neighbor_outer": h_over_nn,
        "radial_profile": profile,
        "directional": directional,
    }


def print_summary(report):
    print("==== T4 R99 BOUNDARY AUDIT ====")
    print(f"generated_utc: {report['generated_utc']}")
    print(f"overlap_km: {report['overlap_km']}")
    for name in ("target", "impactor"):
        b = report[name]
        print(f"\n[{name}] {b['path']}")
        print(f"  SHA same: {b['sha256_same']}")
        print(f"  N={b['n']}  M={b['mass_kg']:.6e} kg ({b['mass_Me']:.6f} M_E)")
        print(f"  R50/R90/R99/Rmax km: {b['r50_km']:.3f} / {b['r90_km']:.3f} / {b['r99_km']:.3f} / {b['rmax_km']:.3f}")
        o = b["outer"]
        print(f"  outer r>R99: N={o['n']} ({o['n_fraction']*100:.4f}%)  M={o['mass_kg']:.6e} kg ({o['mass_fraction']*100:.4f}%)")
        print(f"  outer radial range: {o['r_min_km']} .. {o['r_max_km']} km (gap {o['radial_thickness_km']:.3f} km)")
        print(f"  outer density median: {o['density_kg_m3'].get('median')} kg/m^3  ratio to body median: {o['density_ratio_to_body_median']}")
        print(f"  outer material counts: {o['material_counts']}")
        print(f"  outer bound mass fraction (potential): {o['boundness']['potential'].get('bound_mass_fraction')}")
        print(f"  outer bound mass fraction (pointmass): {o['boundness']['pointmass'].get('bound_mass_fraction')}")
        print(f"  outer splitcounts nonzero: {b['collar'].get('splitcounts_nonzero_outer')}")
        h = b["smoothing_length_km"]
        print(f"  h all km: min/median/p90/p95/p99/max = "
              f"{h['all'].get('min')}/{h['all'].get('median')}/{h['all'].get('p90')}/{h['all'].get('p95')}/{h['all'].get('p99')}/{h['all'].get('max')}")
        print(f"  h outer km: min/median/p90/p99/max = "
              f"{h['outer'].get('min')}/{h['outer'].get('median')}/{h['outer'].get('p90')}/{h['outer'].get('p99')}/{h['outer'].get('max')}")
        r = b["overlap_ratios"]["outer"]
        print(f"  overlap/h outer: median={r['h_median']} p90={r['h_p90']} p99={r['h_p99']} max={r['h_max']}")
        rb = b["overlap_ratios"]["body"]
        print(f"  body overlap {b['overlap_ratios']['body_overlap_km']:.3f} km / h body: "
              f"median={rb['h_median']} p90={rb['h_p90']} p99={rb['h_p99']} max={rb['h_max']}")
        print(f"  nearest-neighbor outer km: {b['nearest_neighbor_outer'].get('median')} (status {b['nearest_neighbor_outer'].get('status','OK')})")
        print(f"  h/nn outer: {b['h_over_nearest_neighbor_outer'].get('median')} (status {b['h_over_nearest_neighbor_outer'].get('status','OK')})")
        d = b["directional"]
        if d.get("status") == "OK":
            print(f"  directional forward n={d['forward'].get('n')} mass_frac={d['forward'].get('mass_fraction_of_outer')} "
                  f"h_med={d['forward'].get('h_median_km')} bound_pot={d['forward'].get('bound_mass_fraction_potential')}")
            print(f"  directional backward n={d['backward'].get('n')} mass_frac={d['backward'].get('mass_fraction_of_outer')} "
                  f"h_med={d['backward'].get('h_median_km')} bound_pot={d['backward'].get('bound_mass_fraction_potential')}")
    print("\nWrote JSON: " + report["json_out"])
    print("Input SHA-256 unchanged: " + str(report["target"]["sha256_same"] and report["impactor"]["sha256_same"]))


def main():
    ap = argparse.ArgumentParser(description="Read-only T4 R99 boundary audit for T10 HDF5.")
    ap.add_argument("--target", required=True, help="T10 target final snapshot HDF5")
    ap.add_argument("--impactor", required=True, help="T10 impactor final snapshot HDF5")
    ap.add_argument("--json-out", default="/tmp/t4_r99_boundary_audit.json")
    ap.add_argument("--overlap-km", type=float, default=22.64)
    ap.add_argument("--contact-dir", default="0.737,0.676,0",
                    help="target->impactor contact direction in the T4 frame; default E-049 R99 direction")
    args = ap.parse_args()

    contact_dir = None
    if args.contact_dir:
        parts = [float(x) for x in args.contact_dir.split(",")]
        if len(parts) != 3:
            raise SystemExit("--contact-dir must be three comma-separated numbers")
        contact_dir = parts

    report = {
        "script_version": SCRIPT_VERSION,
        "generated_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "overlap_km": args.overlap_km,
        "contact_dir_input": contact_dir,
        "target": body_audit(args.target, "target", args.overlap_km, contact_dir),
        "impactor": body_audit(args.impactor, "impactor", args.overlap_km, contact_dir),
    }
    report["json_out"] = os.path.abspath(args.json_out)
    report["inputs_sha_unchanged"] = bool(
        report["target"]["sha256_same"] and report["impactor"]["sha256_same"]
    )

    # JSON-safe conversion
    def clean(obj):
        if isinstance(obj, dict):
            return {str(k): clean(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [clean(v) for v in obj]
        if isinstance(obj, np.ndarray):
            return clean(obj.tolist())
        return py_scalar(obj)

    report = clean(report)
    with open(args.json_out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.write("\n")

    print_summary(report)
    if not report["inputs_sha_unchanged"]:
        print("ERROR: input SHA-256 changed during audit", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
