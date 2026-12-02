#!/usr/bin/env bash
# =====================================================================
# T4-2 read-only preflight -- BoxSize 254,840 km (254.84 code)
#
# Does:
#   1. verifies T4-1 outputs, binary and T10 inputs are unchanged;
#   2. downloads the T4-2 builder and auditor from a fixed commit;
#   3. runs the builder in DRY-RUN only (never --write);
#   4. independently audits the report against the T4-1 combined HDF5;
#   5. verifies every input SHA again.
#
# Does NOT:
#   - create a combined HDF5 or a RUN_DIR;
#   - run swift;
#   - modify T4-1, T10, EOS or the binary.
#
# Usage:
#   T4B_COMMIT=<commit> bash t4b_preflight.sh
# =====================================================================
set -u
set -o pipefail

COMMIT="${T4B_COMMIT:-}"
if [ -z "${COMMIT}" ]; then
  echo "FAIL: T4B_COMMIT is not set (use the commit containing this script)." >&2
  exit 2
fi
BASE="${T4B_BASE_URL:-https://raw.githubusercontent.com/soul047/SWIFT_0/${COMMIT}/GPT/scripts}"
PY="${T4B_PYTHON:-/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python}"
SWIFT_BIN="${T4B_SWIFT_BIN:-/home/soulm/SWIFT/swift}"
T41_DIR="${T4B_T41_DIR:-/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3}"
RUN_DIR="${T4B_RUN_DIR:-/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4}"
TARGET="${T4B_TARGET:-/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5}"
IMPACTOR="${T4B_IMPACTOR:-/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5}"
BOX_CODE="${T4B_BOX_CODE:-254.84}"

T41_COMBINED_SHA="${T4B_T41_COMBINED_SHA:-af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28}"
T41_YAML_SHA="${T4B_T41_YAML_SHA:-cea49271295e7c195daa0c41836e7324a4266dd69bf72042976c12007ef6e7a2}"
SWIFT_SHA="${T4B_SWIFT_SHA:-0b6c02127ae3bd52d7e129c6b0d3e290565fcff574ba08fae9d61d404869e19d}"
BUILDER_SHA="${T4B_BUILDER_SHA:-6c059cac24343185f19f34c838fef3e0c77d30e716584d92e0754b926b07ef52}"
AUDIT_SHA="${T4B_AUDIT_SHA:-21757f3a089f160443f7e5869b1fc526dc97daa13e9516d51e6fbf4c1b1acec4}"

WORK="${T4B_WORK:-/tmp/t4b_preflight_$(date +%Y%m%d_%H%M%S)}"
mkdir -p "${WORK}" || exit 2
LOG="${WORK}/preflight.log"
exec > >(tee -a "${LOG}") 2>&1

PASS=0
FAIL=0
ok()  { PASS=$((PASS+1)); echo "PASS | $1"; }
bad() { FAIL=$((FAIL+1)); echo "FAIL | $1"; }
die() { bad "$1"; echo; echo "SUMMARY PASS=${PASS} FAIL=${FAIL}"; echo "STATUS=FAIL"; echo "swift_not_run=True"; exit 2; }
sha() { sha256sum "$1" | awk '{print $1}'; }

echo "T4-2 read-only preflight (no write, no swift)"
echo "start: $(date -Iseconds)"
echo "commit: ${COMMIT}"
echo "work: ${WORK}"
echo "RUN_DIR: ${RUN_DIR}"
echo "BoxSize: ${BOX_CODE} code (expected 254,840 km)"
echo

# ---- [1] T4-1 and T10 inputs ---------------------------------------
[ ! -e "${RUN_DIR}" ] && ok "new RUN_DIR absent | ${RUN_DIR}" || die "RUN_DIR already exists; refusing to reuse it: ${RUN_DIR}"

T41_COMBINED="${T41_DIR}/t4_combined_r99.hdf5"
T41_YAML="${T41_DIR}/t4_impact_r99.yml"
T41_LOG="${T41_DIR}/swift_run.log"
for f in "${T41_COMBINED}" "${T41_YAML}" "${T41_LOG}"; do
  [ -f "$f" ] && ok "T4-1 file exists | $(basename "$f")" || die "T4-1 file missing: $f"
done
[ "$(sha "${T41_COMBINED}")" = "${T41_COMBINED_SHA}" ] && ok "T4-1 combined SHA-256" || die "T4-1 combined SHA-256 mismatch"
[ "$(sha "${T41_YAML}")" = "${T41_YAML_SHA}" ] && ok "T4-1 YAML SHA-256" || die "T4-1 YAML SHA-256 mismatch"
[ "$(sha "${SWIFT_BIN}")" = "${SWIFT_SHA}" ] && ok "SWIFT binary SHA-256" || die "SWIFT binary SHA-256 mismatch"
N_SNAP=$(find "${T41_DIR}/snapshots" -maxdepth 1 -name 't4_impact_r99_*.hdf5' | wc -l)
echo "INFO | T4-1 snapshots | ${N_SNAP}"
[ "${N_SNAP}" -eq 25 ] && ok "T4-1 snapshot count | 25" || bad "T4-1 snapshot count | ${N_SNAP} (expected 25)"

