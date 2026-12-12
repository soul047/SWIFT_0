# T8 Phase 3 테스트 결과

- 샌드박스: `/tmp/t8_phase3_sandbox_20261203_214500`
- 실행: 2026-12-03T13:09:33Z — 2026-12-03T13:09:45Z
- 신규·추가 시험: **17/17 PASS**
- Phase 2 회귀: **13/13 PASS**
- T24: **PENDING_USER_EVIDENCE** (WSL 읽기 전용 확인 필요)

| ID | 시험 | 기대 | 실제 | 판정 |
|---|---|---|---|---|
| T14 | 동시 RUN 2건 중 1건만 생성 | one PASS, one REJECT; one RUN_DIR | passes=1; reject=RUN_ID_DUPLICATE; run_dirs=1; manifest_count | **PASS** |
| T15 | stale lock 자동 삭제 금지·수동 break | LOCK_STALE, manual quarantine, live lock LOCK_ALIVE | first=LOCK_STALE; lock_preserved=True; break=LOCK_BROKEN; quarantine=1 records=1; retry=RUN_ID_DUPLICATE; live_break=LOCK_ALIVE | **PASS** |
| T16 | symlink 방어 | RUN_DIR symlink/output symlink rejected; binary and RUNS_ROOT symlinks accepted with realpath | run_dir_symlink=RUN_DIR_IS_SYMLINK; setup_run=COMPLETED; output_symlink=OUTPUT_OUTSIDE_RUN_DIR; binary_symlink=COMPLETED; resolved_recorded=binary_resolved=/tmp/t8_phase3_sandbox_20261203_214500/fixture/T16_binary_symlink/inputs/fake_swift_target; runs_root_symlink=COMPLETED; runs_root_recorded=binary_resolved=/tmp/t8_phase3_sandbox_20261203_214500/fixture/T16_runs_root_symlink/inputs/fake_swift; runs_root_resolved=/tmp/t8_phase3_sandbox_20261203_214500/fixture/T16_runs_root_symlink/real_runs | **PASS** |
| T17 | path traversal 방어 | all invalid RUN_ID rejected; output traversal rejected | '../escape'->INVALID_RUN_ID; 'a/b'->INVALID_RUN_ID; '..'->INVALID_RUN_ID; '/abs/path'->INVALID_RUN_ID; escape_created=False; setup_run=COMPLETED; traversal=OUTPUT_OUTSIDE_RUN_DIR | **PASS** |
| T18 | running manifest 미생성 산출물 비필수 | count=0 and count=2 running manifests PASS | count0=PASS; count2=PASS; statistics/restart_absent | **PASS** |
| T19 | planned→running→completed/failed 전이 | forward PASS, reverse REJECT, history required | planned=PASS; completed_setup=COMPLETED; completed=PASS; failed_setup=NONZERO_EXIT; failed=PASS; early_failed=PASS; reverse_completed=COMPLETED_IMMUTABLE; reverse_failed=FAILED_IMMUTABLE; manifest_unchanged; missing_history=MANIFEST_FIELD_MISSING | **PASS** |
| T20 | Registry 손상 복구 | corrupt quarantined + last-good restore; no last-good fail closed | reserve_a=RESERVED; recovered_reserve=RESERVED; corrupt_files=1; runs=2 revision=2; no_last_good=REGISTRY_CORRUPT_NO_LAST_GOOD; empty_registry_created=False | **PASS** |
| T21 | 디스크 공간 부족 모의 | preflight reject; ENOSPC failed; manifest write ENOSPC preserves running | preflight=DISK_SPACE_LOW; no_run_dir_on_low_disk; diskfull=ENOSPC; failure_kind=disk_full; registry=failed/partial; enospc=MANIFEST_WRITE_FAILED; manifest_status=running; registry_status=running | **PASS** |
| T22 | 강제 종료 후 재개 | SIGTERM failed manifest; SIGKILL stale; new RUN_ID only | sigterm_ready; sigterm=SIGNAL_SIGTERM; signal=SIGTERM; exit=143; partial_snapshot_preserved; retry=RUN_DIR_EXISTS; timeout=TIMEOUT; timeout_exit=124; timeout_failure=TIMEOUT; timeout_partial_snapshot; sigkill_ready; running_manifest_preserved; lock_preserved; retry2=RUN_DIR_EXISTS; break=LOCK_BROKEN; retry3=RUN_DIR_EXISTS; new_run=COMPLETED; old_snapshot_preserved | **PASS** |
| T23 | --force 거부 | all force forms rejected; unknown option argparse exit 2 | --force->FORCE_NOT_ALLOWED; -f->FORCE_NOT_ALLOWED; --force=true->FORCE_NOT_ALLOWED; no_run_dir_after_force; allow_empty_existing=OPTION_REMOVED; unknown_exit=2 | **PASS** |
| T25 | Registry 동시 writer 4건 | revision +4, no lost update | passes=4; revision=4; runs=4; unique_run_ids | **PASS** |
| T26 | Registry tmp 파일 중단 | tmp quarantined; registry valid | reserve=RESERVED; quarantined=1; tmp_moved | **PASS** |
| T27/T28 | completed/failed manifest 불변 | COMPLETED_IMMUTABLE, FAILED_IMMUTABLE, bytes unchanged | run_manifest.json:COMPLETED_IMMUTABLE, unchanged=True; run_manifest.json:FAILED_IMMUTABLE, unchanged=True; setup_runs | **PASS** |
| T29 | output 절대경로 거부 | OUTPUT_OUTSIDE_RUN_DIR | setup=COMPLETED; absolute=OUTPUT_OUTSIDE_RUN_DIR; outside_not_created | **PASS** |
| T30 | binary SHA 실행 전후 불일치 | BINARY_CHANGED before start and during run | pre_exec=BINARY_CHANGED_BEFORE_START; failure=BINARY_CHANGED_BEFORE_START; binary_not_executed; selfmod=BINARY_CHANGED; selfmod_failure=BINARY_CHANGED | **PASS** |
| T31 | completed 후 run.log 변경 | SHA verify FAIL + quarantined | setup=COMPLETED; verify=OUTPUT_SHA_MISMATCH; data_status=quarantined | **PASS** |
| T32 | Registry lock 획득 timeout | REGISTRY_LOCK_TIMEOUT, no RUN_DIR | lock_timeout=REGISTRY_LOCK_TIMEOUT; no_run_dir | **PASS** |

## 실패 상세

실패 없음.

## 안전성

- `all_paths_under_sandbox`: `True`
- `swift_processes`: `[]`
- `wsl_path_present`: `False`
- `project_repo_present`: `False`
- `real_registry_created`: `False`
- `phase2_source_hashes_match_report`: `True`
- `outside_paths_absent`: `True`
