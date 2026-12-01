#!/usr/bin/env bash
################################################################################
# T10 settling 검증 (READ-ONLY) — 이미 생성된 결과를 재계산 없이 검사
#
# 실행: bash t10_settling_verify.sh <RUN_ID> [IC_RUN]
#   예: bash t10_settling_verify.sh 20261201a 20261201a
#
# 하는 일:
#   - settling_run_<RUN_ID>_<body> 디렉터리의 스냅샷 6개를 읽어 지표 출력
#   - 스냅샷별 KE 전부 출력, IC KE=0이면 상대 증가율 N/A(기존 10% 기준 유지)
#   - restart 파일 재귀 탐색(경로·크기), statistics.txt 에너지 항목 출력
#   - HDF5 필드 탐지, E_int/E_grav 계산 가능 여부 출력
#   - 새 합격 기준은 제안으로만 출력(미적용)
#   - HDF5/로그/바이너리 수정 없음, SWIFT 실행 없음
#
# 종료 코드: 0 = FAIL 없음, 1 = FAIL, 2 = 디렉터리/입력 없음
#
# 작성: Manus, 2026-12-01 (t10_settling_run.sh v3와 같은 검증 코드)
################################################################################
set -u
RUN_ID="${1:-}"
IC_RUN="${2:-20261201a}"
if [ -z "$RUN_ID" ]; then echo "Usage: bash $0 <RUN_ID> [IC_RUN]"; exit 2; fi
BASE="${T10_BASE:-/home/soulm/SWIFT-settling-build/examples/Planetary}"
IC_DIR="$BASE/IC_run_$IC_RUN"
VENV="${T10_VENV:-/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv}"
PY="$VENV/bin/python"
if [ ! -x "$PY" ]; then echo "FAIL: venv python 없음: $PY"; exit 2; fi
FAILED=0
SUMMARY=""
for body in target impactor; do
    DIR="$BASE/settling_run_${RUN_ID}_${body}"
    echo
    echo "########## $body -> $DIR"
    if [ ! -d "$DIR" ]; then echo "FAIL: 디렉터리 없음: $DIR"; exit 2; fi
    mapfile -t SNAPS < <(find "$DIR" -maxdepth 2 -name "demo_${body}_n50_*.hdf5" | sort)
    mapfile -t RSTS < <(find "$DIR" -name "*.rst" | sort)
    echo "스냅샷 ${#SNAPS[@]}개, restart ${#RSTS[@]}개(재귀 탐색)"
    if [ "${#RSTS[@]}" -gt 0 ]; then find "$DIR" -name "*.rst" -printf '  %p (%s bytes)\n'; else echo "  INFO: restart 파일 없음"; fi
    if [ "${#SNAPS[@]}" -lt 2 ]; then echo "FAIL: 스냅샷 부족($body): ${#SNAPS[@]}"; FAILED=1; continue; fi
    "$PY" - "$DIR" "$body" "$IC_DIR" 2>&1 <<'PYEOF'
import glob
import os
import sys

import h5py
import numpy as np

d, body, ic_dir = sys.argv[1], sys.argv[2], sys.argv[3]
ic_path = os.path.join(ic_dir, "demo_%s_n50.hdf5" % body)
pat = "demo_%s_n50_*.hdf5" % body
snaps = sorted(glob.glob(os.path.join(d, "snapshots", pat)) +
               glob.glob(os.path.join(d, pat)))
last = snaps[-1]
fails = 0


