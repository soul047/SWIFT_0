#!/usr/bin/env bash
# =====================================================================
# T4 SWIFT 충돌 계산 시작/상태/중단 스크립트
# 작성: Manus, 2026-12-02, 버전 2026-12-02.1
#
# 사용법:
#   bash t4_run_swift.sh              # 백그라운드 시작 (권장)
#   bash t4_run_swift.sh --foreground # 포그라운드 시작 (터미널 유지 필요)
#   bash t4_run_swift.sh --status     # 상태 확인 (읽기 전용)
#
# 시작 모드는 다음을 확인한 뒤에만 swift를 실행한다.
#   - YAML SHA-256 == cea49271...
#   - 결합 HDF5 SHA-256 == af570fdf...
#   - snapshots/statistics/restart/로그/PID 파일이 모두 없음
#   - 디스크 여유 > 5 GB
# 시작 후 결합 HDF5와 YAML의 SHA-256이 그대로인지 다시 확인한다.
#
# 테스트용 환경변수(실행 명령에서는 사용하지 않는다):
#   T4_RUN_DIR, T4_SWIFT_BIN
# =====================================================================
set -u
set -o pipefail

RUN_DIR="${T4_RUN_DIR:-/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3}"
YAML="$RUN_DIR/t4_impact_r99.yml"
COMBINED="$RUN_DIR/t4_combined_r99.hdf5"
SWIFT="${T4_SWIFT_BIN:-/home/soulm/SWIFT/swift}"
LOG="$RUN_DIR/swift_run.log"
PIDFILE="$RUN_DIR/swift_run.pid"
YAML_SHA="cea49271295e7c195daa0c41836e7324a4266dd69bf72042976c12007ef6e7a2"
COMBINED_SHA="${T4_COMBINED_SHA:-af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28}"
THREADS=8

PASS=0
FAIL=0
ok()  { PASS=$((PASS+1)); echo "PASS | $1"; }
bad() { FAIL=$((FAIL+1)); echo "FAIL | $1"; }
die() { bad "$1"; echo "STATUS=FAIL"; echo "PASS=$PASS FAIL=$FAIL"; exit 1; }
sha() { sha256sum "$1" | awk '{print $1}'; }

count_files() {
  if [ -d "$1" ]; then find "$1" -type f | wc -l; else echo 0; fi
}

# ---- 상태 모드 ------------------------------------------------------
status_mode() {
  echo "T4 상태 확인 (읽기 전용)"
  echo "시각: $(date -Iseconds)"
  echo "RUN_DIR: $RUN_DIR"
  echo

  if [ -f "$PIDFILE" ]; then
    PID="$(cat "$PIDFILE")"
    echo "INFO | pid file | $PID"
    if kill -0 "$PID" 2>/dev/null; then
      echo "RUNNING | process group $PID"
      ps -eo pid,ppid,pgid,etime,pcpu,pmem,cmd | awk -v g="$PID" 'NR==1 || $3==g'
    else
      echo "NOT RUNNING | pid $PID 없음 (종료됨)"
    fi
  else
    echo "INFO | pid file | 없음"
  fi

  echo
  if pgrep -af "t4_impact_r99.yml" >/dev/null 2>&1; then
    echo "RUNNING | swift process"
    pgrep -af "t4_impact_r99.yml"
  else
    echo "NOT RUNNING | swift process 없음"
  fi

  echo
  echo "snapshots: $(count_files "$RUN_DIR/snapshots") files"
  ls -la "$RUN_DIR/snapshots" 2>/dev/null | tail -5
  echo "restart: $(count_files "$RUN_DIR/restart") files"
  ls -la "$RUN_DIR/restart" 2>/dev/null | tail -5
  if [ -f "$RUN_DIR/statistics.txt" ]; then
    echo "statistics.txt: $(wc -l < "$RUN_DIR/statistics.txt") lines"
    tail -2 "$RUN_DIR/statistics.txt"
  else
    echo "statistics.txt: 없음"
  fi

  echo
  if [ -f "$LOG" ]; then
    echo "log: $(wc -l < "$LOG") lines, size $(stat -c %s "$LOG") B"
    tail -5 "$LOG"
    grep -a "SWIFT_EXIT=" "$LOG" | tail -1 || true
  else
    echo "log: 없음"
  fi

  if [ -f "$YAML" ]; then echo "YAML SHA-256: $(sha "$YAML")"; fi
  if [ -f "$COMBINED" ]; then echo "combined SHA-256: $(sha "$COMBINED")"; fi
  echo "끝: $(date -Iseconds)"
}

