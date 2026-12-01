#!/usr/bin/env bash
################################################################################
# T9 IC generation preflight (READ-ONLY)
#
# 목적: make_init_cond.py로 원시지구/테이아 초기조건을 생성하기 전에
#       환경(venv, WoMa, EOS 테이블, 스크립트, 경로, 자원)을 확인한다.
#       이 스크립트는 아무것도 생성·수정·삭제하지 않는다.
#
# 실행: bash t9_ic_preflight.sh
# 출력: 항목별 PASS / FAIL / INFO / MISSING + 요약표
# 종료 코드: 0 = FAIL 없음, 1 = FAIL 있음
#
# 작성: Manus, 2026-12-01
################################################################################
set -u

VENV="/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv"
PY="$VENV/bin/python"
SETTLING="/home/soulm/SWIFT-settling-build/examples/Planetary/DemoImpactInitCond"
IC_SCRIPT="$SETTLING/make_init_cond.py"
IC_BAK="$IC_SCRIPT.bak"
BASE="/home/soulm/SWIFT-settling-build/examples/Planetary"

EOS_FORST="81ca291e96262aea8f1006233a01764f96bac703d37533c65b27d7ed4013f1c7"
EOS_FE="db28af227d7f9f8be58dac5f55581122966a8a05ee7caee035a2a02c91cf44a4"
IC_PREFIX="adb40a8a"
BAK_PREFIX="91d8f0d2"

LOG="/tmp/t9_ic_preflight_$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1

N_PASS=0; N_FAIL=0; N_INFO=0
pass_() { N_PASS=$((N_PASS+1)); echo "PASS | $1 | $2"; }
fail_() { N_FAIL=$((N_FAIL+1)); echo "FAIL | $1 | $2"; }
info_() { N_INFO=$((N_INFO+1)); echo "INFO | $1 | $2"; }
head_() { echo; echo "==== [$1] $2"; }

echo "T9 IC 생성 사전 검증 (읽기 전용)"
echo "시작: $(date -Is)"
echo "로그: $LOG"

head_ 1 "venv Python"
if [ -x "$PY" ]; then
    pass_ "venv" "실행 가능: $PY ($("$PY" --version 2>&1))"
else
    fail_ "venv" "없음 또는 실행 불가: $PY"
fi

head_ 2 "venv 모듈 import 및 버전"
if [ -x "$PY" ]; then
    if "$PY" - <<'PYEOF'
import importlib.metadata as md
mods = ["woma", "seagen", "h5py", "numpy", "numba", "scipy"]
bad = []
for m in mods:
    try:
        __import__(m)
        print("  %-8s %s IMPORT OK" % (m, md.version(m)))
    except Exception as e:  # noqa: BLE001
        bad.append(m)
        print("  %-8s IMPORT FAIL: %s" % (m, e))
raise SystemExit(0 if not bad else 1)
PYEOF
    then
        pass_ "import" "6종 import 성공"
    else
        fail_ "import" "일부 모듈 import 실패"
    fi
else
    fail_ "import" "venv Python 없음"
fi

head_ 3 "WoMa 자체 EOS 테이블 (패키지 woma/data)"
if [ -x "$PY" ]; then
    WOMA_DATA="$("$PY" -c 'import os, woma; print(os.path.join(os.path.dirname(woma.__file__), "data"))' 2>/dev/null)"
    echo "  경로: ${WOMA_DATA:-<확인 불가>}"
    if [ -n "$WOMA_DATA" ] && [ -d "$WOMA_DATA" ]; then
        NTXT=$(find "$WOMA_DATA" -maxdepth 1 -name '*.txt' | wc -l)
        NNPY=$(find "$WOMA_DATA" -maxdepth 1 -name '*.npy' | wc -l)
        info_ "woma_data" "txt ${NTXT}개, npy ${NNPY}개 (sdist 기준 기대: txt 14, npy 6)"
        H1=$(sha256sum "$WOMA_DATA/ANEOS_forsterite_S19.txt" 2>/dev/null | cut -d' ' -f1)
        H2=$(sha256sum "$WOMA_DATA/ANEOS_Fe85Si15_S20.txt" 2>/dev/null | cut -d' ' -f1)
        if [ "$H1" = "$EOS_FORST" ]; then pass_ "EOS forsterite" "SHA-256 일치 ($H1)"; else fail_ "EOS forsterite" "SHA-256 불일치: ${H1:-없음}"; fi
        if [ "$H2" = "$EOS_FE" ]; then pass_ "EOS Fe85Si15" "SHA-256 일치 ($H2)"; else fail_ "EOS Fe85Si15" "SHA-256 불일치: ${H2:-없음}"; fi
    else
        fail_ "woma_data" "woma/data 디렉터리 확인 불가"
    fi
else
    fail_ "woma_data" "venv Python 없음"
fi

head_ 4 "WoMa 1.5.0 API 시그니처"
if [ -x "$PY" ]; then
    if "$PY" - <<'PYEOF'
