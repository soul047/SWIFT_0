#!/usr/bin/env bash
# T4 combined-IC conversion regression test (fake HDF5 only).
# No real T10 file, no SWIFT execution, no output under the user's run tree.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="${HERE}/t4_build_combined_ic.py"
PY="${T4_PYTHON:-python3}"
WORK="${T4_TEST_DIR:-/tmp/t4conv_regress_$$}"
LOG="${WORK}/regress.log"
PASS=0
FAIL=0
mkdir -p "${WORK}"

log() { printf '%s\n' "$*" | tee -a "${LOG}"; }
check() { # check <name> <condition-command...>
  local name="$1"; shift
  if "$@" >>"${LOG}" 2>&1; then
    PASS=$((PASS+1)); log "PASS | ${name}"
  else
    FAIL=$((FAIL+1)); log "FAIL | ${name}"
  fi
}
run_expect() { # run_expect <expected-exit> <label> <command...>
  local expected="$1" label="$2"; shift 2
  "$@" >>"${LOG}" 2>&1
  local rc=$?
  if [ "${rc}" -eq "${expected}" ]; then
    PASS=$((PASS+1)); log "PASS | ${label} (exit ${rc})"
  else
    FAIL=$((FAIL+1)); log "FAIL | ${label} (exit ${rc}, expected ${expected})"
  fi
}

log "T4 conversion regression (fake only)"
log "python=${PY}"
log "work=${WORK}"
"${PY}" - "${WORK}" <<'PY' >>"${LOG}" 2>&1
import h5py, numpy as np, os, sys
out=sys.argv[1]; os.makedirs(out, exist_ok=True)
rng=np.random.default_rng(42)
def body(path, n, ids, com, flag=0):
    with h5py.File(path,'w') as f:
        h=f.create_group('Header')
        h.attrs['BoxSize']=[10.0,10.0,10.0]
        h.attrs['NumPart_Total']=[n,0,0,0,0,0]
        h.attrs['NumPart_Total_HighWord']=[0,0,0,0,0,0]
        h.attrs['NumPart_ThisFile']=[n,0,0,0,0,0]
        h.attrs['Time']=[10000.0]
        h.attrs['NumFilesPerSnapshot']=[1]
        h.attrs['MassTable']=[0.0]*6
        h.attrs['Flag_Entropy_ICs']=[flag]
        h.attrs['Dimension']=[3]
        u=f.create_group('Units')
        u.attrs['Unit length in cgs (U_L)']=1e8
        u.attrs['Unit mass in cgs (U_M)']=1e27
        u.attrs['Unit time in cgs (U_t)']=1.0
        u.attrs['Unit current in cgs (U_I)']=1.0
        u.attrs['Unit temperature in cgs (U_T)']=1.0
        r=f.create_group('RuntimePars'); r.attrs['PeriodicBoundariesOn']=[0]
        g=f.create_group('PartType0')
        g['Coordinates']=(rng.normal(size=(n,3))*0.3+np.array(com)).astype(np.float64)
        g['Velocities']=(rng.normal(size=(n,3))*1e-4).astype(np.float32)
        g['Masses']=(np.ones(n)*1e-3).astype(np.float32)
        g['SmoothingLengths']=(np.ones(n)*0.1).astype(np.float32)
        g['InternalEnergies']=(np.ones(n)*1e-3).astype(np.float32)
        g['ParticleIDs']=np.array(ids,dtype=np.uint64)
        g['MaterialIDs']=np.array([400 if i%2==0 else 402 for i in range(n)],dtype=np.int32)
        g['Entropies']=(np.ones(n)*1e-2).astype(np.float32)
        g['Densities']=(np.ones(n)*2.0).astype(np.float32)
        g['Pressures']=(np.ones(n)*3.0).astype(np.float32)
        g['Potentials']=(np.ones(n)*-4.0).astype(np.float32)
        g['ProgenitorParticleIDs']=np.array(ids,dtype=np.uint64)
        g['SplitCounts']=np.zeros(n,dtype=np.int32)
body(os.path.join(out,'target.hdf5'),6,[100,101,102,103,104,105],(5,5,5))
body(os.path.join(out,'impactor.hdf5'),4,[100,101,102,103],(5,5,5))
print('fake HDF5 written')
PY

