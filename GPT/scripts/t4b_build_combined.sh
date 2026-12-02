#!/usr/bin/env bash
# =====================================================================
# T4-2 combined HDF5 build -- BoxSize 254.84 code (254,840 km)
#
# Creates a NEW RUN_DIR, writes the combined HDF5 with the fixed-commit
# builder, validates it with the T4 STEP 4 validator, and writes a
# manifest.  It never runs swift and never touches T4-1/T10.
#
# Usage:
#   T4B_COMMIT=<commit> bash t4b_build_combined.sh
# =====================================================================
set -u
set -o pipefail

COMMIT="${T4B_COMMIT:-}"
if [ -z "${COMMIT}" ]; then
  echo "FAIL: T4B_COMMIT is not set" >&2
  exit 2
fi
BASE="${T4B_BASE_URL:-https://raw.githubusercontent.com/soul047/SWIFT_0/${COMMIT}/GPT/scripts}"
PY="${T4B_PYTHON:-/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python}"
RUN_DIR="${T4B_RUN_DIR:-/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4}"
T41_DIR="${T4B_T41_DIR:-/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3}"
TARGET="${T4B_TARGET:-/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5}"
IMPACTOR="${T4B_IMPACTOR:-/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5}"
BOX_CODE="${T4B_BOX_CODE:-254.84}"

BUILDER_SHA="6c059cac24343185f19f34c838fef3e0c77d30e716584d92e0754b926b07ef52"
VALIDATOR_SHA="${T4B_VALIDATOR_SHA:-013bd99e4df7df625651ef8bdc083ab1acc555d95be445eb61c4e5c9e6dbb5c8}"
T41_COMBINED_SHA="${T4B_T41_COMBINED_SHA:-af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28}"
T41_YAML_SHA="${T4B_T41_YAML_SHA:-cea49271295e7c195daa0c41836e7324a4266dd69bf72042976c12007ef6e7a2}"
SWIFT_SHA="${T4B_SWIFT_SHA:-0b6c02127ae3bd52d7e129c6b0d3e290565fcff574ba08fae9d61d404869e19d}"
SWIFT_BIN="${T4B_SWIFT_BIN:-/home/soulm/SWIFT/swift}"

WORK="${T4B_WORK:-/tmp/t4b_build_$(date +%Y%m%d_%H%M%S)}"
mkdir -p "${WORK}" || exit 2
LOG="${WORK}/build.log"
exec > >(tee -a "${LOG}") 2>&1

PASS=0
FAIL=0
ok()  { PASS=$((PASS+1)); echo "PASS | $1"; }
bad() { FAIL=$((FAIL+1)); echo "FAIL | $1"; }
die() { bad "$1"; echo; echo "SUMMARY PASS=${PASS} FAIL=${FAIL}"; echo "STATUS=FAIL"; echo "swift_not_run=True"; exit 2; }
sha() { sha256sum "$1" | awk '{print $1}'; }

echo "T4-2 combined HDF5 build (swift not run)"
echo "start: $(date -Iseconds)"
echo "commit: ${COMMIT}"
echo "RUN_DIR: ${RUN_DIR}"
echo "BoxSize: ${BOX_CODE} code"
echo

# ---- [1] preconditions ---------------------------------------------
[ ! -e "${RUN_DIR}" ] && ok "new RUN_DIR absent" || die "RUN_DIR already exists: ${RUN_DIR}"
[ -f "${T41_DIR}/t4_combined_r99.hdf5" ] && [ "$(sha "${T41_DIR}/t4_combined_r99.hdf5")" = "${T41_COMBINED_SHA}" ] && ok "T4-1 combined SHA" || die "T4-1 combined SHA mismatch"
[ -f "${T41_DIR}/t4_impact_r99.yml" ] && [ "$(sha "${T41_DIR}/t4_impact_r99.yml")" = "${T41_YAML_SHA}" ] && ok "T4-1 YAML SHA" || die "T4-1 YAML SHA mismatch"
[ "$(sha "${SWIFT_BIN}")" = "${SWIFT_SHA}" ] && ok "SWIFT binary SHA" || die "SWIFT binary SHA mismatch"
[ -f "${TARGET}" ] && [ -f "${IMPACTOR}" ] || die "T10 input missing"
TARGET_BEFORE="$(sha "${TARGET}")"
IMPACTOR_BEFORE="$(sha "${IMPACTOR}")"
echo "INFO | target SHA-256 | ${TARGET_BEFORE}"
echo "INFO | impactor SHA-256 | ${IMPACTOR_BEFORE}"