import inspect
import woma
names = ["Planet", "ParticlePlanet", "impact_pos_vel_b_v_c_t",
         "load_eos_tables", "save_particle_data", "Conversions"]
missing = [n for n in names if not hasattr(woma, n)]
print("  MISSING:", missing if missing else "none")
sig = ""
if hasattr(woma, "impact_pos_vel_b_v_c_t"):
    sig = str(inspect.signature(woma.impact_pos_vel_b_v_c_t))
    print("  impact_pos_vel_b_v_c_t" + sig)
need = ["b", "v_c", "t", "R_t", "R_i", "M_t", "M_i"]
absent = [k for k in need if k not in sig]
print("  시그니처 누락 인자:", absent if absent else "none")
raise SystemExit(0 if not missing and not absent else 1)
PYEOF
    then
        pass_ "woma_api" "함수 6종 존재, impact 시그니처 인자 확인"
    else
        fail_ "woma_api" "함수 또는 시그니처 불일치"
    fi
else
    fail_ "woma_api" "venv Python 없음"
fi

head_ 5 "생성 스크립트 (settling 트리 수정본)"
if [ -f "$IC_SCRIPT" ]; then
    SHA=$(sha256sum "$IC_SCRIPT" | cut -d' ' -f1)
    case "$SHA" in
        "$IC_PREFIX"*) pass_ "ic_script" "SHA-256 ${SHA:0:12}… (기대 접두부 $IC_PREFIX 일치)" ;;
        *) fail_ "ic_script" "SHA-256 ${SHA:0:12}… (기대 접두부 $IC_PREFIX 불일치)" ;;
    esac
    NLINES=$(wc -l < "$IC_SCRIPT")
    NCR=$(grep -c $'\r' "$IC_SCRIPT" || true)
    info_ "line_endings" "총 ${NLINES}줄, CR 포함 ${NCR}줄"
    NLINE=$(grep -n "N = 10" "$IC_SCRIPT" | head -3)
    echo "  N 정의: ${NLINE:-<없음>}"
    case "$NLINE" in
        *"10 ** 5"*|*"10**5"*) pass_ "N_value" "N = 10**5 확인" ;;
        *) fail_ "N_value" "N = 10**5 미확인" ;;
    esac
else
    fail_ "ic_script" "없음: $IC_SCRIPT"
fi
if [ -f "$IC_BAK" ]; then
    SHA=$(sha256sum "$IC_BAK" | cut -d' ' -f1)
    case "$SHA" in
        "$BAK_PREFIX"*) pass_ "ic_bak" "SHA-256 ${SHA:0:12}… (릴리스 원본 접두부 $BAK_PREFIX)" ;;
        *) info_ "ic_bak" "SHA-256 ${SHA:0:12}… (릴리스 접두부와 다름, 내용 확인 필요)" ;;
    esac
else
    info_ "ic_bak" ".bak 없음 (원본 보존 여부 확인 불가)"
fi

head_ 6 "출력 경로와 덮어쓰기 방지"
for f in demo_target_profile.hdf5 demo_impactor_profile.hdf5 demo_target_n50.hdf5 demo_impactor_n50.hdf5; do
    if [ -e "$SETTLING/$f" ]; then
        info_ "existing" "이미 존재: $SETTLING/$f (덮어쓰지 않음, 별도 디렉터리 사용)"
    fi
done
EXIST_RUNS=$(ls -d "$BASE"/IC_run_* 2>/dev/null | wc -l)
info_ "run_dirs" "기존 IC_run_* 디렉터리 ${EXIST_RUNS}개 (새 RUN_ID로 생성)"
info_ "cwd_side_effect" "WoMa set_up이 실행 CWD에 빈 data/ 디렉터리를 만들 수 있음"

head_ 7 "시스템 자원"
info_ "cpu" "nproc=$(nproc)"
info_ "mem" "$(free -m | awk 'NR==2{printf "MemTotal=%dMB MemAvailable=%dMB", $2, $7}')"
info_ "disk" "$(df -m /home/soulm | awk 'NR==2{printf "avail=%dMB (%s)", $4, $6}')"

head_ 8 "시스템 python3 (참고)"
SYSW=$("${SYS_PY:-python3}" -c 'import importlib.util as u; print("yes" if u.find_spec("woma") else "no")' 2>/dev/null)
info_ "sys_python3" "woma 설치 여부: ${SYSW:-확인 불가} (run.sh가 시스템 python3를 쓰면 실패하는 이유)"

echo
echo "==== 요약"
echo "PASS=$N_PASS FAIL=$N_FAIL INFO=$N_INFO"
echo "로그: $LOG"
echo "끝: $(date -Is)"
if [ "$N_FAIL" -gt 0 ]; then
    echo "결과: FAIL 항목이 있어 생성 준비 미완료"
    exit 1
fi
echo "결과: 사전 검증 통과 (FAIL 없음)"
exit 0
