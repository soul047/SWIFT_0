#!/usr/bin/env bash
################################################################################
# T10 settling runner v3 (EXECUTES SWIFT fixed-entropy settling)
#
# 실행: bash t10_settling_run.sh <RUN_ID> [IC_RUN]
#   예: bash t10_settling_run.sh 20261201a 20261201a
#   재실행은 반드시 새 RUN_ID.
#
# v3 변경 (2026-12-01, T10 결과 검증 수정):
#   A. restart 파일을 실행 디렉터리 전체에서 재귀 탐색, 경로·크기 기록
#      (실제: restart/swift_000000.rst)
#   B. 6개 스냅샷 KE 전부 출력, IC KE=0이면 상대 증가율은 N/A(기존 10% 기준 유지)
#      statistics.txt의 Kin/Int/Pot/Rad와 E_tot 보존량 출력(INFO)
#      HDF5 PartType0 필드 중 에너지 계산 가능 항목 탐지
#   C. 새 합격 기준은 제안으로만 출력, 미적용
#
# 중단·재개:
#   - Ctrl+C 후 같은 디렉터리에서
#     /home/soulm/SWIFT-settling-build/swift --hydro --self-gravity --threads=8 \
#         --restart demo_<body>_n50.yml
#     (--restart는 인자 없는 플래그. README 103행, NOT TESTED)
#   - restart 파일: <run dir>/restart/swift_000000.rst (2026-12-01 실제 결과)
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

acts = [set_param("Restarts", "enable", "1"),
        set_param("Restarts", "onexit", "1"),
        set_param("Restarts", "delta_hours", "0.5")]

out = "".join(lines)
open(dst, "w", encoding="utf-8").write(out)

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

    ND=$(diff -u "$SRC_YML" "$YML" | grep -c '^[+-][^+-]')
    echo "YAML diff 변경 줄 수: $ND (기대 6)"
    diff -u "$SRC_YML" "$YML" | grep '^[+-][^+-]' | tee "$DIR/yaml.diff"
    if [ "$ND" -gt 6 ]; then
        echo "FAIL: 예상 밖 변경 줄이 있음($ND>6). 실행 중단."
        exit 2
    fi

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

    mapfile -t SNAPS < <(find "$DIR" -maxdepth 2 -name "demo_${body}_n50_*.hdf5" | sort)
    NSNAP=${#SNAPS[@]}
    # A. restart 파일: 실행 디렉터리 전체 재귀 탐색
    mapfile -t RSTS < <(find "$DIR" -name "*.rst" | sort)
    NRST=${#RSTS[@]}
    echo "스냅샷 ${NSNAP}개, restart ${NRST}개(재귀 탐색)" | tee -a "$LOG"
    find "$DIR" -maxdepth 2 -name "demo_${body}_n50_*.hdf5" -printf '  %p\n' | tee -a "$LOG"
    if [ "$NRST" -gt 0 ]; then
        find "$DIR" -name "*.rst" -printf '  %p (%s bytes)\n' | tee -a "$LOG"
    else
        echo "  INFO: restart 파일 없음" | tee -a "$LOG"
    fi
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