# ---- 시작 전 확인 ---------------------------------------------------
preflight() {
  echo "T4 SWIFT 시작 전 확인"
  echo "시작: $(date -Iseconds)"
  echo "RUN_DIR: $RUN_DIR"
  echo

  [ -d "$RUN_DIR" ] || die "RUN_DIR 없음: $RUN_DIR"
  ok "RUN_DIR exists"
  [ -f "$YAML" ] || die "YAML 없음: $YAML"
  ok "YAML exists"
  [ -f "$COMBINED" ] || die "결합 HDF5 없음: $COMBINED"
  ok "combined exists"
  [ -x "$SWIFT" ] || die "swift 실행 불가: $SWIFT"
  ok "swift executable"

  GOT="$(sha "$YAML")"
  [ "$GOT" = "$YAML_SHA" ] || die "YAML SHA-256 불일치: $GOT"
  ok "YAML SHA-256 | $GOT"
  GOT="$(sha "$COMBINED")"
  [ "$GOT" = "$COMBINED_SHA" ] || die "결합 HDF5 SHA-256 불일치: $GOT"
  ok "combined SHA-256 | $GOT"

  [ ! -e "$LOG" ] || die "로그가 이미 존재한다: $LOG"
  ok "log absent"
  [ ! -e "$PIDFILE" ] || die "PID 파일이 이미 존재한다: $PIDFILE"
  ok "pid file absent"
  [ "$(count_files "$RUN_DIR/snapshots")" -eq 0 ] || die "snapshots/ 에 파일이 있다"
  ok "snapshots empty"
  [ "$(count_files "$RUN_DIR/restart")" -eq 0 ] || die "restart/ 에 파일이 있다"
  ok "restart empty"
  [ ! -e "$RUN_DIR/statistics.txt" ] || die "statistics.txt 가 이미 있다"
  ok "statistics.txt absent"

  AVAIL_KB="$(df -Pk "$RUN_DIR" | awk 'NR==2 {print $4}')"
  [ "$AVAIL_KB" -gt 5242880 ] || die "디스크 여유 5 GB 미만: ${AVAIL_KB} KB"
  ok "disk free | $((AVAIL_KB / 1024)) MB"

  echo "INFO | swift | $SWIFT ($(stat -c %s "$SWIFT") B, SHA-256 $(sha "$SWIFT"))"
  echo "INFO | threads | $THREADS"
  echo "INFO | log | $LOG"
}

post_start_check() {
  echo
  echo "시작 후 입력 불변 확인"
  GOT="$(sha "$COMBINED")"
  if [ "$GOT" != "$COMBINED_SHA" ]; then
    bad "결합 HDF5 SHA-256 변경: $GOT"
    return 1
  fi
  ok "combined SHA-256 unchanged | $GOT"
  GOT="$(sha "$YAML")"
  if [ "$GOT" != "$YAML_SHA" ]; then
    bad "YAML SHA-256 변경: $GOT"
    return 1
  fi
  ok "YAML SHA-256 unchanged | $GOT"
}

# ---- 백그라운드 시작 ------------------------------------------------
start_background() {
  preflight
  cd "$RUN_DIR" || die "cd 실패: $RUN_DIR"

  setsid bash -c "'$SWIFT' --hydro --self-gravity --threads=$THREADS t4_impact_r99.yml; rc=\$?; echo \"SWIFT_EXIT=\$rc\" >> '$LOG'" \
    > "$LOG" 2>&1 < /dev/null &
  PID=$!
  echo "$PID" > "$PIDFILE"
  sleep 2

  if ! kill -0 "$PID" 2>/dev/null; then
    bad "swift 프로세스가 2초 안에 종료됐다"
    echo "---- log ----"
    tail -20 "$LOG" 2>/dev/null
    echo "----"
    rm -f "$PIDFILE"
    echo "STATUS=FAIL"
    echo "PASS=$PASS FAIL=$FAIL"
    exit 1
  fi
  ok "swift started | pgid $PID"

  post_start_check || { echo "STATUS=FAIL"; echo "PASS=$PASS FAIL=$FAIL"; exit 1; }

  echo
  echo "==== 시작됨 ===="
  echo "PID(프로세스 그룹): $PID"
  echo "로그: $LOG"
  echo
  echo "상태 확인:  bash $0 --status"
  echo "실시간 로그: tail -f $LOG"
  echo "중단:       kill -- -$PID"
  echo
  echo "PASS=$PASS FAIL=$FAIL"
  echo "STATUS=PASS"
  echo "swift_started=True"
  echo "swift_finished=False"
  echo "끝: $(date -Iseconds)"
}

# ---- 포그라운드 시작 ------------------------------------------------
start_foreground() {
  preflight
  cd "$RUN_DIR" || die "cd 실패: $RUN_DIR"
  echo
  echo "==== 포그라운드 실행 시작 (터미널을 닫지 않는다) ===="
  "$SWIFT" --hydro --self-gravity --threads="$THREADS" t4_impact_r99.yml 2>&1 | tee "$LOG"
  RC=${PIPESTATUS[0]}
  echo "SWIFT_EXIT=$RC" | tee -a "$LOG"
  post_start_check
  echo
  echo "PASS=$PASS FAIL=$FAIL"
  echo "swift_exit_code=$RC"
  if [ "$RC" -eq 0 ] && [ "$FAIL" -eq 0 ]; then
    echo "STATUS=PASS"
  else
    echo "STATUS=FAIL"
  fi
  echo "끝: $(date -Iseconds)"
  [ "$RC" -eq 0 ] && [ "$FAIL" -eq 0 ]
}

case "${1:-}" in
  --status) status_mode ;;
  --foreground) start_foreground ;;
  "") start_background ;;
  *) echo "사용법: bash $0 [--foreground|--status]"; exit 2 ;;
esac
