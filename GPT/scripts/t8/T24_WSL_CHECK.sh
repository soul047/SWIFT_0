#!/usr/bin/env bash
# T24: read-only T4-2 DemoImpactRun4 unchanged check.
#
# Scope is fixed to the existing T4-2 RUN_DIR. This script does NOT accept an
# arbitrary RUN_DIR. It never writes, moves, deletes, or executes SWIFT.
#
# Usage:
#   bash T24_WSL_CHECK.sh [BASELINE_SHA256SUMS]
#
# The optional baseline file is read-only. If it is relative, it is resolved
# from inside the T4-2 RUN_DIR, matching sha256sum -c conventions.
set -u

RUN_DIR="${T24_RUN_DIR:-/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4}"
BASELINE="${1:-}"

if [ "$#" -gt 1 ]; then
  echo "USAGE: bash T24_WSL_CHECK.sh [BASELINE_SHA256SUMS]"
  echo "This script only checks: $RUN_DIR"
  exit 2
fi

if [ ! -d "$RUN_DIR" ]; then
  echo "MISSING_RUN_DIR=$RUN_DIR"
  exit 2
fi

echo "# T24 read-only T4-2 check"
echo "mode=READ_ONLY"
echo "scope=$RUN_DIR"
echo "checked_at=$(date -Iseconds)"
echo "file_count=$(find "$RUN_DIR" -type f | wc -l)"
if [ -d "$RUN_DIR/snapshots" ]; then
  echo "snapshot_hdf5_count=$(find "$RUN_DIR/snapshots" -maxdepth 1 -type f -name '*.hdf5' | wc -l)"
  echo "snapshot_xmf_count=$(find "$RUN_DIR/snapshots" -maxdepth 1 -type f -name '*.xmf' | wc -l)"
else
  echo "snapshot_hdf5_count=0"
  echo "snapshot_xmf_count=0"
fi
if [ -d "$RUN_DIR/restart" ]; then
  echo "restart_file_count=$(find "$RUN_DIR/restart" -type f | wc -l)"
else
  echo "restart_file_count=0"
fi
echo "root_yaml_count=$(find "$RUN_DIR" -maxdepth 1 -type f \( -name '*.yml' -o -name '*.yaml' \) | wc -l)"
echo "root_hdf5_count=$(find "$RUN_DIR" -maxdepth 1 -type f -name '*.hdf5' | wc -l)"

echo "--- STAT (mtime | size | path) ---"
{
  if [ -d "$RUN_DIR/snapshots" ]; then
    find "$RUN_DIR/snapshots" -maxdepth 1 -type f \( -name '*.hdf5' -o -name '*.xmf' \) -print0
  fi
  if [ -d "$RUN_DIR/restart" ]; then
    find "$RUN_DIR/restart" -type f -print0
  fi
  find "$RUN_DIR" -maxdepth 1 -type f \( -name '*.yml' -o -name '*.yaml' -o -name 'statistics*' -o -name 'run.log' -o -name '*.hdf5' \) -print0
} | sort -z | xargs -0 -r stat -c '%y | %s | %n'

echo "--- SHA256 ---"
{
  if [ -d "$RUN_DIR/snapshots" ]; then
    find "$RUN_DIR/snapshots" -maxdepth 1 -type f \( -name '*.hdf5' -o -name '*.xmf' \) -print0
  fi
  if [ -d "$RUN_DIR/restart" ]; then
    find "$RUN_DIR/restart" -type f -print0
  fi
  find "$RUN_DIR" -maxdepth 1 -type f \( -name '*.yml' -o -name '*.yaml' -o -name 'statistics*' -o -name 'run.log' -o -name '*.hdf5' \) -print0
} | sort -z | xargs -0 -r sha256sum

if [ -n "$BASELINE" ]; then
  echo "--- BASELINE CHECK ---"
  if [ ! -f "$BASELINE" ]; then
    echo "BASELINE_MISSING=$BASELINE"
    exit 3
  fi
  if (cd "$RUN_DIR" && sha256sum -c "$BASELINE"); then
    echo "BASELINE_OK"
  else
    echo "BASELINE_CHECK_FAILED"
    exit 4
  fi
fi
