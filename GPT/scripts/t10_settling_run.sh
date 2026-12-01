#!/usr/bin/env bash
################################################################################
# T10 settling runner v2 (EXECUTES SWIFT fixed-entropy settling)
#
# 실행: bash t10_settling_run.sh <RUN_ID> [IC_RUN]
#   예: bash t10_settling_run.sh 20261201a 20261201a
#   재실행은 반드시 새 RUN_ID: bash t10_settling_run.sh 20261201a_2 20261201a
#
# v2 변경 (2026-12-01, 검토 지시 1~8 반영):
#   1. 출력 디렉터리는 RUN_ID 기준: settling_run_<RUN_ID>_<body>
#   2. YAML 수정은 블록 범위를 인식하는 Python 편집기 사용
#      - InitialConditions:file_name 정확히 1회 교체(사전 assert)
#      - Restarts 블록 안에서만 enable/onexit/delta_hours 설정
#      - 다른 enable 설정은 건드리지 않음. diff 줄 수 검증
#   3. delta_hours는 Restarts 블록 내부에만 삽입
#   4. 스냅샷·restart 파일을 디렉터리 전체에서 탐색해 보고
#   5. 원본 YAML SHA-256 사전/사후 비교(불변 확인)
#   6. 종료 코드(swift/검증)를 로그에 명시 기록
#   7. 최근 3개 스냅샷 안정화 추세 표시(INFO, 합격 기준 아님)
#
# 중단·재개:
#   - Ctrl+C 후 같은 디렉터리에서
#     /home/soulm/SWIFT-settling-build/swift --hydro --self-gravity --threads=8 \
#         --restart demo_<body>_n50.yml
#     (--restart는 인자 없는 플래그. README 103행, NOT TESTED)
#   - restart 파일: <run dir>/restart_000000.rst (src/restart.c:69 형식)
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
case "$IC_RUN" in
    *[!A-Za-z0-9_-]*) echo "FAIL: IC_RUN 문자 오류: $IC_RUN"; exit 2 ;;
esac

SWIFT="${SWIFT_BIN:-/home/soulm/SWIFT-settling-build/swift}"
BASE="${T10_BASE:-/home/soulm/SWIFT-settling-build/examples/Planetary}"
SRC_YML_DIR="$BASE/DemoImpactInitCond"
IC_DIR="$BASE/IC_run_$IC_RUN"
VENV="${T10_VENV:-/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv}"
PY="$VENV/bin/python"
THREADS=8

if [ ! -x "$SWIFT" ]; then echo "FAIL: swift 없음: $SWIFT"; exit 2; fi
if [ ! -d "$IC_DIR" ]; then echo "FAIL: IC 디렉터리 없음: $IC_DIR"; exit 2; fi
if [ ! -x "$PY" ]; then echo "FAIL: venv python 없음: $PY"; exit 2; fi

# 사전조건: 두 디렉터리가 모두 비어 있어야 시작
for body in target impactor; do
    DIR="$BASE/settling_run_${RUN_ID}_${body}"
    if [ -e "$DIR" ]; then
        echo "REFUSE: 이미 존재: $DIR (새 RUN_ID를 쓰세요)"
        exit 3
    fi
done

FAILED=0
SUMMARY=""

for body in target impactor; do
    DIR="$BASE/settling_run_${RUN_ID}_${body}"
    SRC_YML="$SRC_YML_DIR/demo_${body}_n50.yml"
    YML="$DIR/demo_${body}_n50.yml"
    LOG="$DIR/run.log"
    echo
    echo "########## $body -> $DIR"
    if [ ! -f "$SRC_YML" ]; then echo "FAIL: 원본 YAML 없음: $SRC_YML"; exit 2; fi
    mkdir -p "$DIR/snapshots" || exit 2
    SRC_SHA_BEFORE=$(sha256sum "$SRC_YML" | cut -d' ' -f1)
    cp "$SRC_YML" "$YML" || exit 2

    "$PY" - "$SRC_YML" "$YML" "$body" "$IC_RUN" <<'YEDIT'
import re
import sys

src, dst, body, ic_run = sys.argv[1:5]
text = open(src, encoding="utf-8").read()
lines = text.splitlines(keepends=True)


def block_range(name):
    for i, l in enumerate(lines):
        if l.rstrip("\n") == name + ":":
            start = i
            break
    else:
        raise SystemExit("FAIL: %s 블록 없음" % name)
    end = len(lines)
    for j in range(start + 1, len(lines)):
        s = lines[j]
        if s.strip() and not s[0].isspace():
            end = j
            break
    return start, end


