#!/usr/bin/env bash
################################################################################
# T10 settling runner (EXECUTES SWIFT fixed-entropy settling)
#
# 실행: bash t10_settling_run.sh <RUN_ID> [IC_RUN]
#   예: bash t10_settling_run.sh 20261201a 20261201a
#
# 동작: 원시지구와 테이아를 순차로 정착시킨다.
#   - 신규 디렉터리 examples/Planetary/settling_run_<IC_RUN>_<body>/ 만 사용
#   - YAML 사본에서 IC 경로를 ../IC_run_<IC_RUN>/로 바꾸고 EOS 상대경로는 유지
#   - Restarts enable=1, onexit=1, delta_hours=0.5 (중단 대비)
#   - --threads=8
#   - 종료 후 IC와 최종 스냅샷을 비교 검증
#
# 중단·재개:
#   - Ctrl+C 또는 kill 후 같은 디렉터리에서
#     /home/soulm/SWIFT-settling-build/swift --hydro --self-gravity --threads=8 \
#         --restart demo_<body>_n50.yml
#     로 재개한다(restart 파일이 있는 경우).
#   - 재개가 실패하면 새 RUN_ID로 처음부터 다시 실행한다(기존 디렉터리 보존).
#
# 종료 코드: 0 = 두 천체 모두 생성·검증 통과, 1 = 검증 FAIL,
#            2 = 사전조건 실패, 3 = 디렉터리 존재(거부), 5 = SWIFT 실행 실패
#
# 작성: Manus, 2026-12-01
################################################################################
set -u

RUN_ID="${1:-}"
IC_RUN="${2:-20261201a}"
if [ -z "$RUN_ID" ]; then
    echo "Usage: bash $0 <RUN_ID> [IC_RUN]"
    exit 2
fi
case "$RUN_ID" in
    *[!A-Za-z0-9_-]*) echo "FAIL: RUN_ID 문자 오류: $RUN_ID"; exit 2 ;;
esac

SWIFT="/home/soulm/SWIFT-settling-build/swift"
BASE="/home/soulm/SWIFT-settling-build/examples/Planetary"
SRC_YML_DIR="$BASE/DemoImpactInitCond"
IC_DIR="$BASE/IC_run_$IC_RUN"
VENV="/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv"
PY="$VENV/bin/python"
THREADS=8

if [ ! -x "$SWIFT" ]; then echo "FAIL: swift 없음"; exit 2; fi
if [ ! -d "$IC_DIR" ]; then echo "FAIL: IC 디렉터리 없음: $IC_DIR"; exit 2; fi

FAILED=0
for body in target impactor; do
    DIR="$BASE/settling_run_${IC_RUN}_${body}"
    YML="$DIR/demo_${body}_n50.yml"
    LOG="$DIR/run.log"
    echo
    echo "########## $body -> $DIR"
    if [ -e "$DIR" ]; then
        echo "REFUSE: 이미 존재: $DIR"
        exit 3
    fi
    mkdir -p "$DIR/snapshots" || exit 2
    cp "$SRC_YML_DIR/demo_${body}_n50.yml" "$YML" || exit 2
    # IC 상대경로로 교체, restart 활성화
    sed -i \
        -e "s#file_name:  demo_${body}_n50.hdf5#file_name:  ../IC_run_${IC_RUN}/demo_${body}_n50.hdf5#" \
        -e "s#    enable: 0#    enable: 1#" \
        -e "s#    onexit: 0#    onexit: 1#" \
        -e "s#    enable: 1#    enable: 1\n    delta_hours: 0.5#" \
        "$YML"
    # 경로 검증
    for f in "$DIR/../EoSTables/ANEOS_forsterite_S19.txt" "$DIR/../EoSTables/ANEOS_Fe85Si15_S20.txt" "$DIR/../IC_run_${IC_RUN}/demo_${body}_n50.hdf5"; do
        if [ ! -r "$f" ]; then
            echo "FAIL: 경로 읽기 불가: $f"
            exit 2
        fi
    done
    echo "YAML: $YML"
    echo "IC  : $(grep 'file_name:' "$YML")"
    echo "EOS : $(readlink -f "$DIR/../EoSTables/ANEOS_forsterite_S19.txt")"

    cd "$DIR" || exit 2
    {
        echo "T10 settling $body"
        echo "RUN_ID=$RUN_ID IC_RUN=$IC_RUN"
        echo "시작: $(date -Is)"
        echo "swift: $SWIFT ($(sha256sum "$SWIFT" | cut -c1-12)…)"
        echo "YAML SHA-256: $(sha256sum "$YML" | cut -d' ' -f1)"
        echo "IC SHA-256: $(sha256sum "$DIR/../IC_run_${IC_RUN}/demo_${body}_n50.hdf5" | cut -d' ' -f1)"
        echo "threads=$THREADS"
    } | tee "$LOG"

    "$SWIFT" --hydro --self-gravity --threads="$THREADS" "demo_${body}_n50.yml" 2>&1 | tee -a "$LOG"
    RC=${PIPESTATUS[0]}
    echo "종료: $(date -Is), exit_code=$RC" | tee -a "$LOG"
    if [ "$RC" -ne 0 ]; then
        echo "FAIL: SWIFT 실행 실패($body) exit=$RC. 로그: $LOG"
        FAILED=1
        continue
    fi

    NSNAP=$(ls snapshots/demo_${body}_n50_*.hdf5 2>/dev/null | wc -l)
    echo "스냅샷 ${NSNAP}개" | tee -a "$LOG"
    if [ "$NSNAP" -lt 2 ]; then
        echo "FAIL: 스냅샷 부족($body): $NSNAP"
        FAILED=1
        continue
    fi

    "$PY" - "$DIR" "$body" "$IC_DIR" 2>&1 <<'PYEOF' | tee -a "$LOG"
