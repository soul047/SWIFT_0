#!/bin/bash
# T9 WSL 증거 수집 스크립트 (읽기 전용)
#
# 목적: WoMa/SEAGen 초기조건 생성 산출물과 settling 산출물, 스크립트, 바이너리의
#       실제 WSL 상태를 수집한다. 아무것도 수정·삭제하지 않는다.
# 실행 위치: WSL Ubuntu 아무 곳. 출력은 화면과 /tmp/t9_evidence_*.log 에 동시에 남는다.
# 사용법:
#   curl -fsSL https://raw.githubusercontent.com/soul047/SWIFT_0/master/GPT/scripts/t9_wsl_evidence.sh -o /tmp/t9_wsl_evidence.sh
#   bash /tmp/t9_wsl_evidence.sh
#
# 주의: 이 스크립트는 Manus 클라우드 환경이 아니라 사용자 WSL에서만 의미가 있다.
#       /home/soulm 경로가 없으면 그 사실만 출력하고 종료한다.

IMPACT=/home/soulm/SWIFT
SETTLING=/home/soulm/SWIFT-settling-build
IC="$SETTLING/examples/Planetary/DemoImpactInitCond"
IMPACT_IC="$IMPACT/examples/Planetary/DemoImpact"
VENV="$IMPACT/examples/Planetary/DemoImpact/.venv/bin/python"
OUT=/tmp/t9_evidence_$(date +%Y%m%d_%H%M%S).log

exec > >(tee "$OUT") 2>&1

echo "================================================================"
echo "T9 WSL EVIDENCE (read-only)"
echo "log: $OUT"
echo "================================================================"

if [ ! -d /home/soulm ]; then
    echo "FATAL: /home/soulm 이 없습니다. 이 스크립트는 사용자 WSL에서 실행해야 합니다."
    exit 1
fi

echo
echo "### [1] HOST"
whoami
hostname
uname -r
grep -m1 PRETTY_NAME /etc/os-release
date

echo
echo "### [2] GIT STATE"
for r in "$IMPACT" "$SETTLING"; do
    echo "-- $r"
    if [ -d "$r/.git" ] || git -C "$r" rev-parse --git-dir >/dev/null 2>&1; then
        echo "HEAD: $(git -C "$r" rev-parse --short HEAD 2>&1)"
        echo "branch: $(git -C "$r" rev-parse --abbrev-ref HEAD 2>&1)"
        echo "last commit: $(git -C "$r" log --oneline -1 2>&1)"
        echo "status (first 15 lines):"
        git -C "$r" status --porcelain 2>&1 | head -15
        echo "remotes:"
        git -C "$r" remote -v 2>&1 | head -4
    else
        echo "NOT A GIT REPO"
    fi
done

echo
echo "### [3] VENV AND PACKAGES"
if [ -x "$VENV" ]; then
    "$VENV" -V
    "$VENV" -m pip show woma seagen 2>/dev/null | grep -E "^(Name|Version)"
else
    echo "MISSING VENV PYTHON: $VENV"
fi

echo
echo "### [4] DIRECTORY LISTING"
echo "-- $IC"
ls -la "$IC" 2>&1 | head -40
echo "-- $IC/snapshots"
ls -la "$IC/snapshots" 2>&1 | head -30
echo "-- $IMPACT_IC"
ls -la "$IMPACT_IC" 2>&1 | head -30

echo
echo "### [5] FILE INVENTORY (size, mtime, sha256)"
show_file() {
    p="$1"
    if [ -e "$p" ]; then
        stat -c '%s bytes  mtime %y  %n' "$p"
        sha256sum "$p"
    else
        echo "MISSING $p"
    fi
}
show_file "$IC/demo_target_n50.hdf5"
show_file "$IC/demo_impactor_n50.hdf5"
show_file "$IC/demo_target_profile.hdf5"
show_file "$IC/demo_impactor_profile.hdf5"
show_file "$IC/snapshots/demo_target_n50_0005.hdf5"
show_file "$IC/snapshots/demo_impactor_n50_0005.hdf5"
show_file "$IC/output_n50_t.txt"
show_file "$IC/output_n50_i.txt"
show_file "$IMPACT_IC/demo_impact_n50.hdf5"

echo
echo "### [6] GENERATION SCRIPT HASHES"
for f in "$IC/make_init_cond.py" "$IC/make_impact_init_cond.py" "$IC/run.sh" \
         "$IC/demo_target_n50.yml" "$IC/demo_impactor_n50.yml" \
         "$IMPACT_IC/demo_impact_n50.yml"; do
    if [ -e "$f" ]; then
        sha256sum "$f"
    else
        echo "MISSING $f"
    fi
done

echo
echo "### [7] BINARY HASHES (T1 cross-check)"
for b in "$IMPACT/swift" "$IMPACT/swift_mpi" "$SETTLING/swift" "$SETTLING/swift_mpi"; do
    if [ -e "$b" ]; then
        stat -c '%s bytes  mtime %y  %n' "$b"
        sha256sum "$b"
    else
        echo "MISSING $b"
    fi
done

echo
echo "### [8] HDF5 PARTICLE COUNTS"
if [ -x "$VENV" ]; then
    "$VENV" - "$IC" "$IMPACT_IC" <<'PY'
import os
import sys

import h5py
import numpy as np

ic, impact_ic = sys.argv[1], sys.argv[2]
files = [
    os.path.join(ic, "demo_target_n50.hdf5"),
    os.path.join(ic, "demo_impactor_n50.hdf5"),
    os.path.join(ic, "snapshots", "demo_target_n50_0005.hdf5"),
    os.path.join(ic, "snapshots", "demo_impactor_n50_0005.hdf5"),
    os.path.join(impact_ic, "demo_impact_n50.hdf5"),
]
for p in files:
    if not os.path.exists(p):
        print("MISSING", p)
        continue
    try:
        with h5py.File(p, "r") as f:
            n = int(np.asarray(f["Header"].attrs["NumPart_Total"]).ravel()[0])
            has_e = "PartType0/Entropies" in f
            mid = np.asarray(f["PartType0/MaterialIDs"][()])
            u, c = np.unique(mid, return_counts=True)
            mats = dict(zip([int(x) for x in u], [int(x) for x in c]))
            print(f"{p} N={n} Entropies={has_e} material_counts={mats}")
    except Exception as e:  # noqa: BLE001
        print("ERROR", p, type(e).__name__, e)
PY
else
    echo "SKIP: venv python not found"
fi

echo
echo "### [9] SETTLING LOG TAILS"
for log in "$IC/output_n50_t.txt" "$IC/output_n50_i.txt"; do
    echo "-- $log"
    if [ -e "$log" ]; then
        head -5 "$log"
        echo "..."
        tail -10 "$log"
    else
        echo "MISSING"
    fi
done

echo
echo "### END OF EVIDENCE"
echo "log file: $OUT"
