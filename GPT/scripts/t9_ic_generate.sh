#!/usr/bin/env bash
################################################################################
# T9 IC generation runner (EXECUTES WoMa/SEAGen)
#
# 용도: settling 트리의 수정본 make_init_cond.py로 원시지구/테이아 프로파일과
#       SPH 초기조건 4종을 새 디렉터리에 생성하고 즉시 검증한다.
#
# 실행: bash t9_ic_generate.sh <RUN_ID>
#   예: bash t9_ic_generate.sh 20261202a
#
# 안전 규칙:
#   - 출력 디렉터리 IC_run_<RUN_ID>가 이미 있으면 거부한다(덮어쓰기 금지).
#   - 기존 HDF5·로그를 건드리지 않는다.
#   - 실패 시 부분 산출물을 남긴 채 중단하고 exit code를 보고한다.
#   - 스레드는 8로 고정한다.
#
# 종료 코드: 0 = 생성·검증 통과, 1 = 검증 FAIL, 2 = 사전조건 실패,
#            3 = 출력 디렉터리 존재(거부), 5 = 생성 실패
#
# 작성: Manus, 2026-12-01
################################################################################
set -u

RUN_ID="${1:-}"
if [ -z "$RUN_ID" ]; then
    echo "Usage: bash $0 <RUN_ID>"
    echo "예: bash $0 20261202a"
    exit 2
fi
case "$RUN_ID" in
    *[!A-Za-z0-9_-]*) echo "FAIL: RUN_ID는 영문·숫자·-·_만 허용: $RUN_ID"; exit 2 ;;
esac

VENV="/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv"
PY="$VENV/bin/python"
SETTLING="/home/soulm/SWIFT-settling-build/examples/Planetary/DemoImpactInitCond"
IC_SCRIPT="$SETTLING/make_init_cond.py"
BASE="/home/soulm/SWIFT-settling-build/examples/Planetary"
OUT="$BASE/IC_run_$RUN_ID"
LOG="$OUT/generate.log"

# --- 사전조건 ---
if [ ! -x "$PY" ]; then echo "FAIL: venv Python 없음: $PY"; exit 2; fi
if [ ! -f "$IC_SCRIPT" ]; then echo "FAIL: 생성 스크립트 없음: $IC_SCRIPT"; exit 2; fi
if [ -e "$OUT" ]; then echo "REFUSE: 출력 디렉터리가 이미 존재: $OUT (덮어쓰지 않음)"; exit 3; fi

mkdir -p "$OUT" || { echo "FAIL: 디렉터리 생성 실패: $OUT"; exit 2; }

export OMP_NUM_THREADS=8
export NUMBA_NUM_THREADS=8
export MKL_NUM_THREADS=8
export OPENBLAS_NUM_THREADS=8

cd "$OUT" || { echo "FAIL: cd 실패: $OUT"; exit 2; }

{
    echo "T9 IC 생성 실행"
    echo "RUN_ID=$RUN_ID"
    echo "시작: $(date -Is)"
    echo "출력: $OUT"
    echo "venv: $("$PY" --version 2>&1) ($PY)"
    echo "스크립트: $IC_SCRIPT"
    echo "스크립트 SHA-256: $(sha256sum "$IC_SCRIPT" | cut -d' ' -f1)"
    echo "스레드: OMP/NUMBA/MKL/OPENBLAS=8"
} | tee "$LOG"

# --- 생성 ---
echo "생성 시작: $(date -Is)" | tee -a "$LOG"
"$PY" "$IC_SCRIPT" 2>&1 | tee -a "$LOG"
RC=${PIPESTATUS[0]}
echo "생성 종료: $(date -Is), exit_code=$RC" | tee -a "$LOG"
if [ "$RC" -ne 0 ]; then
    echo "FAIL: 생성 실패 exit=$RC. 부분 산출물과 로그: $OUT"
    exit 5
fi

