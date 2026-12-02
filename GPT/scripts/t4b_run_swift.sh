#!/usr/bin/env bash
# =====================================================================
# T4-2 SWIFT run -- BoxSize 254,840 km, RUN_ID r99_box4
#
# Usage:
#   bash t4b_run_swift.sh              # background
#   bash t4b_run_swift.sh --foreground # foreground (keep terminal open)
#   bash t4b_run_swift.sh --status     # read-only status
#
# Start is allowed only after the YAML and combined manifests exist and
# their SHA-256 values match.  No automatic retry or repair.
# =====================================================================
set -u
set -o pipefail

RUN_DIR="${T4B_RUN_DIR:-/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4}"
YAML_NAME="t4_impact_r99_box4.yml"
YAML="$RUN_DIR/$YAML_NAME"
COMBINED="$RUN_DIR/t4_combined_r99_box4.hdf5"
SWIFT="${T4B_SWIFT_BIN:-/home/soulm/SWIFT/swift}"
LOG="$RUN_DIR/swift_run.log"
PIDFILE="$RUN_DIR/swift_run.pid"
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

read_manifest_value() {
  python3 - "$1" "$2" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
for key in sys.argv[2].split("."):
    d = d[key]
print(d)
PY
}

# ---- status ---------------------------------------------------------
status_mode() {
  echo "T4-2 status (read-only)"
  echo "time: $(date -Iseconds)"
  echo "RUN_DIR: $RUN_DIR"
  echo
  if [ -f "$PIDFILE" ]; then
    PID="$(cat "$PIDFILE")"
    echo "INFO | pid file | $PID"
    if kill -0 "$PID" 2>/dev/null; then
      echo "RUNNING | process group $PID"
      ps -eo pid,ppid,pgid,etime,pcpu,pmem,cmd | awk -v g="$PID" 'NR==1 || $3==g'
    else
      echo "NOT RUNNING | pid $PID gone"
    fi
  else
    echo "INFO | pid file | none"
  fi
  echo
  if pgrep -af "$YAML_NAME" >/dev/null 2>&1; then
    echo "RUNNING | swift process"
    pgrep -af "$YAML_NAME"
  else
    echo "NOT RUNNING | no swift process"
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
    echo "statistics.txt: none"
  fi
  echo
  if [ -f "$LOG" ]; then
    echo "log: $(wc -l < "$LOG") lines, size $(stat -c %s "$LOG") B"
    tail -5 "$LOG"
    grep -a "SWIFT_EXIT=" "$LOG" | tail -1 || true
  else
    echo "log: none"
  fi
  if [ -f "$YAML" ]; then echo "YAML SHA-256: $(sha "$YAML")"; fi
  if [ -f "$COMBINED" ]; then echo "combined SHA-256: $(sha "$COMBINED")"; fi
  echo "end: $(date -Iseconds)"
}

# ---- preflight ------------------------------------------------------
preflight() {
  echo "T4-2 SWIFT preflight"
  echo "start: $(date -Iseconds)"
  echo "RUN_DIR: $RUN_DIR"
  echo
  [ -d "$RUN_DIR" ] || die "RUN_DIR missing: $RUN_DIR"
  ok "RUN_DIR exists"
  [ -f "$YAML" ] || die "YAML missing: $YAML"
  ok "YAML exists"
  [ -f "$COMBINED" ] || die "combined missing: $COMBINED"
  ok "combined exists"
  [ -f "$RUN_DIR/t4b_yaml_manifest.json" ] || die "YAML manifest missing"
  ok "YAML manifest exists"
  [ -f "$RUN_DIR/t4b_manifest.json" ] || die "combined manifest missing"
  ok "combined manifest exists"
  [ -x "$SWIFT" ] || die "swift not executable: $SWIFT"
  ok "swift executable"

  YAML_SHA="$(read_manifest_value "$RUN_DIR/t4b_yaml_manifest.json" "yaml_sha256")" || die "cannot read YAML SHA"
  COMBINED_SHA="$(read_manifest_value "$RUN_DIR/t4b_manifest.json" "combined.sha256")" || die "cannot read combined SHA"
  [ "$(sha "$YAML")" = "$YAML_SHA" ] && ok "YAML SHA-256 | $YAML_SHA" || die "YAML SHA mismatch"
  [ "$(sha "$COMBINED")" = "$COMBINED_SHA" ] && ok "combined SHA-256 | $COMBINED_SHA" || die "combined SHA mismatch"

  [ ! -e "$LOG" ] || die "log already exists: $LOG"
  ok "log absent"
  [ ! -e "$PIDFILE" ] || die "pid file already exists: $PIDFILE"
  ok "pid file absent"
  [ "$(count_files "$RUN_DIR/snapshots")" -eq 0 ] || die "snapshots/ is not empty"
  ok "snapshots empty"
  [ "$(count_files "$RUN_DIR/restart")" -eq 0 ] || die "restart/ is not empty"
  ok "restart empty"
  [ ! -e "$RUN_DIR/statistics.txt" ] || die "statistics.txt already exists"
  ok "statistics.txt absent"

  AVAIL_KB="$(df -Pk "$RUN_DIR" | awk 'NR==2 {print $4}')"
  [ "$AVAIL_KB" -gt 5242880 ] || die "disk free below 5 GB: ${AVAIL_KB} KB"
  ok "disk free | $((AVAIL_KB / 1024)) MB"
  echo "INFO | swift | $SWIFT ($(stat -c %s "$SWIFT") B, SHA-256 $(sha "$SWIFT"))"
  echo "INFO | threads | $THREADS"
  echo "INFO | log | $LOG"
}

post_start_check() {
  echo
  echo "post-start input check"
  [ "$(sha "$COMBINED")" = "$COMBINED_SHA" ] && ok "combined SHA unchanged" || bad "combined SHA changed"
  [ "$(sha "$YAML")" = "$YAML_SHA" ] && ok "YAML SHA unchanged" || bad "YAML SHA changed"
}

# ---- start ----------------------------------------------------------
start_background() {
  preflight
  cd "$RUN_DIR" || die "cd failed: $RUN_DIR"
  setsid bash -c "'$SWIFT' --hydro --self-gravity --threads=$THREADS $YAML_NAME; rc=\$?; echo \"SWIFT_EXIT=\$rc\" >> '$LOG'" \
    > "$LOG" 2>&1 < /dev/null &
  PID=$!
  echo "$PID" > "$PIDFILE"
  sleep 2
  if ! kill -0 "$PID" 2>/dev/null; then
    bad "swift exited within 2 s"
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
  echo "==== started ===="
  echo "PID(pgid): $PID"
  echo "log: $LOG"
  echo "status: bash $0 --status"
  echo "tail: tail -f $LOG"
  echo "stop: kill -- -$PID"
  echo
  echo "PASS=$PASS FAIL=$FAIL"
  echo "STATUS=PASS"
  echo "swift_started=True"
  echo "swift_finished=False"
  echo "end: $(date -Iseconds)"
}

start_foreground() {
  preflight
  cd "$RUN_DIR" || die "cd failed: $RUN_DIR"
  echo
  echo "==== foreground start (do not close the terminal) ===="
  "$SWIFT" --hydro --self-gravity --threads="$THREADS" "$YAML_NAME" 2>&1 | tee "$LOG"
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
  echo "end: $(date -Iseconds)"
  [ "$RC" -eq 0 ] && [ "$FAIL" -eq 0 ]
}

case "${1:-}" in
  --status) status_mode ;;
  --foreground) start_foreground ;;
  "") start_background ;;
  *) echo "usage: bash $0 [--foreground|--status]"; exit 2 ;;
esac