DRY_OUT="${WORK}/dry.hdf5"
run_expect 0 "dry-run exit 0" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${DRY_OUT}" --json-report "${WORK}/dry.json"
check "dry-run creates no output" test ! -e "${DRY_OUT}"

OUT="${WORK}/combined.hdf5"
run_expect 0 "write exit 0" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${OUT}" --write --accept-unconfirmed --json-report "${WORK}/write.json"
check "write creates output" test -s "${OUT}"

"${PY}" - "${OUT}" "${WORK}/target.hdf5" "${WORK}/impactor.hdf5" <<'PY' >>"${LOG}" 2>&1
import h5py, numpy as np, sys
p, tp, ip = sys.argv[1:4]
with h5py.File(p,'r') as f, h5py.File(tp,'r') as ft, h5py.File(ip,'r') as fi:
    g=f['PartType0']
    for name in ['SmoothingLength','InternalEnergy','Density']:
        assert name in g, name
    assert 'SmoothingLengths' not in g
    assert 'InternalEnergies' not in g
    for name in ['Coordinates','Velocities','Masses','ParticleIDs','MaterialIDs','Entropies']:
        assert name in g, name
    n=len(g['Coordinates'])
    assert n==10
    ids=g['ParticleIDs'][...]
    assert len(np.unique(ids))==n
    assert np.array_equal(ids[:6], ft['PartType0/ParticleIDs'][...])
    assert np.array_equal(ids[6:], np.arange(106,110,dtype=np.uint64))
    assert np.allclose(g['Masses'][...], np.r_[ft['PartType0/Masses'][...],fi['PartType0/Masses'][...]])
    mat=g['MaterialIDs'][...]
    assert (mat==400).sum()==5 and (mat==402).sum()==5
    for extra in ['Pressures','Potentials','ProgenitorParticleIDs','SplitCounts']:
        assert extra in g, extra
    h=f['Header']
    assert list(h.attrs['NumPart_Total'])==[10,0,0,0,0,0]
    assert list(h.attrs['NumPart_ThisFile'])==[10,0,0,0,0,0]
    assert float(np.asarray(h.attrs['BoxSize']).reshape(-1)[0])>0
    assert float(np.asarray(h.attrs['Time']).reshape(-1)[0])==0.0
    for k in f['Units'].attrs:
        assert np.isclose(float(np.asarray(f['Units'].attrs[k]).reshape(-1)[0]), float(np.asarray(ft['Units'].attrs[k]).reshape(-1)[0]))
    x=g['Coordinates'][...]; m=g['Masses'][...].astype(float)
    box=float(np.asarray(h.attrs['BoxSize']).reshape(-1)[0])
    com=np.einsum('ij,i->j',x,m)/m.sum()
    assert np.allclose(com, box/2.0, atol=1e-6*box)
    assert x.min()>=0 and x.max()<=box
print('content assertions OK')
PY
check "content assertions" test $? -eq 0

# Velocity-unit regression: WoMa returns SI m/s, while SWIFT code velocity is
# U_L/U_t cm/s.  With U_L=1e8 cm and U_t=1 s the factor is 1e-6, NOT 1e-8
# (the old missing-100 bug).  Compare the builder report with an independent
# WoMa call for the same fake bodies.
"${PY}" - "${WORK}" <<'PY' >>"${LOG}" 2>&1
import h5py, json, os, sys
import numpy as np
import woma
work = sys.argv[1]
rep = json.load(open(os.path.join(work, "dry.json")))
geo = rep["geometry_code"]
def vec(s):
    return np.array([float(x) for x in s.strip("[]").split(",")])
def body(path):
    with h5py.File(path, "r") as f:
        g = f["PartType0"]
        x = g["Coordinates"][...].astype(float)
        m = g["Masses"][...].astype(float)
        u = {k: float(np.asarray(f["Units"].attrs[k]).reshape(-1)[0]) for k in f["Units"].attrs}
    com = np.einsum("ij,i->j", x, m) / m.sum()
    r = np.linalg.norm(x - com, axis=1)
    order = np.argsort(r)
    idx = min(int(np.searchsorted(np.cumsum(m[order]), 0.99 * m.sum(), side="left")), len(r) - 1)
    return m.sum(), float(r[order][idx]), u
