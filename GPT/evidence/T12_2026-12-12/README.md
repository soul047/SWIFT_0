# T12 evidence package — 2026-12-12

This directory preserves the read-only evidence used to close T12. It contains no HDF5, Restart, YAML, SWIFT log, MP4, Registry, or secret. It contains text/CSV/JSON-derived analysis and SHA-256 lists only.

## 1. Final status

| Item | Result |
|---|---|
| T12 | **CLOSED (2026-12-12)** |
| T4-1 | **NOT_RECOVERED / SEARCH_CLOSED_BY_USER** |
| T4-1 current files | original 7, 2026-12-03 overwrite 34 |
| T4-2 files | **43/43** |
| T4-2 historical SHA baseline | **35/43** |
| T24 vs T12 | **33/33 MATCH**, mismatch 0, missing 0 |
| T4-2 no-baseline | **8** |
| T4-2 Historical integrity | **CONDITIONAL** |
| T4-2 Scientific | **CONDITIONAL PASS 유지** |

## 2. File provenance

| File | Source | Meaning |
|---|---|---|
| `T12_T8_RESUME_REPORT.md` | `/home/ubuntu/T12_work/analysis/` | Original T12/T8 recovery report |
| `T24_20261203_230604_SHA256SUMS.txt` | user-provided `/home/ubuntu/upload/` | T24 33-file SHA baseline |
| `T24_vs_T12_comparison.csv` | T12 analysis | T24 33 rows vs T12 current SHA |
| `T4-2_43_evidence_levels.csv` | T12 analysis | T4-2 43 files, tier, baseline |
| `T4-1_41_classification.csv` | T12 analysis | T4-1 41 files, original/overwrite |
| `T8_recovery_inventory.csv` | T12 analysis | Phase 2/3 local SHA inventory |
| `T4-2_DemoImpactRun4_files.csv` | T12 read-only inventory | Raw 43-file current inventory |
| `T4-1_DemoImpactRun3_files.csv` | T12 read-only inventory | Raw 41-file current inventory |
| `T12_WSL_RESULT_ANALYSIS.md` | T12 analysis | Earlier WSL inventory analysis |
| `T12_T8_RESUME_SHA256SUMS.txt` | T12 analysis | SHA list for the five core analysis files |
| `CHATGPT_INDEPENDENT_VERIFICATION.md` | User-provided ChatGPT review | Independent verification of the previous candidate ZIP |

## 3. Key SHA-256 values

| File | SHA-256 |
|---|---|
| `T24_20261203_230604_SHA256SUMS.txt` | `7fa3542099a8403763090d508fb9221cda70dd09f45f56dd5c81828b43e1b559` |
| `T12_T8_RESUME_REPORT.md` | `42af185f34cc730f95e2e803a8844596ce4bc97fc56450e07df7880496cff435` |
| `T24_vs_T12_comparison.csv` | `b62374ade5c3481259b62228f08bafe407babadd264163de1e420dd4c1ad3b31` |
| `T4-2_43_evidence_levels.csv` | `fc3b62eba63af1c7b43d6cdc11d08af813e55afc1023605656e609bc18dccb69` |
| `T4-1_41_classification.csv` | `6c68d66a5bfd9818c25666abdb109e7a4e223ae64bcd6b7e510fc91275ca187a` |
| `T8_recovery_inventory.csv` | `3e7587d1989c2c29b175aae2f09e1aeb51aaf633e96f0a681bbd8bbdedc5fb77` |

The full list is in `SHA256SUMS` and `T12_T8_RESUME_SHA256SUMS.txt`.

## 4. T24 interpretation limits

T24 was generated at **2026-12-03 23:06:04 KST**, about 24 hours after T4-2 finished. It is **not** a first-run SHA baseline. The 33/33 MATCH proves that the T24 list and the T12 current inventory agree at the time of comparison. It does not prove that the files were byte-identical at the end of the 2026-12-02 run.

The 8 no-baseline files are current-state only:

- `dependency_graph_0.csv`
- `swift_run.log`
- `t4b_build_report.json`
- `t4b_manifest.json`
- `t4b_validation.json`
- `t4b_yaml_manifest.json`
- `task_level_0.txt`
- `timesteps.txt`

Do not backfill T24/current SHA as a historical baseline. Do not mark the 8 files as PASS.

## 5. T4-1 interpretation limits

The final status is `NOT_RECOVERED / SEARCH_CLOSED_BY_USER`. This is an operational search closure approved by the user, not a claim that every forensic recovery method is impossible. The search covered WSL, `D:\SOULM`, `D:\SWIFT_DATA`, VSS, File History, and user-known WSL/VHDX/compressed backups. It did not perform disk imaging, deleted-file carving, VHDX unallocated-block analysis, or physical-disk recovery.

## 6. Verification

From this directory:

```bash
sha256sum -c SHA256SUMS
sha256sum -c T12_T8_RESUME_SHA256SUMS.txt
```

Both commands must return `OK` for every listed file. The second command covers the five core analysis files; the first covers the complete package.

The user-provided ChatGPT review is recorded separately in
`CHATGPT_INDEPENDENT_VERIFICATION.md`. It reports ZIP SHA match, 20/20 package
files, 11/11 T12 evidence entries, 33/33 T24 comparison, and 43/43 T4-2
classification. This is an external record, not a Manus re-execution.

The 11/11 count refers to the previous package. This package adds
`CHATGPT_INDEPENDENT_VERIFICATION.md`, so the current `SHA256SUMS` has 12
hashed entries.

## 7. Safety

- No existing T4-1/T4-2 RUN_DIR was modified, moved, deleted, or compressed.
- No SWIFT calculation was run.
- No Flask server was restarted.
- No Supabase connection or change was made.
- No Git commit/push was performed.