# ---- [2] fixed-commit tools ----------------------------------------
curl -fsSL -o "${WORK}/t4_build_combined_ic.py" "${BASE}/t4_build_combined_ic.py" || die "builder download failed"
[ "$(sha "${WORK}/t4_build_combined_ic.py")" = "${BUILDER_SHA}" ] && ok "builder SHA" || die "builder SHA mismatch"
if [ -n "${T4B_VALIDATOR_SRC:-}" ]; then
  cp "${T4B_VALIDATOR_SRC}" "${WORK}/t4_validate_combined.py" || die "validator copy failed"
else
  curl -fsSL -o "${WORK}/t4_validate_combined.py" "${BASE}/t4_validate_combined.py" || die "validator download failed"
fi
[ "$(sha "${WORK}/t4_validate_combined.py")" = "${VALIDATOR_SHA}" ] && ok "validator SHA" || die "validator SHA mismatch"

# ---- [3] build ------------------------------------------------------
mkdir -p "${RUN_DIR}" || die "cannot create RUN_DIR"
OUT="${RUN_DIR}/t4_combined_r99_box4.hdf5"
"${PY}" "${WORK}/t4_build_combined_ic.py" \
  --target "${TARGET}" --impactor "${IMPACTOR}" \
  --output "${OUT}" --write --accept-unconfirmed \
  --radius-mode r99 --impact-angle-deg 45 --v-contact-vesc 1.0 \
  --time-to-contact-s 3600 --box-size-code "${BOX_CODE}" \
  --json-report "${RUN_DIR}/t4b_build_report.json" >"${WORK}/builder.out" 2>&1
RC=$?
[ "${RC}" -eq 0 ] && ok "builder exit 0" || die "builder exit ${RC} (see ${WORK}/builder.out)"
[ -s "${OUT}" ] && ok "combined HDF5 written" || die "combined HDF5 missing or empty"
OUT_SHA="$(sha "${OUT}")"
OUT_SIZE="$(stat -c %s "${OUT}")"
echo "INFO | combined SHA-256 | ${OUT_SHA}"
echo "INFO | combined size | ${OUT_SIZE} B"

# ---- [4] independent validation ------------------------------------
"${PY}" "${WORK}/t4_validate_combined.py" \
  --target "${TARGET}" --impactor "${IMPACTOR}" --combined "${OUT}" \
  --expected-target-sha "${TARGET_BEFORE}" \
  --expected-impactor-sha "${IMPACTOR_BEFORE}" \
  --json-out "${RUN_DIR}/t4b_validation.json" >"${WORK}/validator.out" 2>&1
VRC=$?
[ "${VRC}" -eq 0 ] && ok "STEP 4 validation PASS" || bad "STEP 4 validation FAIL (see ${WORK}/validator.out)"
VCOUNTS="$("${PY}" - "${RUN_DIR}/t4b_validation.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
c = d.get("counts", {})
print("PASS=%s FAIL=%s WARN=%s INFO=%s status=%s" % (c.get("PASS"), c.get("FAIL"), c.get("WARN"), c.get("INFO"), d.get("status")))
PY
)"
echo "INFO | validation | ${VCOUNTS}"

# ---- [5] manifest ---------------------------------------------------
"${PY}" - "${RUN_DIR}" "${OUT}" "${OUT_SHA}" "${OUT_SIZE}" "${TARGET}" "${TARGET_BEFORE}" "${IMPACTOR}" "${IMPACTOR_BEFORE}" "${T41_DIR}" "${T41_COMBINED_SHA}" "${T41_YAML_SHA}" "${SWIFT_BIN}" "${SWIFT_SHA}" <<'PY'
import datetime, hashlib, json, os, sys
run_dir, out, out_sha, out_size, target, target_sha, impactor, impactor_sha, t41_dir, t41_c, t41_y, swift, swift_sha = sys.argv[1:]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1024 * 1024), b""):
            h.update(c)
    return h.hexdigest()
