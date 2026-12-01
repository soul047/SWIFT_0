#!/usr/bin/env bash
################################################################################
# T10 에너지 진단 (READ-ONLY)
#
# 실행: bash t10_energy_diag.sh [RUN_ID] [IC_RUN]
#   예: bash t10_energy_diag.sh 20261201a 20261201a
#
# 목적 (지시 1~6):
#   1. IC HDF5 KE=0과 statistics.txt t=0 KE의 차이 추적
#      - IC 속도장(평균·표준편차·최대)과 스냅샷 0000 속도장 비교
#      - 절대 KE(Σmv²/2)와 COM 상대 KE(Σm|v-v_com|²/2) 분리 출력
#   2. 단위·기준 좌표계·계산 시점 비교 (내부단위, 통계는 절대속도 기준)
#   3. 6개 스냅샷 에너지 추세 (KE, E_int, E_grav, E_tot, statistics 대조)
#   4. E_tot 보존 오차 추세
#   5. KE/|E_tot| 전 구간
#   6. IC·스냅샷·restart·YAML·바이너리 체크섬·크기·mtime 기록
#
# 쓰기 없음. SWIFT 실행 없음. HDF5는 읽기 전용으로만 연다.
# 종료 코드: 0 = 출력 완료(판정 없음), 2 = 입력 없음
#
# 작성: Manus, 2026-12-01
################################################################################
set -u
RUN_ID="${1:-20261201a}"
IC_RUN="${2:-20261201a}"
BASE="${T10_BASE:-/home/soulm/SWIFT-settling-build/examples/Planetary}"
IC_DIR="$BASE/IC_run_$IC_RUN"
VENV="${T10_VENV:-/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv}"
PY="$VENV/bin/python"
SWIFT="${SWIFT_BIN:-/home/soulm/SWIFT-settling-build/swift}"

echo "T10 energy diag (READ-ONLY)"
echo "시작: $(date -Is)"
echo "RUN_ID=$RUN_ID IC_RUN=$IC_RUN"
echo "BASE=$BASE"

echo
echo "==== [6] 체크섬·크기·mtime (읽기 전용)"
for f in "$IC_DIR/demo_target_n50.hdf5" "$IC_DIR/demo_impactor_n50.hdf5"; do
    [ -f "$f" ] && stat -c '  %n | %s bytes | %y' "$f" && sha256sum "$f" | sed 's/^/  sha256 /'
done
for body in target impactor; do
    DIR="$BASE/settling_run_${RUN_ID}_${body}"
    [ -d "$DIR" ] || { echo "  MISSING: $DIR"; continue; }
    find "$DIR" -maxdepth 2 -name "*.hdf5" -printf '  %p | %s bytes | %TY-%Tm-%Td %TH:%TM:%TS\n' | sort
    find "$DIR" -name "*.hdf5" -exec sha256sum {} \; | sed 's/^/  sha256 /'
    find "$DIR" -name "*.rst" -printf '  %p | %s bytes | %TY-%Tm-%Td %TH:%TM:%TS\n'
    find "$DIR" -name "*.rst" -exec sha256sum {} \; | sed 's/^/  sha256 /'
    [ -f "$DIR/demo_${body}_n50.yml" ] && sha256sum "$DIR/demo_${body}_n50.yml" | sed 's/^/  yaml /'
done
[ -x "$SWIFT" ] && sha256sum "$SWIFT" | sed 's/^/  swift /'

"$PY" - "$BASE" "$RUN_ID" "$IC_RUN" <<'PYEOF'
import glob
import os
import sys

import h5py
import numpy as np

base, run_id, ic_run = sys.argv[1:4]
ic_dir = os.path.join(base, "IC_run_%s" % ic_run)


def vstats(path):
    with h5py.File(path, "r") as f:
        p = f["PartType0"]
        m = p["Masses"][:]
        v = p["Velocities"][:]
        x = p["Coordinates"][:]
        fields = list(p.keys())
        u = p["InternalEnergies"][:] if "InternalEnergies" in p else None
        phi = p["Potentials"][:] if "Potentials" in p else None
    M = float(np.sum(m))
    vc = (m[:, None] * v).sum(0) / M
    dv = v - vc
    ke_abs = float(0.5 * np.sum(m * np.sum(v * v, axis=1)))
    ke_rel = float(0.5 * np.sum(m * np.sum(dv * dv, axis=1)))
    return dict(
        n=len(m), M=M, vmax=float(np.max(np.abs(v))),
        vcm=vc, vcm_abs=float(np.linalg.norm(vc)),
        vrms_rel=float(np.sqrt(np.sum(m * np.sum(dv * dv, axis=1)) / M)),
        ke_abs=ke_abs, ke_rel=ke_rel, fields=fields,
        E_int=float(np.sum(m * u)) if u is not None else None,
        E_grav=float(0.5 * np.sum(m * phi)) if phi is not None else None,
    )