# --- 검증 ---
echo | tee -a "$LOG"
echo "==== 검증" | tee -a "$LOG"
"$PY" - "$OUT" 2>&1 <<'PYEOF' | tee -a "$LOG"
import os
import sys

import h5py
import numpy as np

out = sys.argv[1]
M_E = 5.9724e24
U_M = 1e24  # make_init_cond.py의 Conversions(m=1e24)
fails = 0


def line(status, item, msg):
    global fails
    print("%-4s | %-26s | %s" % (status, item, msg))
    if status == "FAIL":
        fails += 1


targets = [
    ("demo_target_profile.hdf5", None),
    ("demo_impactor_profile.hdf5", None),
    ("demo_target_n50.hdf5", 0.887 * M_E / U_M),
    ("demo_impactor_n50.hdf5", 0.133 * M_E / U_M),
]

for fn, m_exp in targets:
    path = os.path.join(out, fn)
    if not os.path.isfile(path):
        line("FAIL", fn, "파일 없음")
        continue
    size = os.path.getsize(path)
    try:
        with h5py.File(path, "r") as f:
            keys = list(f.keys())
            if m_exp is None:
                if size > 1024 and len(keys) >= 1:
                    line("PASS", fn, "%.2f MB, datasets=%d, %s" % (size / 1e6, len(keys), keys[:6]))
                else:
                    line("FAIL", fn, "%.2f MB, datasets=%d" % (size / 1e6, len(keys)))
                continue
            missing = [g for g in ("Header", "PartType0", "Units") if g not in f]
            if missing:
                line("FAIL", fn, "그룹 누락: %s (keys=%s)" % (missing, keys))
                continue
            p0 = f["PartType0"]
            n = p0["Coordinates"].shape[0]
            mtot = float(np.sum(p0["Masses"][:]))
            ids = p0["MaterialIDs"][:] if "MaterialIDs" in p0 else None
            has_s = "Entropies" in p0
            flag = f["Header"].attrs.get("Flag_Entropy_ICs", "없음")
            line("PASS", fn, "%.2f MB, N=%d, 질량=%.4f (기대 %.4f)" % (size / 1e6, n, mtot, m_exp))
            line("INFO", fn + " Header", "Entropies=%s, Flag_Entropy_ICs=%s (0이면 SWIFT가 시작 시 u→s 변환)" % (has_s, flag))
            if ids is not None:
                u, c = np.unique(ids, return_counts=True)
                desc = ", ".join("%d:%d" % (int(a), int(b)) for a, b in zip(u, c))
                line("PASS", fn + " MaterialID", desc)
            else:
                line("FAIL", fn, "MaterialIDs 없음")
            if abs(mtot - m_exp) / m_exp > 0.01:
                line("FAIL", fn, "총질량 편차 1% 초과")
            if not has_s:
                line("FAIL", fn, "Entropies 없음 (do_entropies=True 산출물이어야 함)")
    except Exception as e:  # noqa: BLE001
        line("FAIL", fn, "HDF5 열기 실패: %s" % e)

print()
print("검증 FAIL 수: %d" % fails)
sys.exit(0 if fails == 0 else 1)
PYEOF
VRC=${PIPESTATUS[0]}

echo | tee -a "$LOG"
echo "==== SHA-256" | tee -a "$LOG"
sha256sum demo_target_profile.hdf5 demo_impactor_profile.hdf5 demo_target_n50.hdf5 demo_impactor_n50.hdf5 2>&1 | tee -a "$LOG"

echo | tee -a "$LOG"
echo "==== 요약" | tee -a "$LOG"
echo "RUN_ID=$RUN_ID OUT=$OUT" | tee -a "$LOG"
echo "생성 exit=$RC 검증 exit=$VRC" | tee -a "$LOG"
if [ "$VRC" -ne 0 ]; then
    echo "결과: 검증 FAIL 항목 있음" | tee -a "$LOG"
    exit 1
fi
echo "결과: 생성·검증 통과" | tee -a "$LOG"
exit 0