def set_param(name, key, value):
    start, end = block_range(name)
    pat = re.compile(r"^(\s+)" + re.escape(key) + r":\s*(\S+)(.*?)(\n?)$")
    for j in range(start + 1, end):
        m = pat.match(lines[j])
        if m:
            lines[j] = m.group(1) + key + ": " + value + m.group(3) + "\n"
            return "updated"
    k = end
    while k > start + 1 and lines[k - 1].strip() == "":
        k -= 1
    lines.insert(k, "    " + key + ": " + value + "\n")
    return "inserted"


# 1) InitialConditions:file_name 정확히 1회
ic_rel = "../IC_run_%s/demo_%s_n50.hdf5" % (ic_run, body)
start, end = block_range("InitialConditions")
cnt = 0
for j in range(start + 1, end):
    if re.match(r"^\s+file_name:", lines[j]):
        cnt += 1
        m = re.match(r"^(\s+)file_name:\s*\S+(.*?)(\n?)$", lines[j])
        lines[j] = m.group(1) + "file_name:  " + ic_rel + m.group(2) + "\n"
if cnt != 1:
    raise SystemExit("FAIL: InitialConditions:file_name %d개(1개여야 함)" % cnt)

# 2) Restarts 블록만 수정
acts = [set_param("Restarts", "enable", "1"),
        set_param("Restarts", "onexit", "1"),
        set_param("Restarts", "delta_hours", "0.5")]

out = "".join(lines)
open(dst, "w", encoding="utf-8").write(out)

# 3) 사후 검증
chk = []
chk.append(("file_name 교체 1회", out.count(ic_rel) == 1))
chk.append(("delta_hours 1회", out.count("delta_hours") == 1))
chk.append(("onexit 1회", out.count("onexit") == 1))
nl = out.splitlines(keepends=True)
rs, re_ = block_range("Restarts")
inside = "".join(nl[rs:re_])
chk.append(("Restarts:enable=1", len(re.findall(r"^\s+enable:\s*1\b", inside, re.M)) == 1))
chk.append(("Restarts:onexit=1", len(re.findall(r"^\s+onexit:\s*1\b", inside, re.M)) == 1))
chk.append(("Restarts:delta_hours=0.5", len(re.findall(r"^\s+delta_hours:\s*0\.5\b", inside, re.M)) == 1))

# InitialConditions/Restarts 이외 블록은 원본과 완전히 같아야 한다
def blocks(ls):
    out_b = {}
    cur = None
    for l in ls:
        if l.strip() and not l[0].isspace() and l.rstrip("\n").endswith(":"):
            cur = l.rstrip("\n")[:-1]
            out_b[cur] = []
        elif cur is not None:
            out_b[cur].append(l)
    return out_b

bs, bd = blocks(text.splitlines(keepends=True)), blocks(nl)
others_same = True
for name in bs:
    if name in ("InitialConditions", "Restarts"):
        continue
    if bs[name] != bd.get(name):
        others_same = False
        print("FAIL | yaml | 블록 변경됨: " + name)
chk.append(("다른 블록 불변", others_same))
bad = [n for n, ok in chk if not ok]
for n, ok in chk:
    print(("PASS | yaml | " if ok else "FAIL | yaml | ") + n)