mt, rt, ut = body(os.path.join(work, "target.hdf5"))
mi, ri, ui = body(os.path.join(work, "impactor.hdf5"))
assert ut == ui
UL, UT = ut["Unit length in cgs (U_L)"], ut["Unit time in cgs (U_t)"]
mt_kg = mt * ut["Unit mass in cgs (U_M)"] / 1000.0
mi_kg = mi * ui["Unit mass in cgs (U_M)"] / 1000.0
rt_m, ri_m = rt * UL / 100.0, ri * UL / 100.0
_, vel_si = woma.impact_pos_vel_b_v_c_t(
    b=np.sin(np.radians(45.0)), v_c=1.0, t=3600.0,
    R_t=rt_m, R_i=ri_m, M_t=mt_kg, M_i=mi_kg,
    units_b="b", units_v_c="v_esc")
vel_code = np.asarray(vel_si, dtype=float) * 100.0 * UT / UL
frac = mi / (mt + mi)
expected_t = -frac * vel_code
expected_i = (1.0 - frac) * vel_code
assert np.allclose(vec(geo["target_bulk_vel"]), expected_t, rtol=1e-6, atol=1e-12), (geo["target_bulk_vel"], expected_t)
assert np.allclose(vec(geo["impactor_bulk_vel"]), expected_i, rtol=1e-6, atol=1e-12), (geo["impactor_bulk_vel"], expected_i)
assert np.isclose(100.0 * UT / UL, 1e-6, rtol=1e-15)
print("velocity-unit assertions OK", expected_t, expected_i)
PY
check "velocity unit conversion (SI -> code)" test $? -eq 0

OUT2="${WORK}/combined2.hdf5"
run_expect 0 "second write exit 0" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${OUT2}" --write --accept-unconfirmed
"${PY}" - "${OUT}" "${OUT2}" <<'PY' >>"${LOG}" 2>&1
import h5py, numpy as np, sys
with h5py.File(sys.argv[1],'r') as a, h5py.File(sys.argv[2],'r') as b:
    assert sorted(a['PartType0'].keys())==sorted(b['PartType0'].keys())
    for k in a['PartType0']:
        assert np.array_equal(a['PartType0'][k][...], b['PartType0'][k][...]), k
print('determinism OK')
PY
check "deterministic logical output" test $? -eq 0

run_expect 2 "write without --accept-unconfirmed fails" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${WORK}/refused.hdf5" --write
check "refused write creates no output" test ! -e "${WORK}/refused.hdf5"
run_expect 2 "existing output refused" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${OUT}" --write --accept-unconfirmed

# Error fixtures: copies only, originals untouched.
cp "${WORK}/target.hdf5" "${WORK}/bad_missing.hdf5"
"${PY}" - "${WORK}/bad_missing.hdf5" <<'PY' >>"${LOG}" 2>&1
import h5py,sys
with h5py.File(sys.argv[1],'a') as f: del f['PartType0/SmoothingLengths']
PY
run_expect 2 "missing SmoothingLength(s) fails" "${PY}" "${SCRIPT}" --target "${WORK}/bad_missing.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${WORK}/x1.hdf5"

cp "${WORK}/impactor.hdf5" "${WORK}/bad_units.hdf5"
"${PY}" - "${WORK}/bad_units.hdf5" <<'PY' >>"${LOG}" 2>&1
import h5py,sys
with h5py.File(sys.argv[1],'a') as f: f['Units'].attrs['Unit length in cgs (U_L)']=1e9
PY
run_expect 2 "units mismatch fails" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/bad_units.hdf5" --output "${WORK}/x2.hdf5"

cp "${WORK}/impactor.hdf5" "${WORK}/bad_flag.hdf5"
"${PY}" - "${WORK}/bad_flag.hdf5" <<'PY' >>"${LOG}" 2>&1
import h5py,sys
with h5py.File(sys.argv[1],'a') as f: f['Header'].attrs['Flag_Entropy_ICs']=[1]
PY
run_expect 2 "entropy flag mismatch fails" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/bad_flag.hdf5" --output "${WORK}/x3.hdf5"