for f in "${TARGET}" "${IMPACTOR}"; do
  [ -f "$f" ] && ok "T10 input exists | $(basename "$f")" || die "T10 input missing: $f"
done
TARGET_BEFORE="$(sha "${TARGET}")"
IMPACTOR_BEFORE="$(sha "${IMPACTOR}")"
echo "INFO | target SHA-256 | ${TARGET_BEFORE}"
echo "INFO | impactor SHA-256 | ${IMPACTOR_BEFORE}"

# ---- [2] fixed-commit tools ----------------------------------------
curl -fsSL -o "${WORK}/t4_build_combined_ic.py" "${BASE}/t4_build_combined_ic.py" || die "builder download failed"
[ "$(sha "${WORK}/t4_build_combined_ic.py")" = "${BUILDER_SHA}" ] && ok "builder SHA-256" || die "builder SHA-256 mismatch"
curl -fsSL -o "${WORK}/t4b_audit.py" "${BASE}/t4b_audit.py" || die "audit download failed"
[ "$(sha "${WORK}/t4b_audit.py")" = "${AUDIT_SHA}" ] && ok "audit SHA-256" || die "audit SHA-256 mismatch"

# ---- [3] builder DRY-RUN -------------------------------------------
OUT="${RUN_DIR}/t4_combined_r99_box4.hdf5"
"${PY}" "${WORK}/t4_build_combined_ic.py" \
  --target "${TARGET}" --impactor "${IMPACTOR}" \
  --output "${OUT}" \
  --radius-mode r99 --impact-angle-deg 45 --v-contact-vesc 1.0 \
  --time-to-contact-s 3600 --box-size-code "${BOX_CODE}" \
  --json-report "${WORK}/t4b_dryrun.json" >"${WORK}/builder.out" 2>&1
RC=$?
[ "${RC}" -eq 0 ] && ok "builder dry-run exit 0" || die "builder dry-run exit ${RC} (see ${WORK}/builder.out)"
[ ! -e "${OUT}" ] && ok "no combined HDF5 written" || die "dry-run unexpectedly created ${OUT}"

# ---- [4] independent audit -----------------------------------------
"${PY}" "${WORK}/t4b_audit.py" \
  --report "${WORK}/t4b_dryrun.json" \
  --t41-combined "${T41_COMBINED}" \
  --expected-box-code "${BOX_CODE}" \
  --expected-t41-sha "${T41_COMBINED_SHA}" \
  --json-out "${WORK}/t4b_audit.json" >"${WORK}/audit.out" 2>&1
ARC=$?
[ "${ARC}" -eq 0 ] && ok "audit verdict PASS" || bad "audit verdict FAIL (see ${WORK}/audit.out)"

"${PY}" - "${WORK}/t4b_dryrun.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
h = r["header"]
g = r["geometry_code"]
print("INFO | box_code | %.12g" % h["box_size_code"])
print("INFO | box_km | %.6f" % h["box_size_km"])
print("INFO | n_total | %d" % r["n_total"])
print("INFO | mass_total_code | %.12f" % r["mass_total_code"])
print("INFO | material_id_counts | %s" % r["material_id_counts"])
print("INFO | com_code | %s" % r["com_code"])
print("INFO | com_relative_to_box_centre | %s" % r["com_relative_to_box_centre"])
print("INFO | momentum_norm | %.6e" % r["momentum_norm"])
print("INFO | coords_min_code | %s" % r["domain_check"]["coords_min_code"])
print("INFO | coords_max_code | %s" % r["domain_check"]["coords_max_code"])
print("INFO | r0_code | %.12g" % g["r0_code"])
print("INFO | v_rel_code | %.12e" % g["v_rel_code"])
PY

# ---- [5] post-run SHA checks ---------------------------------------
[ "$(sha "${T41_COMBINED}")" = "${T41_COMBINED_SHA}" ] && ok "T4-1 combined SHA unchanged after" || bad "T4-1 combined SHA changed"
[ "$(sha "${T41_YAML}")" = "${T41_YAML_SHA}" ] && ok "T4-1 YAML SHA unchanged after" || bad "T4-1 YAML SHA changed"
[ "$(sha "${SWIFT_BIN}")" = "${SWIFT_SHA}" ] && ok "SWIFT binary SHA unchanged after" || bad "SWIFT binary SHA changed"
[ "$(sha "${TARGET}")" = "${TARGET_BEFORE}" ] && ok "T10 target SHA unchanged after" || bad "T10 target SHA changed"
[ "$(sha "${IMPACTOR}")" = "${IMPACTOR_BEFORE}" ] && ok "T10 impactor SHA unchanged after" || bad "T10 impactor SHA changed"
[ ! -e "${RUN_DIR}" ] && ok "RUN_DIR still absent" || bad "RUN_DIR was created"

echo
echo "SUMMARY PASS=${PASS} FAIL=${FAIL}"
echo "builder_report=${WORK}/t4b_dryrun.json"
echo "audit_report=${WORK}/t4b_audit.json"
echo "log=${LOG}"
echo "swift_not_run=True"
echo "combined_written=False"
echo "end: $(date -Iseconds)"
if [ "${FAIL}" -ne 0 ]; then
  echo "STATUS=FAIL"
  exit 2
fi
echo "STATUS=PASS"
exit 0
