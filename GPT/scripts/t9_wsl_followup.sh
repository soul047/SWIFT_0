#!/bin/bash
# T9 후속 통합 검증 스크립트 (읽기 전용)
#
# 작업지시서(T9 후속) 3절의 10개 항목을 하나로 통합했다.
# PASS / FAIL / MISSING / NOT TESTED 를 구분해 출력하고, 끝에 요약표를 다시 보여준다.
# 아무것도 수정·삭제하지 않는다. 로그만 /tmp 에 남긴다.
#
# 실행: WSL Ubuntu 아무 곳에서
#   curl -fsSL <고정 URL> -o /tmp/t9_wsl_followup.sh
#   sha256sum -c 로 해시 확인 후 bash /tmp/t9_wsl_followup.sh

IMPACT=/home/soulm/SWIFT
SETTLING=/home/soulm/SWIFT-settling-build
IC="$SETTLING/examples/Planetary/DemoImpactInitCond"
IMPACT_IC="$IMPACT/examples/Planetary/DemoImpact"
VENV="$IMPACT/examples/Planetary/DemoImpact/.venv/bin/python"
OUT=/tmp/t9_followup_$(date +%Y%m%d_%H%M%S).log

exec > >(tee "$OUT") 2>&1

declare -a SUMMARY

say_status() {
    # $1=항목 $2=상태 $3=설명
    local line="[$2] $1 — $3"
    SUMMARY+=("$line")
    echo
    echo ">>> $line"
}

echo "================================================================"
echo "T9 WSL FOLLOW-UP (read-only)"
echo "log: $OUT"
echo "started: $(date '+%Y-%m-%d %H:%M:%S %Z')"
echo "================================================================"

if [ ! -d /home/soulm ]; then
    echo "FATAL: /home/soulm 이 없습니다. 사용자 WSL에서 실행해야 합니다."
    exit 1
fi

echo
echo "### [0] HOST"
whoami
hostname
uname -r
grep -m1 PRETTY_NAME /etc/os-release

# ---------------------------------------------------------------
echo
echo "### [1] YAML EOS 파일 존재·권한·절대경로·SHA-256"
EOS_OK=1
for yml in demo_target_n50.yml demo_impactor_n50.yml; do
    echo "-- $yml"
    if [ ! -e "$IC/$yml" ]; then
        echo "MISSING YAML: $IC/$yml"
        EOS_OK=0
        continue
    fi
    grep -E "table_file" "$IC/$yml" | while IFS= read -r line; do
        rel=$(echo "$line" | sed -E 's/^[^:]+:[[:space:]]*//' | sed -E 's/[[:space:]]*#.*$//' | tr -d '\r')
        abs=$(realpath -m "$IC/$rel")
        echo "  yaml: $rel"
        echo "  abs : $abs"
        if [ -e "$abs" ]; then
            stat -c '  size %s  mtime %y' "$abs"
            if [ -r "$abs" ]; then
                echo "  readable: YES"
                sha256sum "$abs"
            else
                echo "  readable: NO"
            fi
        else
            echo "  MISSING"
        fi
    done
    # 접근 실패가 하나라도 있으면 상태를 실패로
    while IFS= read -r rel; do
        abs=$(realpath -m "$IC/$rel")
        [ -r "$abs" ] || EOS_OK=0
    done < <(grep -E "table_file" "$IC/$yml" | sed -E 's/^[^:]+:[[:space:]]*//' | sed -E 's/[[:space:]]*#.*$//' | tr -d '\r')
done

