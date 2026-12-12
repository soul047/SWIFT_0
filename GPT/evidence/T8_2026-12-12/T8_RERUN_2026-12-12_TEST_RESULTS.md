# T8 2026-12-12 Rerun Results

- This is a new 2026-12-12 rerun, separate from the preserved 2026-12-03 30/30 evidence.
- Environment: Linux Manus Sandbox, fixture-only. No real SWIFT execution, operational Registry/RUNS_ROOT, WSL application, or Supabase connection.
- Phase 2 includes 11 required + 2 optional tests; the historical 13/13 label includes both.

## Summary

| Suite | Result | Gate |
|---|---:|---|
| Phase 2 | 11/11 required + 2/2 optional | True |
| Phase 3 | 17/17 | True |
| Safety | 12/12 | True |
| Overall | PASS | |

## Phase 2

| ID | Test | Result | Actual / Detail |
|---|---|---|---|
| T01 | 정상적인 신규 RUN_ID | **PASS** | preflight passed; no directory was created |
| T02 | 이미 존재하는 RUN_DIR | **PASS** | RUN_DIR already exists and is not empty |
| T03 | 중복 RUN_ID | **PASS** | RUN_ID already exists in registry (status=planned) |
| T04 | running 상태 RUN 재사용 | **PASS** | RUN_ID already exists in registry (status=running) |
| T05 | completed 상태 RUN 재사용 | **PASS** | RUN_ID already exists in registry (status=completed) |
| T06 | 필수 Manifest 필드 누락 | **PASS** | manifest.run_id is missing |
| T07 | 잘못된 JSON | **PASS** | manifest JSON is invalid: invalid JSON: Expecting value at line 1 column 37 |
| T08 | 입력 SHA 불일치 | **PASS** | inputs.yaml failed path/SHA verification |
| T09 | 산출물 SHA 불일치 | **PASS** | outputs.statistics failed path/SHA verification |
| T10 | 정상적인 SHA 검증 | **PASS** | manifest structure, input SHA, output SHA, and SHA256SUMS passed |
| T11 | --force 사용 시도 | **PASS** | --force is not permitted |
| T12 | SHA256SUMS 산출물 SHA 불일치 | **PASS** | SHA256SUMS verification failed |
| T13 | 빈 기존 RUN_DIR 기본 거부 | **PASS** | RUN_DIR already exists; empty-directory reuse requires --new-run and --allow-empty-existing |

## Phase 3

| ID | Test | Result | Actual / Detail |
|---|---|---|---|
| T14 | 동시 RUN 2건 중 1건만 생성 | **PASS** | passes=1; reject=RUN_ID_DUPLICATE; run_dirs=1; manifest_count |
| T15 | stale lock 자동 삭제 금지·수동 break | **PASS** | first=LOCK_STALE; lock_preserved=True; break=LOCK_BROKEN; quarantine=1 records=1; retry=RUN_ID_DUPLICATE; live_break=LOCK_ALIVE |
| T16 | symlink 방어 | **PASS** | run_dir_symlink=RUN_DIR_IS_SYMLINK; setup_run=COMPLETED; output_symlink=OUTPUT_OUTSIDE_RUN_DIR; binary_symlink=COMPLETED; resolved_recorded=binary_resolved=/home/ubuntu/T12_work/final_clean_run/phase3/fixture/T16_binary_symlink/inputs/fake_swift_target; runs_root_symlink=COMPLETED; runs_root_recorded=binary_resolved=/home/ubuntu/T12_work/final_clean_run/phase3/fixture/T16_runs_root_symlink/inputs/fake_swift; runs_root_resolved=/home/ubuntu/T12_work/final_clean_run/phase3/fixture/T16_runs_root_symlink/real_runs |
| T17 | path traversal 방어 | **PASS** | '../escape'->INVALID_RUN_ID; 'a/b'->INVALID_RUN_ID; '..'->INVALID_RUN_ID; '/abs/path'->INVALID_RUN_ID; escape_created=False; setup_run=COMPLETED; traversal=OUTPUT_OUTSIDE_RUN_DIR |
| T18 | running manifest 미생성 산출물 비필수 | **PASS** | count0=PASS; count2=PASS; statistics/restart_absent |
| T19 | planned→running→completed/failed 전이 | **PASS** | planned=PASS; completed_setup=COMPLETED; completed=PASS; failed_setup=NONZERO_EXIT; failed=PASS; early_failed=PASS; reverse_completed=COMPLETED_IMMUTABLE; reverse_failed=FAILED_IMMUTABLE; manifest_unchanged; missing_history=MANIFEST_FIELD_MISSING |
| T20 | Registry 손상 복구 | **PASS** | reserve_a=RESERVED; recovered_reserve=RESERVED; corrupt_files=1; runs=2 revision=2; no_last_good=REGISTRY_CORRUPT_NO_LAST_GOOD; empty_registry_created=False |
| T21 | 디스크 공간 부족 모의 | **PASS** | preflight=DISK_SPACE_LOW; no_run_dir_on_low_disk; diskfull=ENOSPC; failure_kind=disk_full; registry=failed/partial; enospc=MANIFEST_WRITE_FAILED; manifest_status=running; registry_status=running |
| T22 | 강제 종료 후 재개 | **PASS** | sigterm_ready; sigterm=SIGNAL_SIGTERM; signal=SIGTERM; exit=143; partial_snapshot_preserved; retry=RUN_DIR_EXISTS; timeout=TIMEOUT; timeout_exit=124; timeout_failure=TIMEOUT; timeout_partial_snapshot; sigkill_ready; running_manifest_preserved; lock_preserved; retry2=RUN_DIR_EXISTS; break=LOCK_BROKEN; retry3=RUN_DIR_EXISTS; new_run=COMPLETED; old_snapshot_preserved |
| T23 | --force 거부 | **PASS** | --force->FORCE_NOT_ALLOWED; -f->FORCE_NOT_ALLOWED; --force=true->FORCE_NOT_ALLOWED; no_run_dir_after_force; allow_empty_existing=OPTION_REMOVED; unknown_exit=2 |
| T25 | Registry 동시 writer 4건 | **PASS** | passes=4; revision=4; runs=4; unique_run_ids |
| T26 | Registry tmp 파일 중단 | **PASS** | reserve=RESERVED; quarantined=1; tmp_moved |
| T27/T28 | completed/failed manifest 불변 | **PASS** | run_manifest.json:COMPLETED_IMMUTABLE, unchanged=True; run_manifest.json:FAILED_IMMUTABLE, unchanged=True; setup_runs |
| T29 | output 절대경로 거부 | **PASS** | setup=COMPLETED; absolute=OUTPUT_OUTSIDE_RUN_DIR; outside_not_created |
| T30 | binary SHA 실행 전후 불일치 | **PASS** | pre_exec=BINARY_CHANGED_BEFORE_START; failure=BINARY_CHANGED_BEFORE_START; binary_not_executed; selfmod=BINARY_CHANGED; selfmod_failure=BINARY_CHANGED |
| T31 | completed 후 run.log 변경 | **PASS** | setup=COMPLETED; verify=OUTPUT_SHA_MISMATCH; data_status=quarantined |
| T32 | Registry lock 획득 timeout | **PASS** | lock_timeout=REGISTRY_LOCK_TIMEOUT; no_run_dir |