def metrics(path):
    with h5py.File(path, "r") as f:
        p = f["PartType0"]
        fields = list(p.keys())
        m = p["Masses"][:]
        x = p["Coordinates"][:]
        v = p["Velocities"][:]
        h = p["SmoothingLengths"][:]
        P = p["Pressures"][:]
        has_s = "Entropies" in p
        u = p["InternalEnergies"][:] if "InternalEnergies" in p else None
        phi = p["Potentials"][:] if "Potentials" in p else None
    M = float(np.sum(m))
    com = (m[:, None] * x).sum(0) / M
    vcom = (m[:, None] * v).sum(0) / M
    r = np.linalg.norm(x - com, axis=1)
    order = np.argsort(r)
    cum = np.cumsum(m[order])

    def q(fr):
        return float(r[order][min(np.searchsorted(cum, fr * M), len(r) - 1)])

    R90 = q(0.9)
    Pmed = float(P[order][min(np.searchsorted(cum, 0.5 * M), len(P) - 1)])
    KE = float(0.5 * np.sum(m * np.sum((v - vcom) ** 2, axis=1)))
    rr = x - com
    I = np.zeros((3, 3))
    for i in range(3):
        for j in range(3):
            I[i, j] = np.sum(m * ((r ** 2) * (i == j) - rr[:, i] * rr[:, j]))
    ev = np.sort(np.linalg.eigvalsh(I))[::-1]
    return dict(N=len(m), M=M, R90=R90, Pmed=Pmed, KE=KE, hmax=float(np.max(h)),
                ax=float(ev[1] / ev[0]), az=float(ev[2] / ev[0]), has_s=has_s,
                nan=bool(np.any(~np.isfinite(x)) or np.any(~np.isfinite(v))),
                fields=fields,
                E_int=float(np.sum(m * u)) if u is not None else None,
                E_grav=float(0.5 * np.sum(m * phi)) if phi is not None else None)


a = metrics(ic_path)
b = metrics(last)
print("  지표        IC              최종            변화")
print("  N           %-15d %-15d %s" % (a["N"], b["N"], "동일" if a["N"] == b["N"] else "FAIL"))
print("  질량        %-15.5f %-15.5f %+.3f%%" % (a["M"], b["M"], 100 * (b["M"] - a["M"]) / a["M"]))
print("  R90         %-15.5f %-15.5f %+.2f%%" % (a["R90"], b["R90"], 100 * (b["R90"] - a["R90"]) / a["R90"]))
print("  P중앙값     %-15.4g %-15.4g" % (a["Pmed"], b["Pmed"]))
print("  KE          %-15.6g %-15.6g" % (a["KE"], b["KE"]))
print("  h_max       %-15.5f %-15.5f" % (a["hmax"], b["hmax"]))
print("  축비 b/a    %-15.5f %-15.5f" % (a["ax"], b["ax"]))
print("  축비 c/a    %-15.5f %-15.5f" % (a["az"], b["az"]))
print("  Entropies   %-15s %-15s" % (a["has_s"], b["has_s"]))

# B. 6개 스냅샷 KE 전부
print("")
print("  스냅샷별 KE:")
rows = []
for s in snaps:
    mm = metrics(s)
    rows.append((os.path.basename(s), mm))
    print("  %-36s N=%-7d KE=%.6g" % (os.path.basename(s), mm["N"], mm["KE"]))
print("  IC                               KE=%.6g" % a["KE"])

def chk(cond, msg):
    global fails
    if cond:
        print("PASS | %s | %s" % (body, msg))
    else:
        fails += 1
        print("FAIL | %s | %s" % (body, msg))

chk(a["N"] == b["N"], "입자 수 보존")
chk(abs(b["M"] - a["M"]) / a["M"] < 1e-3, "질량 변화 0.1% 이내")
chk(abs(b["R90"] - a["R90"]) / a["R90"] < 0.05, "R90 변화 5% 이내")
if a["KE"] == 0.0:
    print("N/A  | %s | IC KE=0 → 상대 증가율 정의 불가. 기존 10%% 기준은 유지하고 판정 보류(승인 필요)" % body)
else:
    chk(b["KE"] <= a["KE"] * 1.1, "운동에너지 증가 10% 이내")