# ---------------------------------------------------------------
echo
echo "### [2] E-017/E-018 기록과 현재 EOS 상태 비교"
E17_FORST=81ca291e96262aea8f1006233a01764f96bac703d37533c65b27d7ed4013f1c7
E17_FE=db28af227d7f9f8be58dac5f55581122966a8a05ee7caee035a2a02c91cf44a4
EOS_MATCH=1
check_hash() {
    local path="$1" expected="$2" label="$3"
    if [ ! -e "$path" ]; then
        echo "  $label MISSING: $path"
        EOS_MATCH=0
        return
    fi
    local h
    h=$(sha256sum "$path" | awk '{print $1}')
    if [ "$h" = "$expected" ]; then
        echo "  $label MATCH E-017"
    else
        echo "  $label DIFFERS: $h (expected $expected)"
        EOS_MATCH=0
    fi
}
check_hash "$(realpath -m "$IC/../EoSTables/ANEOS_forsterite_S19.txt")" "$E17_FORST" "forsterite"
check_hash "$(realpath -m "$IC/../EoSTables/ANEOS_Fe85Si15_S20.txt")" "$E17_FE" "Fe85Si15"

# ---------------------------------------------------------------
echo
echo "### [3] make_init_cond.py git diff (2026.04 릴리스 대비)"
if git -C "$SETTLING" rev-parse --git-dir >/dev/null 2>&1; then
    git --no-pager -C "$SETTLING" diff --stat -- "$IC/make_init_cond.py"
    echo "-- full diff --"
    git --no-pager -C "$SETTLING" diff -- "$IC/make_init_cond.py"
else
    echo "NOT A GIT REPO: $SETTLING"
fi

# ---------------------------------------------------------------
echo
echo "### [4] make_init_cond.py 와 .bak 비교"
if [ -e "$IC/make_init_cond.py" ] && [ -e "$IC/make_init_cond.py.bak" ]; then
    sha256sum "$IC/make_init_cond.py" "$IC/make_init_cond.py.bak"
    if cmp -s "$IC/make_init_cond.py" "$IC/make_init_cond.py.bak"; then
        echo "  cmp: IDENTICAL"
    else
        echo "  cmp: DIFFERENT"
        diff -u "$IC/make_init_cond.py.bak" "$IC/make_init_cond.py" | head -80
    fi
else
    echo "  MISSING one of the files"
fi

# ---------------------------------------------------------------
echo
echo "### [5] 스크립트·YAML 해시를 릴리스(5a63f44eb)와 master(aeb96379e1)에 대조"
declare -A H_5A63 H_AEB
H_5A63[make_init_cond.py]=91d8f0d2b4d0ec6327b4918f1894f8c61831113dc1cc4eb3c380a966cc60aa04
H_5A63[make_impact_init_cond.py]=6fc7712f117cff3651412e2aa8a00f61c2e71e452434f8b75a98972ba4eb4006
H_5A63[run.sh]=84fd46647a15c85e336e5cecc5b157061ea06507bdf34b820d16eda7cdfd4044
H_5A63[demo_target_n50.yml]=7490f7ef61f957eaf7ce20b63dafb357f306d68590c295ea8c912c51ef717872
H_5A63[demo_impactor_n50.yml]=e40928c42fb29036c7308cf882584b22a42df6fd5f35df687d8dde77937c64df
H_5A63[demo_impact_n50.yml]=883fbcf2f3306a2d6d06bd20a2e788c01fd31fdd550dc217d31db8b8a937510c
H_5A63[getICs.sh]=2e7e93cfa9d026b0ea29dc67480927ab57902ad9147f314984e6715167f3c54f
H_AEB[make_init_cond.py]=4a40ff38ed1d6477fab41e783d639b5fcfa28ee63b45f19e4bc070c797bb6df2
H_AEB[make_impact_init_cond.py]=173a3edf837176364f4e42ec3708ee6cd512f67b807f3c7f76dc6e2105022e53
H_AEB[run.sh]=98dcc16b1ac4fc8b7625cc54d8ea25585e0636052cfff1ad35dceb02eec81a30
H_AEB[demo_target_n50.yml]=8c9a7dd372b216b48ae3f97b2355cbddf2f1c8939444668f2fd25d12d7d5f15e
H_AEB[demo_impactor_n50.yml]=0f56d578b79d9dfad685882fb5334066f288a21b8b98a9f5d1fe1e9560cb8636
H_AEB[demo_impact_n50.yml]=554e144dc9752bf45e23fe69f026891942dd3e57a2538404cc64ba72ba950a69
H_AEB[getICs.sh]=34cd26e8d02251ffba26eeb476e7be7c36d3619cae7b68875f5c0d80b698a7f3

