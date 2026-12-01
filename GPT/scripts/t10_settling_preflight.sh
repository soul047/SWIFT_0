#!/usr/bin/env bash
################################################################################
# T10 settling preflight (READ-ONLY)
#
# 목적: RUN_ID 20261201a 자체 생성 IC로 fixed-entropy settling을 실행하기 전에
#       바이너리, IC 체크섬, EOS 상대경로, 신규 실행 디렉터리 관계, 자원을 검증한다.
#
# 실행: bash t10_settling_preflight.sh [RUN_ID]   (기본 RUN_ID=IC_RUN)
# 종료 코드: 0 = FAIL 없음, 1 = FAIL 있음
#
# 작성: Manus, 2026-12-01
################################################################################
set -u

IC_RUN="20261201a"
RUN_ID="${1:-$IC_RUN}"
SWIFT="/home/soulm/SWIFT-settling-build/swift"
SETTLING="/home/soulm/SWIFT-settling-build/examples/Planetary"
SRC_YML_DIR="$SETTLING/DemoImpactInitCond"
IC_DIR="$SETTLING/IC_run_$IC_RUN"
BASE="$SETTLING"
VENV="/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv"
PY="$VENV/bin/python"
EOS_DIR="$SETTLING/EoSTables"

LOG="/tmp/t10_settling_preflight_$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1

N_PASS=0; N_FAIL=0; N_INFO=0
pass_() { N_PASS=$((N_PASS+1)); echo "PASS | $1 | $2"; }
fail_() { N_FAIL=$((N_FAIL+1)); echo "FAIL | $1 | $2"; }
info_() { N_INFO=$((N_INFO+1)); echo "INFO | $1 | $2"; }
head_() { echo; echo "==== [$1] $2"; }

echo "T10 settling 사전 검증 (읽기 전용)"
echo "시작: $(date -Is)"
echo "로그: $LOG"

head_ 1 "settling 바이너리"
if [ -x "$SWIFT" ]; then
    pass_ "binary" "$SWIFT ($(sha256sum "$SWIFT" | cut -c1-12)…, $(stat -c%s "$SWIFT") B)"
    if "$SWIFT" --help 2>&1 | grep -qi "fixed entropy\|fixed-entropy"; then
        pass_ "binary_feature" "--help에 fixed entropy 문구 확인"
    else
        info_ "binary_feature" "--help에서 fixed entropy 문구 미확인 (E-024 기록과 대조 필요)"
    fi
else
    fail_ "binary" "없음 또는 실행 불가: $SWIFT"
fi

head_ 2 "IC 파일과 체크섬 (IC_run_$IC_RUN)"
for body in target impactor; do
    F="$IC_DIR/demo_${body}_n50.hdf5"
    if [ -f "$F" ]; then
        H=$(sha256sum "$F" | cut -d' ' -f1)
        pass_ "ic_$body" "$(stat -c%s "$F") B, SHA-256 $H"
        if [ -f "$IC_DIR/generate.log" ]; then
            if grep -q "$H" "$IC_DIR/generate.log"; then
                pass_ "ic_${body}_log" "generate.log 해시와 일치"
            else
                info_ "ic_${body}_log" "generate.log에서 동일 해시 미발견 (로그 내용 확인 필요)"
            fi
        else
            info_ "ic_${body}_log" "generate.log 없음"
        fi
    else
        fail_ "ic_$body" "파일 없음: $F"
    fi
done

head_ 3 "IC HDF5 내용"
if [ -x "$PY" ] && [ -f "$IC_DIR/demo_target_n50.hdf5" ]; then
    "$PY" - "$IC_DIR" <<'PYEOF'