cp "${WORK}/target.hdf5" "${WORK}/bad_ids.hdf5"
"${PY}" - "${WORK}/bad_ids.hdf5" <<'PY' >>"${LOG}" 2>&1
import h5py,sys
with h5py.File(sys.argv[1],'a') as f: f['PartType0/ParticleIDs'][1]=100
PY
run_expect 2 "duplicate target ParticleID fails" "${PY}" "${SCRIPT}" --target "${WORK}/bad_ids.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${WORK}/x4.hdf5"

run_expect 2 "output equal to input refused" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${WORK}/target.hdf5" --write --accept-unconfirmed

# Flag_Entropy_ICs=1 on both bodies is accepted when Entropies exists.
cp "${WORK}/target.hdf5" "${WORK}/flag1_target.hdf5"
cp "${WORK}/impactor.hdf5" "${WORK}/flag1_impactor.hdf5"
"${PY}" - "${WORK}/flag1_target.hdf5" "${WORK}/flag1_impactor.hdf5" <<'PY' >>"${LOG}" 2>&1
import h5py,sys
for p in sys.argv[1:]:
    with h5py.File(p,'a') as f: f['Header'].attrs['Flag_Entropy_ICs']=[1]
PY
run_expect 0 "Flag_Entropy_ICs=1 with Entropies accepted" "${PY}" "${SCRIPT}" --target "${WORK}/flag1_target.hdf5" --impactor "${WORK}/flag1_impactor.hdf5" --output "${WORK}/flag1_out.hdf5" --write --accept-unconfirmed

# Periodic boundary must be rejected.
cp "${WORK}/impactor.hdf5" "${WORK}/bad_periodic.hdf5"
"${PY}" - "${WORK}/bad_periodic.hdf5" <<'PY' >>"${LOG}" 2>&1
import h5py,sys
with h5py.File(sys.argv[1],'a') as f: f['RuntimePars'].attrs['PeriodicBoundariesOn']=[1]
PY
run_expect 2 "periodic boundaries rejected" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/bad_periodic.hdf5" --output "${WORK}/x5.hdf5"

# T4-2 BoxSize override: a larger box must re-centre the COM, keep every
# particle inside, and must never shrink a box that the particle extent or the
# input Header already requires.
BOX20="${WORK}/box20.hdf5"
run_expect 0 "box override 20 write exit 0" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${BOX20}" --write --accept-unconfirmed --box-size-code 20 --json-report "${WORK}/box20.json"
"${PY}" - "${BOX20}" <<'PY' >>"${LOG}" 2>&1
import h5py, numpy as np, sys
with h5py.File(sys.argv[1],'r') as f:
    box=float(np.asarray(f['Header'].attrs['BoxSize']).reshape(-1)[0])
    x=f['PartType0/Coordinates'][...]; m=f['PartType0/Masses'][...].astype(float)
    com=np.einsum('ij,i->j',x,m)/m.sum()
    assert np.isclose(box,20.0), box
    assert np.allclose(com,box/2.0,atol=1e-6*box), (com,box)
    assert x.min()>=0 and x.max()<=box
print('box override 20 assertions OK')
PY
check "box override 20 content" test $? -eq 0
run_expect 2 "negative box override rejected" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${WORK}/boxneg.hdf5" --box-size-code -1
BOX5="${WORK}/box5.hdf5"
run_expect 0 "small box override does not shrink" "${PY}" "${SCRIPT}" --target "${WORK}/target.hdf5" --impactor "${WORK}/impactor.hdf5" --output "${BOX5}" --write --accept-unconfirmed --box-size-code 5
"${PY}" - "${BOX5}" <<'PY' >>"${LOG}" 2>&1
import h5py, numpy as np, sys
with h5py.File(sys.argv[1],'r') as f:
    box=float(np.asarray(f['Header'].attrs['BoxSize']).reshape(-1)[0])
    assert np.isclose(box,10.0), box
print('small box override keeps 10 OK')
PY
check "small box override keeps required size" test $? -eq 0
log "SUMMARY PASS=${PASS} FAIL=${FAIL}"
log "log=${LOG}"
if [ "${FAIL}" -ne 0 ]; then
  exit 1
fi
exit 0