print("\n==== [1][2] IC와 스냅샷 0000의 속도장·KE 비교 (내부단위)")
for body in ("target", "impactor"):
    ic = os.path.join(ic_dir, "demo_%s_n50.hdf5" % body)
    s0 = os.path.join(base, "settling_run_%s_%s" % (run_id, body),
                      "snapshots", "demo_%s_n50_0000.hdf5" % body)
    a = vstats(ic)
    print("\n  -- %s IC" % body)
    print("     v_max=%.6g |v_cm|=%.6g v_rms(rel)=%.6g" % (a["vmax"], a["vcm_abs"], a["vrms_rel"]))
    print("     KE_abs=%.6g KE_rel=%.6g" % (a["ke_abs"], a["ke_rel"]))
    if os.path.isfile(s0):
        b = vstats(s0)
        print("  -- %s snapshot 0000" % body)
        print("     v_max=%.6g |v_cm|=%.6g v_rms(rel)=%.6g" % (b["vmax"], b["vcm_abs"], b["vrms_rel"]))
        print("     KE_abs=%.6g KE_rel=%.6g" % (b["ke_abs"], b["ke_rel"]))
        print("     해석: |v_cm|가 v_rms(rel)와 비슷하면 균일 병진, v_rms(rel)가 크면 킥/압력 가속도 생성")

print("\n==== [3][4][5] 스냅샷별 에너지 추세 (내부단위)")
for body in ("target", "impactor"):
    d = os.path.join(base, "settling_run_%s_%s" % (run_id, body))
    snaps = sorted(glob.glob(os.path.join(d, "snapshots", "demo_%s_n50_*.hdf5" % body)))
    if not snaps:
        print("\n  %s: 스냅샷 없음" % body)
        continue
    st = os.path.join(d, "statistics.txt")
    stats = None
    if os.path.isfile(st):
        data = np.loadtxt(st, comments="#")
        if data.ndim == 1:
            data = data[None, :]
        stats = data
    def snap_time(sp, k):
        try:
            with h5py.File(sp, "r") as f:
                if "Header" in f and "Time" in f["Header"].attrs:
                    return float(f["Header"].attrs["Time"])
        except Exception:
            pass
        return float(k * 2000)  # fallback: YAML Snapshots:delta_time

    print("\n  -- %s (stats 행은 시간 기준 대응)" % body)
    print("  %-6s %-10s %-10s %-12s %-12s %-12s %-12s %-12s %-10s" %
          ("snap", "t_snap", "t_stat", "KE_abs", "KE_rel", "E_int", "E_grav", "E_tot_hdf5", "KE/|Etot|"))
    e0 = None
    for k, sp in enumerate(snaps):
        v = vstats(sp)
        etot = v["ke_rel"] + (v["E_int"] or 0.0) + (v["E_grav"] or 0.0)
        if e0 is None:
            e0 = etot
        ts = snap_time(sp, k)
        est = float("nan")
        tmatch = float("nan")
        if stats is not None and stats.shape[1] >= 17:
            j = int(np.argmin(np.abs(stats[:, 1] - ts)))
            tmatch = float(stats[j, 1])
            est = stats[j, 13] + stats[j, 14] + stats[j, 15]
        ratio = v["ke_rel"] / abs(etot) if etot else float("nan")
        print("  %-6d %-10.4g %-10.4g %-12.6g %-12.6g %-12.6g %-12.6g %-12.6g %-10.3g" %
              (k, ts, tmatch, v["ke_abs"], v["ke_rel"], v["E_int"] or 0.0,
               v["E_grav"] or 0.0, etot, ratio))
    if e0:
        print("  E_tot_hdf5 상대 변화(최종-초기): %+.4f%%" % (100 * (etot - e0) / abs(e0)))

    if stats is not None and stats.shape[1] >= 17:
        print("\n  statistics.txt 전 행 (t, E_kin, E_int, E_pot, E_tot, 보존오차%)")
        e0s = stats[0, 13] + stats[0, 14] + stats[0, 15]
        for row in stats:
            et = row[13] + row[14] + row[15]
            drift = 100 * (et - e0s) / abs(e0s) if e0s else float("nan")
            print("  %-10.4g %-12.6g %-12.6g %-12.6g %-12.6g %+.4f%%" %
                  (row[1], row[13], row[14], row[15], et, drift))
PYEOF
echo
echo "끝: $(date -Is)"
exit 0