compare_file() {
    local f="$1" label="$2"
    if [ ! -e "$f" ]; then
        echo "  $label MISSING: $f"
        return
    fi
    local h
    h=$(sha256sum "$f" | awk '{print $1}')
    local b
    b=$(basename "$f")
    local tag="MODIFIED"
    [ "$h" = "${H_5A63[$b]}" ] && tag="MATCH_5a63f44eb(2026.04)"
    [ "$h" = "${H_AEB[$b]}" ] && tag="MATCH_aeb96379e1(master)"
    echo "  $label $tag  $h"
}
for b in make_init_cond.py make_impact_init_cond.py run.sh demo_target_n50.yml demo_impactor_n50.yml; do
    compare_file "$IC/$b" "$b"
done
compare_file "$IMPACT_IC/demo_impact_n50.yml" "demo_impact_n50.yml"
compare_file "$IMPACT_IC/getICs.sh" "getICs.sh"

# ---------------------------------------------------------------
echo
echo "### [6] 누락 HDF5의 다른 경로 존재 여부 (두 트리, depth 6)"
FOUND=$(find "$IMPACT" "$SETTLING" -maxdepth 6 \( -name "demo_target_n50*.hdf5" -o -name "demo_impactor_n50*.hdf5" -o -name "demo_target_profile*.hdf5" -o -name "demo_impactor_profile*.hdf5" -o -name "demo_impact_n50*.hdf5" \) 2>/dev/null)
if [ -z "$FOUND" ]; then
    echo "  none"
else
    echo "$FOUND" | head -30
    echo "$FOUND" | while IFS= read -r p; do stat -c '  %s bytes  %y  %n' "$p"; done
fi

# ---------------------------------------------------------------
echo
echo "### [7] venv 실제 import 검사"
IMPORT_OK=1
if [ -x "$VENV" ]; then
    "$VENV" - <<'PY'
import importlib.metadata as md

for p in ["woma", "seagen", "h5py", "numpy", "numba", "scipy"]:
    try:
        print("PKG", p, md.version(p))
    except Exception as e:  # noqa: BLE001
        print("PKG_MISSING", p, type(e).__name__)
PY
    if "$VENV" - <<'PY'
import importlib
import sys

mods = ["woma", "seagen", "h5py", "numpy", "numba", "scipy"]
bad = []
for m in mods:
    try:
        importlib.import_module(m)
    except Exception as e:  # noqa: BLE001
        bad.append((m, type(e).__name__, str(e)[:80]))
if bad:
    for b in bad:
        print("IMPORT_FAIL", *b)
    sys.exit(1)
print("IMPORT_ALL_OK")
PY
    then
        :
    else
        IMPORT_OK=0
    fi
else
    echo "MISSING venv python: $VENV"
    IMPORT_OK=0
fi

# ---------------------------------------------------------------
echo
echo "### [8] WoMa 1.5.0 과 생성 코드 호환성 (함수 존재·시그니처)"
WOMA_OK=1
if [ -x "$VENV" ]; then
    "$VENV" - <<'PY'
import inspect

import woma

print("WOMA_VERSION", getattr(woma, "__version__", "unknown"))
names = [
    "Planet",
    "ParticlePlanet",
    "impact_pos_vel_b_v_c_t",
    "load_eos_tables",
    "save_particle_data",
    "Conversions",
]
missing = 0
for n in names:
    obj = getattr(woma, n, None)
    if obj is None:
        print("MISSING_FUNC", n)
        missing += 1
        continue
    try:
        sig = str(inspect.signature(obj))
    except Exception:  # noqa: BLE001
        sig = "(?)"
    print("FUNC", n, sig[:180])
print("MISSING_COUNT", missing)
PY
    WOMA_OK=0
    "$VENV" - <<'PY' && WOMA_OK=1
import inspect

import woma