## Safety

| ID | Test | Result | Actual / Detail |
|---|---|---|---|
| S01 | S01_yaml_outside | **PASS** | code=PATH_OUTSIDE_RUN_DIR; run_dir_not_created |
| S02 | S02_yaml_traversal | **PASS** | code=PATH_TRAVERSAL; run_dir_not_created |
| S03 | S03_yaml_existing | **PASS** | code=PATH_EXISTING_RUN_DIR; run_dir_not_created |
| S04 | YAML symlink escape | **PASS** | code=PATH_SYMLINK_ESCAPE |
| S05 | command argument outside RUN_DIR | **PASS** | code=PATH_OUTSIDE_RUN_DIR; run_dir_not_created |
| S06 | timeout without --kill-on-timeout leaves process running | **PASS** | decision=PASS; timeout_reached=True; kill_requested=False; elapsed=3.3s; timeout_no_kill_event |
| S07 | explicit --kill-on-timeout produces TIMEOUT failure | **PASS** | code=TIMEOUT; failure=TIMEOUT; exit=124; kill_requested=True |
| S08 | suspected stall diagnostics are preserved | **PASS** | decision=PASS; guard_stall.json; suspected_stall=True; stall_since=2026-12-12T12:21:51Z |
| S09 | early failure manifest has early_failure scope | **PASS** | code=INPUT_COPY_FAILED; scope=early_failure; status=failed; validator=PASS |
| S10 | binary execution uses verified fd identity | **PASS** | decision=PASS; fd_exec=/proc/self/fd/3; identity_sha_stable; changed=False |
| S11 | path swap after start cannot change the executed fd | **PASS** | child_ready; code=BINARY_CHANGED; failure=BINARY_CHANGED; original_binary_executed; fd_exec=/proc/self/fd/3; changed=True |
| S12 | schema and code enums are consistent | **PASS** | data_status_enums=[['intact', 'intact_unverified', 'partial', 'lost', 'unknown', 'quarantined']]; manifest_scope_enums=[['planned_reservation', 'run_dir', 'early_failure']]; execution.monitor schema |

## Safety boundary

- All fixtures/results are under the scratch path recorded in `T8_CLEAN_CLONE_REPORT.json`.
- No real `swift` process was started; `fake_swift.py` writes fixed-byte placeholders.
- No operational Registry/RUNS_ROOT, HDF5/Restart/YAML/log, Supabase, WSL path, or Flask server was touched.


## ChatGPT independent verification (user-provided, 2026-12-12)

The user provided a ChatGPT review of the previous candidate ZIP. It reports:

| Check | Result |
|---|---:|
| ZIP SHA | match |
| Internal SHA256SUMS | 20/20 PASS |
| T8 evidence | 8/8 PASS |
| T8 original Python source SHA | 12/12 |
| Python syntax | 12/12 |
| Existing GitHub blob SHA | 8/8 |

The 12-source scope covers the original Phase 2/3 source set, not the new
`t8_pathguard.py`, `run_tests.py`, or `run_safety_tests.py`. This is an external
record, not a WSL or multi-PC operational test. T8 remains OPEN.

See `CHATGPT_INDEPENDENT_VERIFICATION.md`.