build = json.load(open(os.path.join(run_dir, "t4b_build_report.json")))
val = json.load(open(os.path.join(run_dir, "t4b_validation.json")))
eos_dir = os.environ.get("T4B_EOS_DIR", "/home/soulm/SWIFT/examples/Planetary/EoSTables")
manifest = {
    "run_id": "T4B-r99-box4",
    "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "run_dir": run_dir,
    "box_size_code": build["header"]["box_size_code"],
    "box_size_km": build["header"]["box_size_km"],
    "t41_reference": {
        "run_dir": t41_dir,
        "combined_sha256": t41_c,
        "yaml_sha256": t41_y,
    },
    "inputs": {
        "target": {"path": target, "sha256": target_sha, "n": build["inputs"]["target"]["n"]},
        "impactor": {"path": impactor, "sha256": impactor_sha, "n": build["inputs"]["impactor"]["n"]},
    },
    "combined": {"path": out, "size_bytes": int(out_size), "sha256": out_sha},
    "build_report": {
        "n_total": build["n_total"],
        "mass_total_code": build["mass_total_code"],
        "material_id_counts": build["material_id_counts"],
        "com_code": build["com_code"],
        "com_relative_to_box_centre": build["com_relative_to_box_centre"],
        "momentum_norm": build["momentum_norm"],
        "domain_check": build["domain_check"],
        "geometry_code": build["geometry_code"],
    },
    "validation": {"status": val.get("status"), "counts": val.get("counts")},
    "binary": {"path": swift, "sha256": swift_sha},
    "eos": {
        "forsterite": {"path": os.path.join(eos_dir, "ANEOS_forsterite_S19.txt"), "sha256": sha(os.path.join(eos_dir, "ANEOS_forsterite_S19.txt"))},
        "fe85si15": {"path": os.path.join(eos_dir, "ANEOS_Fe85Si15_S20.txt"), "sha256": sha(os.path.join(eos_dir, "ANEOS_Fe85Si15_S20.txt"))},
    },
    "execution": {"start": None, "end": None, "exit_code": None, "wall_seconds": None},
    "outputs": {"snapshots": None, "statistics_rows": None, "restart": None},
    "verification": {"json": None, "engineering": None, "scientific": None},
}
with open(os.path.join(run_dir, "t4b_manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2, ensure_ascii=False)
    f.write("\n")
print("manifest:", os.path.join(run_dir, "t4b_manifest.json"))
print("manifest combined SHA:", manifest["combined"]["sha256"])
PY

# ---- [6] postconditions --------------------------------------------
[ "$(sha "${T41_DIR}/t4_combined_r99.hdf5")" = "${T41_COMBINED_SHA}" ] && ok "T4-1 combined SHA unchanged" || bad "T4-1 combined SHA changed"
[ "$(sha "${T41_DIR}/t4_impact_r99.yml")" = "${T41_YAML_SHA}" ] && ok "T4-1 YAML SHA unchanged" || bad "T4-1 YAML SHA changed"
[ "$(sha "${SWIFT_BIN}")" = "${SWIFT_SHA}" ] && ok "SWIFT binary SHA unchanged" || bad "SWIFT binary SHA changed"
[ "$(sha "${TARGET}")" = "${TARGET_BEFORE}" ] && ok "T10 target SHA unchanged" || bad "T10 target SHA changed"
[ "$(sha "${IMPACTOR}")" = "${IMPACTOR_BEFORE}" ] && ok "T10 impactor SHA unchanged" || bad "T10 impactor SHA changed"
[ -f "${RUN_DIR}/t4b_manifest.json" ] && ok "manifest written" || bad "manifest missing"

echo
echo "SUMMARY PASS=${PASS} FAIL=${FAIL}"
echo "run_dir=${RUN_DIR}"
echo "combined=${OUT}"
echo "combined_sha256=${OUT_SHA}"
echo "manifest=${RUN_DIR}/t4b_manifest.json"
echo "log=${LOG}"
echo "swift_not_run=True"
echo "end: $(date -Iseconds)"
if [ "${FAIL}" -ne 0 ]; then
  echo "STATUS=FAIL"
  exit 2
fi
echo "STATUS=PASS"
exit 0