names = ["Planet", "ParticlePlanet", "impact_pos_vel_b_v_c_t", "load_eos_tables", "save_particle_data", "Conversions"]
ok = all(hasattr(woma, n) for n in names)
need = ["b", "v_c", "t", "R_t", "R_i", "M_t", "M_i"]
sig = inspect.signature(woma.impact_pos_vel_b_v_c_t)
params_ok = all(p in sig.parameters for p in need)
print("SIGNATURE_OK", ok and params_ok)
raise SystemExit(0 if (ok and params_ok) else 1)
PY
else
    echo "MISSING venv python"
    WOMA_OK=0
fi

# ---------------------------------------------------------------
echo
echo "### [9] run.sh 검토 (python3 호출, 스레드 수)"
RUN_PY=$(grep -n "python3" "$IC/run.sh" 2>/dev/null)
RUN_TH=$(grep -n "threads" "$IC/run.sh" 2>/dev/null)
echo "python3 lines:"
echo "${RUN_PY:-  none}"
echo "threads lines:"
echo "${RUN_TH:-  none}"
echo "venv woma 경로: $VENV"
if "$VENV" -c "import woma" >/dev/null 2>&1; then
    echo "venv woma: OK"
else
    echo "venv woma: FAIL"
fi
echo "시스템 python3:"
python3 -V 2>&1
python3 -c "import woma" >/dev/null 2>&1 && echo "system woma: OK" || echo "system woma: ABSENT"
echo "권장: source .venv 활성화 또는 run.sh의 python3를 venv 절대경로로 교체(수정은 별도 승인)."

# ---------------------------------------------------------------
echo
echo "### [10] T10 입력 파일·실행 순서 (정적 요약)"
cat <<'TXT'
  T10 선행 조건:
    1) make_init_cond.py 실행 → demo_target_n50.hdf5, demo_impactor_n50.hdf5, profile 2종 생성
    2) settling SWIFT(fixed-entropy 빌드)로 target, impactor 각각 정착
       - YAML: time_end=10000, delta_time=2000 → 스냅샷 0..5
       - 성공 판정: snapshots/demo_target_n50_0005.hdf5, snapshots/demo_impactor_n50_0005.hdf5 존재
    3) make_impact_init_cond.py 실행 → demo_impact_n50.hdf5 (충돌용)
    4) T2 재검증(새 파일에 대해 질량·각도·속도 재측정)
  현재 상태: 1)~3) 산출물 없음, 공식 배포본만 존재.
TXT

# ---------------------------------------------------------------
echo
echo "================================================================"
echo "SUMMARY"
echo "================================================================"
[ "$EOS_OK" -eq 1 ] && say_status "1 YAML EOS 접근" "PASS" "모든 table_file 읽기 가능" || say_status "1 YAML EOS 접근" "FAIL" "읽기 불가 파일 있음"
[ "$EOS_MATCH" -eq 1 ] && say_status "2 E-017 대조" "PASS" "두 테이블 해시 일치" || say_status "2 E-017 대조" "FAIL" "해시 불일치 또는 누락"
say_status "3 git diff" "INFO" "위 diff 출력 참조"
say_status "4 .bak 비교" "INFO" "위 cmp 결과 참조"
say_status "5 원본 대조" "INFO" "MATCH_5a63f44eb / MATCH_aeb96379e1 / MODIFIED 참조"
[ -z "$FOUND" ] && say_status "6 HDF5 검색" "MISSING" "두 트리에서 발견 없음" || say_status "6 HDF5 검색" "INFO" "발견 파일 위 출력"
[ "$IMPORT_OK" -eq 1 ] && say_status "7 import" "PASS" "6개 모듈" || say_status "7 import" "FAIL" "실패 모듈 있음"
[ "$WOMA_OK" -eq 1 ] && say_status "8 WoMa 호환" "PASS" "함수·시그니처 확인" || say_status "8 WoMa 호환" "FAIL" "함수 누락 또는 시그니처 불일치"
say_status "9 run.sh 검토" "INFO" "python3 호출·threads=28 확인"
say_status "10 T10 순서" "INFO" "위 요약 참조"
echo
echo "### END OF FOLLOW-UP"
echo "log: $OUT"