chk(abs(b["ax"] - a["ax"]) < 0.15 and abs(b["az"] - a["az"]) < 0.15, "축비 변화 0.15 이내")
chk(not b["nan"], "NaN/Inf 없음")
chk(b["has_s"], "최종 스냅샷 Entropies 존재")

# 마지막 두 스냅샷 변화율
if len(rows) >= 2:
    p, q_ = rows[-2][1], rows[-1][1]
    if p["KE"] > 0:
        ke_rel = "%+.3f%%" % (100 * (q_["KE"] - p["KE"]) / p["KE"])
    else:
        ke_rel = "N/A (이전 KE=0)"
    print("  마지막 쌍: R90 %+.3f%% | KE %s | hmax %+.3f%% | ΔKE=%+.4g" %
          (100 * (q_["R90"] - p["R90"]) / p["R90"], ke_rel,
           100 * (q_["hmax"] - p["hmax"]) / p["hmax"], q_["KE"] - p["KE"]))

# B. HDF5 에너지 필드
print("")
print("  HDF5 PartType0 필드(최종): " + ", ".join(b["fields"]))
for nm, val in (("E_int=Σm·u", b["E_int"]), ("E_grav=0.5Σm·Φ", b["E_grav"])):
    if val is None:
        print("  %-18s 필드 없음" % nm)
    else:
        print("  %-18s %.6g (내부단위 합)" % (nm, val))

# B. statistics.txt
st = os.path.join(d, "statistics.txt")
print("")
if os.path.isfile(st):
    try:
        data = np.loadtxt(st, comments="#")
        if data.ndim == 1:
            data = data[None, :]
        if data.shape[1] >= 17:
            t = data[:, 1]
            kin, eint, epot, erad = data[:, 13], data[:, 14], data[:, 15], data[:, 16]
            etot = kin + eint + epot
            print("  statistics.txt: %d행 (t=%.4g..%.4g)" % (len(t), t[0], t[-1]))
            print("  %-8s %-12s %-12s %-12s %-12s %-12s" % ("t", "E_kin", "E_int", "E_pot", "E_tot", "E_rad"))
            for i in (0, len(t) - 1):
                print("  %-8.4g %-12.6g %-12.6g %-12.6g %-12.6g %-12.6g" %
                      (t[i], kin[i], eint[i], epot[i], etot[i], erad[i]))
            if abs(etot[0]) > 0:
                drift = 100 * (etot[-1] - etot[0]) / abs(etot[0])
                print("  E_tot 보존: %+.6g → %+.6g (%+.4f%% of |E_tot0|)" % (etot[0], etot[-1], drift))
                print("  KE/|E_tot|: 초기 %.4g, 최종 %.4g" % (kin[0] / abs(etot[0]), kin[-1] / abs(etot[0])))
            else:
                print("  E_tot 초기값 0 → 보존율 계산 불가")
            print("  제안(미적용): |ΔE_tot|/|E_tot0| < 1%, KE/|E_tot| < 1% — 승인 후 적용")
        else:
            print("  statistics.txt 컬럼 부족: %d개" % data.shape[1])
    except Exception as exc:  # noqa: BLE001
        print("  statistics.txt 파싱 실패: %r" % exc)
else:
    print("  statistics.txt 없음 (Statistics 블록 비활성?)")

print("검증 FAIL 수: %d" % fails)
sys.exit(0 if fails == 0 else 1)
PYEOF

    VRC=$?
    echo "검증 exit_code=$VRC ($body)"
    if [ "$VRC" -ne 0 ]; then FAILED=1; SUMMARY="$SUMMARY $body(verify=$VRC)"; else SUMMARY="$SUMMARY $body(ok)"; fi
done
echo
echo "요약:$SUMMARY"
if [ "$FAILED" -ne 0 ]; then echo "결과: FAIL 항목 있음."; exit 1; fi
echo "결과: 검증 통과 (RUN_ID=$RUN_ID, IC_RUN=$IC_RUN)"
exit 0