import os, sys
import h5py
import numpy as np
d = sys.argv[1]
bad = 0
for body in ("target", "impactor"):
    p = os.path.join(d, "demo_%s_n50.hdf5" % body)
    with h5py.File(p, "r") as f:
        n = f["PartType0/Coordinates"].shape[0]
        m = float(np.sum(f["PartType0/Masses"][:]))
        s = "Entropies" in f["PartType0"]
        flag = f["Header"].attrs.get("Flag_Entropy_ICs", "?")
        print("  %-8s N=%d 질량=%.4f Entropies=%s Flag=%s" % (body, n, m, s, flag))
        if not s:
            bad += 1
raise SystemExit(0 if bad == 0 else 1)
PYEOF
    if [ $? -eq 0 ]; then pass_ "ic_content" "N·질량·Entropies 확인"; else fail_ "ic_content" "Entropies 누락"; fi
else
    fail_ "ic_content" "venv 또는 IC 없음"
fi

head_ 4 "EOS 상대경로와 신규 실행 디렉터리 관계"
for body in target impactor; do
    RUN_DIR="$BASE/settling_run_${RUN_ID}_${body}"
    if [ -e "$RUN_DIR" ]; then
        fail_ "run_dir_$body" "이미 존재: $RUN_DIR (덮어쓰지 않음)"
        continue
    fi
    info_ "run_dir_$body" "신규: $RUN_DIR"
    # 신규 디렉터리에서 YAML 상대경로가 가리킬 절대경로를 계산한다.
    # 실행 디렉터리는 $BASE 바로 아래에 생기므로 그 ../ 는 $BASE와 같다.
    # (아직 없는 디렉터리를 경유하는 readlink -f 는 실패하므로 $BASE로 계산한다.)
    EOS1=$(readlink -f "$BASE/EoSTables/ANEOS_forsterite_S19.txt" 2>/dev/null)
    EOS2=$(readlink -f "$BASE/EoSTables/ANEOS_Fe85Si15_S20.txt" 2>/dev/null)
    IC=$(readlink -f "$BASE/IC_run_${IC_RUN}/demo_${body}_n50.hdf5" 2>/dev/null)
    if [ -r "$EOS1" ] && [ -r "$EOS2" ]; then
        pass_ "eos_rel_$body" "../EoSTables → $EOS_DIR (읽기 가능)"
    else
        fail_ "eos_rel_$body" "../EoSTables 해석 실패: ${EOS1:-없음}"
    fi
    if [ -r "$IC" ]; then
        pass_ "ic_rel_$body" "../IC_run_$IC_RUN → 읽기 가능"
    else
        fail_ "ic_rel_$body" "상대경로 해석 실패: ${IC:-없음}"
    fi
done

head_ 5 "YAML 원본과 파라미터"
for body in target impactor; do
    Y="$SRC_YML_DIR/demo_${body}_n50.yml"
    if [ -f "$Y" ]; then
        TE=$(grep -E "time_end:" "$Y" | awk '{print $2}')
        DT=$(grep -E "delta_time:" "$Y" | head -1 | awk '{print $2}')
        pass_ "yaml_$body" "time_end=$TE, snapshot delta=$DT, $(sha256sum "$Y" | cut -c1-12)…"
    else
        fail_ "yaml_$body" "없음: $Y"
    fi
done

head_ 6 "자원"
info_ "cpu" "nproc=$(nproc)"
info_ "mem" "$(free -m | awk 'NR==2{printf "MemTotal=%dMB MemAvailable=%dMB", $2, $7}')"
info_ "disk" "$(df -m /home/soulm | awk 'NR==2{printf "avail=%dMB (%s)", $4, $6}')"

echo
echo "==== 요약"
echo "PASS=$N_PASS FAIL=$N_FAIL INFO=$N_INFO"
echo "로그: $LOG"
echo "끝: $(date -Is)"
if [ "$N_FAIL" -gt 0 ]; then
    echo "결과: FAIL 항목이 있어 T10 실행 준비 미완료"
    exit 1
fi
echo "결과: T10 사전 검증 통과 (FAIL 없음)"
exit 0