print("YAML action: " + ", ".join(acts))
print("---- Restarts 블록 ----")
print(inside.rstrip())
sys.exit(1 if bad else 0)
YEDIT
    YRC=$?
    if [ "$YRC" -ne 0 ]; then
        echo "FAIL: YAML 편집 검증 실패($body). 원본 YAML은 수정하지 않았음."
        rmdir "$DIR/snapshots" "$DIR" 2>/dev/null
        exit 2
    fi

    # diff 줄 수·내용 검증
    ND=$(diff -u "$SRC_YML" "$YML" | grep -c '^[+-][^+-]')
    echo "YAML diff 변경 줄 수: $ND (기대 6)"
    diff -u "$SRC_YML" "$YML" | grep '^[+-][^+-]' | tee "$DIR/yaml.diff"
    if [ "$ND" -gt 6 ]; then
        echo "FAIL: 예상 밖 변경 줄이 있음($ND>6). 실행 중단."
        exit 2
    fi

    # 경로 검증 ($BASE 기준, 사전검증 E-036과 동일)
    for f in "$BASE/EoSTables/ANEOS_forsterite_S19.txt" "$BASE/EoSTables/ANEOS_Fe85Si15_S20.txt" "$BASE/IC_run_${IC_RUN}/demo_${body}_n50.hdf5"; do
        if [ ! -r "$f" ]; then
            echo "FAIL: 경로 읽기 불가: $f"
            rmdir "$DIR/snapshots" "$DIR" 2>/dev/null
            exit 2
        fi
    done
    echo "IC  : $(grep 'file_name:' "$YML" | sed 's/#.*//')"
    echo "EOS : $(readlink -f "$BASE/EoSTables/ANEOS_forsterite_S19.txt")"

    cd "$DIR" || exit 2
    {
        echo "T10 settling $body"
        echo "RUN_ID=$RUN_ID IC_RUN=$IC_RUN"
        echo "시작: $(date -Is)"
        echo "swift: $SWIFT ($(sha256sum "$SWIFT" | cut -c1-12)…)"
        echo "YAML SHA-256: $(sha256sum "$YML" | cut -d' ' -f1)"
        echo "IC SHA-256: $(sha256sum "$BASE/IC_run_${IC_RUN}/demo_${body}_n50.hdf5" | cut -d' ' -f1)"
        echo "threads=$THREADS"
    } | tee "$LOG"

    "$SWIFT" --hydro --self-gravity --threads="$THREADS" "demo_${body}_n50.yml" 2>&1 | tee -a "$LOG"
    RC=${PIPESTATUS[0]}
    echo "종료: $(date -Is), swift_exit_code=$RC" | tee -a "$LOG"
    SRC_SHA_AFTER=$(sha256sum "$SRC_YML" | cut -d' ' -f1)
    if [ "$SRC_SHA_BEFORE" != "$SRC_SHA_AFTER" ]; then
        echo "FAIL: 원본 YAML이 변경됨: $SRC_YML"
        FAILED=1
    fi
    if [ "$RC" -ne 0 ]; then
        echo "FAIL: SWIFT 실행 실패($body) exit=$RC. 로그: $LOG"
        SUMMARY="$SUMMARY $body(swift=$RC)"
        FAILED=1
        continue
    fi

    # 스냅샷·restart 파일 탐색 (snapshots/ 및 실행 디렉터리 전체)
    mapfile -t SNAPS < <(find "$DIR" -maxdepth 2 -name "demo_${body}_n50_*.hdf5" | sort)
    NSNAP=${#SNAPS[@]}
    NRST=$(find "$DIR" -maxdepth 1 -name "*.rst" | wc -l)
    echo "스냅샷 ${NSNAP}개, restart ${NRST}개" | tee -a "$LOG"
    find "$DIR" -maxdepth 2 -name "demo_${body}_n50_*.hdf5" -printf '  %p\n' | tee -a "$LOG"
    find "$DIR" -maxdepth 1 -name "*.rst" -printf '  %p\n' | tee -a "$LOG"
    if [ "$NSNAP" -lt 2 ]; then
        echo "FAIL: 스냅샷 부족($body): $NSNAP"
        SUMMARY="$SUMMARY $body(snap=$NSNAP)"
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
pat = "demo_%s_n50_*.hdf5" % body
snaps = sorted(glob.glob(os.path.join(d, "snapshots", pat)) +
               glob.glob(os.path.join(d, pat)))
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

# 안정화 추세: 최근 3개 스냅샷 (INFO, 합격 기준 아님)
trend = snaps[-3:]
rows = [(os.path.basename(s), metrics(s)) for s in trend]
print("")
print("  안정화 추세(최근 %d개, INFO):" % len(rows))
print("  snapshot                       M          R90        KE         hmax")
for name, mm in rows:
    print("  %-28s %-10.5f %-10.5f %-10.4g %-10.5f" %
          (name, mm["M"], mm["R90"], mm["KE"], mm["hmax"]))
if len(rows) >= 2:
    p, q_ = rows[-2][1], rows[-1][1]
    print("  마지막 쌍 변화: R90 %+.3f%% | KE %+.3f%% | hmax %+.3f%%" %
          (100 * (q_["R90"] - p["R90"]) / p["R90"],
           100 * (q_["KE"] - p["KE"]) / p["KE"] if p["KE"] else 0.0,
           100 * (q_["hmax"] - p["hmax"]) / p["hmax"]))
print("  제안 기준(미적용): 마지막 쌍 R90 변화 <1%, KE 증가 <5% — 승인 후 적용")
print("검증 FAIL 수: %d" % fails)
sys.exit(0 if fails == 0 else 1)
PYEOF
    VRC=${PIPESTATUS[0]}
    echo "검증 exit_code=$VRC ($body)" | tee -a "$LOG"
    if [ "$VRC" -ne 0 ]; then
        echo "FAIL: 검증 실패($body) verify_exit=$VRC"
        SUMMARY="$SUMMARY $body(verify=$VRC)"
        FAILED=1
    else
        SUMMARY="$SUMMARY $body(ok)"
    fi
done

echo
echo "요약:$SUMMARY"
if [ "$FAILED" -ne 0 ]; then
    echo "결과: FAIL 항목 있음. 로그와 산출물을 보존한다."
    exit 1
fi
echo "결과: T10 settling 두 천체 생성·검증 통과 (RUN_ID=$RUN_ID, IC_RUN=$IC_RUN)"
exit 0
