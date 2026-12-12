# T8 Safety Test Plan and 2026-12-12 Results

작성: 2026-12-12 (KST)  
대상: `GPT/scripts/t8/safety/run_safety_tests.py`  
상태: **Sandbox 16/16 PASS. WSL ext4 미실행.**

## 1. 목적

이 suite는 기존 Phase 2/3 30/30에 Safety S01–S16 16/16을 더해 전체 46/46을 구성하며, 2026-12-12 추가 발견 문제 A–D를 검증한다. 실제 SWIFT 계산, 운영 Registry/RUNS_ROOT, T4-1/T4-2 원본, Supabase는 사용하지 않는다. 모든 fixture는 tempfile scratch 아래에서 생성한다.

## 2. 실행 방법

```bash
python3 GPT/scripts/t8/safety/run_safety_tests.py
```

또는 Phase 2/3와 함께:

```bash
python3 GPT/scripts/t8/run_tests.py --scratch /tmp/t8-clean-clone-run --report-dir /tmp/t8-report
```

`T8_PHASE3_SCRATCH`를 지정하지 않으면 고유 tempfile 디렉터리를 만든다. 결과는 `<scratch>/results/safety_results.json`과 `TEST_RESULTS.md`다.

## 3. 시험 목록

| ID | 시나리오 | 기대 | 실제 2026-12-12 |
|---|---|---|---|
| S01 | YAML `output_dir`가 RUN_DIR 밖 절대경로 | `PATH_OUTSIDE_RUN_DIR`, RUN_DIR 미생성 | PASS |
| S02 | YAML `output_dir`에 `..` traversal | `PATH_TRAVERSAL`, RUN_DIR 미생성 | PASS |
| S03 | YAML `output_dir`가 기존 RUN_DIR | `PATH_EXISTING_RUN_DIR`, RUN_DIR 미생성 | PASS |
| S04 | RUN_DIR 내부 symlink가 외부를 가리킴 | `PATH_SYMLINK_ESCAPE` | PASS |
| S05 | command output 옵션이 RUN_DIR 밖 경로 | `PATH_OUTSIDE_RUN_DIR`, RUN_DIR 미생성 | PASS |
| S06 | `--timeout 1`, `--kill-on-timeout` 없음 | process 종료 없이 완료, `timeout_reached=true`, `kill_requested=false`, `timeout_no_kill` event | PASS |
| S07 | `--timeout 1 --kill-on-timeout` | `TIMEOUT`, exit 124, manifest failure TIMEOUT | PASS |
| S08 | stall warning 0.5초, 3초 sleep | `guard_stall.json`의 `suspected_stall=true`, `stall_since_utc` | PASS |
| S09 | input copy failure 주입 | `INPUT_COPY_FAILED`, `manifest_scope=early_failure`, validator PASS | PASS |
| S10 | 정상 실행 | `binary_fd_exec=/proc/self/fd/N`, 전후 identity 동일 | PASS |
| S11 | child 시작 후 binary path 교체 | 원본 fd 실행, `BINARY_CHANGED`, `binary_identity_changed=true` | PASS |
| S12 | schema/code enum 일치 | `data_status`와 `manifest_scope` enum 일치, `execution.monitor` 존재 | PASS |
| S13 | YAML `output_dir`가 allowed input을 가리킴 | `PATH_OUTPUT_OVERLAPS_INPUT`, RUN_DIR 미생성 | PASS |
| S14 | command positional YAML이 `wrong.yml` | `PATH_COMMAND_YAML_MISMATCH`, RUN_DIR 미생성 | PASS |
| S15 | `InitialConditions.file_name`이 allowed read-only input | `PASS`, RUN_DIR 생성 | PASS |
| S16 | `Snapshots.subdir`가 RUN_DIR 내부 | `PASS`, RUN_DIR 생성 | PASS |

## 4. 결과

- Suite: **16/16 PASS**.
- Phase 2/3와 함께 실행한 clean-clone 결과: Phase 2 **13/13**, Phase 3 **17/17**, safety **16/16**, 합계 **46/46 PASS**.
- 2026-12-12 초기 v2 결과는 safety **12/12**였으며, 위 S13–S16 추가 전 기록으로 보존한다.
- 최신 결과 JSON: `GPT/evidence/T8_2026-12-12/clean_clone_46/safety_results.json`.
- 최신 통합 report: `GPT/evidence/T8_2026-12-12/clean_clone_46/T8_CLEAN_CLONE_REPORT.json`.
- 수정 전·후 path guard 재현: `GPT/evidence/T8_2026-12-12/T8_PATHGUARD_REGRESSION_FIX.json`.
- 이전 42/42 rerun 결과: `GPT/evidence/T8_2026-12-12/T8_RERUN_2026-12-12_TEST_RESULTS.md` (역사 기록).

## 5. 해석과 한계

- S06은 “timeout 도달”과 “kill 승인”을 분리한다. timeout은 진단 신호이고, 사용자 명시 `--kill-on-timeout` 없이는 프로세스를 종료하지 않는다.
- S08의 `suspected_stall`은 확인된 실패가 아니다. 증거를 보존하고 운영자 판단을 기다린다.
- S10/S11은 Linux `/proc/self/fd`를 사용한다. WSL ext4에서 동일 동작을 재시험해야 한다. `/dev/fd` fallback은 구현했지만 WSL에서 별도 확인이 필요하다.
- S12는 외부 `jsonschema` 패키지 없이 enum 일치만 확인한다. 완전한 JSON Schema 검증은 CI에 `jsonschema`를 추가한 뒤 별도 시험한다.
- 이 결과는 단일 Linux Sandbox 결과이며, WSL ext4·다중 PC 운영 PASS가 아니다.