import glob
import os
import sys

import h5py
import numpy as np

d, body, ic_dir = sys.argv[1], sys.argv[2], sys.argv[3]
ic_path = os.path.join(ic_dir, "demo_%s_n50.hdf5" % body)
snaps = sorted(glob.glob(os.path.join(d, "snapshots", "demo_%s_n50_*.hdf5" % body)))
last = snaps[-1]
fails = 0


def metrics(path):
    with h5py.File(path, "r") as f:
        p = f["PartType0"]
        m = p["Masses"][:]
        x = p["Coordinates"][:]
        v = p["Velocities"][:]
        h = p["SmoothingLengths"][:]
        P = p["Pressures"][:]
        has_s = "Entropies" in p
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
                nan=bool(np.any(~np.isfinite(x)) or np.any(~np.isfinite(v))))


a = metrics(ic_path)
b = metrics(last)
print("  지표        IC              최종            변화")
print("  N           %-15d %-15d %s" % (a["N"], b["N"], "동일" if a["N"] == b["N"] else "FAIL"))
print("  질량        %-15.5f %-15.5f %+.3f%%" % (a["M"], b["M"], 100 * (b["M"] - a["M"]) / a["M"]))
print("  R90         %-15.5f %-15.5f %+.2f%%" % (a["R90"], b["R90"], 100 * (b["R90"] - a["R90"]) / a["R90"]))
print("  P중앙값     %-15.4g %-15.4g" % (a["Pmed"], b["Pmed"]))
print("  KE          %-15.5g %-15.5g" % (a["KE"], b["KE"]))
print("  h_max       %-15.5f %-15.5f" % (a["hmax"], b["hmax"]))
print("  축비 b/a    %-15.5f %-15.5f" % (a["ax"], b["ax"]))
print("  축비 c/a    %-15.5f %-15.5f" % (a["az"], b["az"]))
print("  Entropies   %-15s %-15s" % (a["has_s"], b["has_s"]))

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
chk(b["KE"] <= a["KE"] * 1.1, "운동에너지 증가 10% 이내")
chk(abs(b["ax"] - a["ax"]) < 0.15 and abs(b["az"] - a["az"]) < 0.15, "축비 변화 0.15 이내")
chk(not b["nan"], "NaN/Inf 없음")
chk(b["has_s"], "최종 스냅샷 Entropies 존재")
print("검증 FAIL 수: %d" % fails)
sys.exit(0 if fails == 0 else 1)
PYEOF
    VRC=${PIPESTATUS[0]}
    if [ "$VRC" -ne 0 ]; then
        echo "FAIL: 검증 실패($body)"
        FAILED=1
    fi
done

echo
if [ "$FAILED" -ne 0 ]; then
    echo "결과: FAIL 항목 있음. 로그와 산출물을 보존한다."
    exit 1
fi
echo "결과: T10 settling 두 천체 생성·검증 통과"
exit 0
