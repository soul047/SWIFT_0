# T8 Phase 3 테스트 계획

- 작성: Manus
- 작성일: 2026-12-03 (KST)
- 상태: **시험 명세. 아직 실행하지 않았다. 실제 SWIFT·실제 RUN_DIR·실제 Registry를 사용하지 않는다.**
- 설계 기준: `T8_PHASE3_DESIGN.md`, `GPT/scripts/t8/schemas/T8_MANIFEST_SCHEMA.json`, `GPT/scripts/t8/schemas/T8_REGISTRY_SCHEMA.json`
- 선행 결과: Phase 2 Sandbox PASS (필수 11/11, 추가 2/2). 이 PASS는 실제 프로젝트 적용 PASS가 아니다.

## 1. 시험 원칙

1. 모든 시험은 `T8_PHASE2_SCRATCH`·`T8_PHASE3_SCRATCH` 또는 `run_tests.py`가 만드는 tempfile scratch 안에서만 수행한다. 고정 `/tmp/t8_phase3_sandbox_<timestamp>/`를 전제로 하지 않는다.
2. 실제 SWIFT 바이너리 대신 **가짜 실행 파일**을 사용한다. 실제 SWIFT 계산은 하지 않는다.
3. `DemoImpactRun3`, `DemoImpactRun4`, T4-1/T4-2 산출물, WSL 저장소에는 쓰지 않는다.
4. 실제 `RUN_REGISTRY.json`을 만들지 않는다. 테스트용 Registry만 만든다.
5. 테스트 종료 후 scratch를 삭제하지 않는다. 실패 증거를 보존한다.
6. 테스트 코드와 결과는 Git에 commit/push하지 않는다. 별도 승인 전에는 실제 프로젝트에 복사하지 않는다.
7. Phase 2 코드와 결과 SHA는 변경하지 않는다. Phase 3 코드는 현재 GitHub의 `GPT/scripts/t8/phase3/`에 있으며, 이전 설계 단계의 `src/` 배치는 역사 기록으로만 남긴다.

## 2. 시험 환경

현재 GitHub 배치(정본):

```text
GPT/scripts/t8/
  run_tests.py               # clean-clone 통합 실행기
  phase2/
    run_phase2_tests.py
    manifest_validator.py
    preflight_validator.py
    t8_common.py
  phase3/
    run_phase3_tests.py
    fake_swift.py
    build_evidence.py
    t8_common3.py
    t8_lock.py
    t8_manifest.py
    t8_pathguard.py
    t8_registry.py
    t8_run_guard.py
  safety/
    run_safety_tests.py
  schemas/
    T8_MANIFEST_SCHEMA.json
    T8_REGISTRY_SCHEMA.json
    T8_HOST_PROFILE_SCHEMA.json
  README.md
  README_PHASE3.md
```

시험 실행 시 생성되는 scratch(코드가 아니라 fixture·결과):

```text
<T8_PHASE3_SCRATCH>/
  registry/                  # 테스트 Registry, lock, last-good
  runs/                      # 가짜 RUNS_ROOT
  inputs/                    # 가짜 YAML, HDF5, binary
  fake_swift/                # 성공·실패·지연·SIGTERM 무시 모드
  results/
    phase3_results.json
    TEST_RESULTS.md
    logs/
  evidence/                  # 실패 시 보존
```

`run_tests.py`는 clean clone마다 고유 scratch를 만들고 `phase2`, `phase3`, `safety`를 순서대로 실행한다. Phase 2 결과는 `T8_PHASE2_RESULTS`로 Phase 3에 전달한다.

- Python 3.12 표준 라이브러리만 사용한다. 추가 패키지 설치는 하지 않는다.
- `fcntl`, `os`, `pathlib`, `json`, `hashlib`, `subprocess`, `signal`, `tempfile`을 사용한다.
- 실제 `swift` 명령은 `PATH`에서 제거하거나 가짜 binary로 대체한다. 테스트 중 실제 SWIFT 프로세스가 0인지 확인한다.
- 모든 경로는 `T8_PHASE2_SCRATCH` 또는 `T8_PHASE3_SCRATCH`(미설정 시 `tempfile.mkdtemp`) 아래인지 `realpath`로 검사한다. `T8_SANDBOX_ROOT`는 현재 코드에서 사용하지 않는다.

## 3. 공통 fixture

| fixture | 내용 | 목적 |
|---|---|---|
| `valid_run_id` | `swift0-impact-20261204-01` | 정상 생성 |
| `valid_inputs` | 가짜 YAML, 가짜 HDF5, 실행 가능한 가짜 binary | 입력 SHA 검증 |
| `empty_registry` | `schema_version=1.0`, `revision=0`, `runs=[]`, `last_known_good_sha256=null` | 최초 상태 |
| `legacy_run` | `swift0-impact-20261202-02`, `data_status=intact`, `manifest_scope=legacy` | 기존 RUN 보호 |
| `fake_swift_success` | snapshot 3개, statistics, restart, exit 0 | completed |
| `fake_swift_fail` | snapshot 1개, exit 1 | failed |
| `fake_swift_sleep` | SIGTERM/SIGINT 대기 | 강제 종료 |
| `fake_swift_kill` | SIGKILL 전까지 running | stale lock |
| `fake_swift_diskfull` | `ENOSPC` 모의 | 디스크 부족 |
| `fake_swift_ignore_term` | SIGTERM 무시, 제한 시간 후 exit | 강제 종료 정책 |

가짜 HDF5는 실제 HDF5 라이브러리 없이 고정 바이트 파일로 만든다. Phase 3 보호 계층은 HDF5 물리 검증을 하지 않으므로 바이트 파일이면 충분하다. 실제 HDF5 검증은 Phase 4 이후 별도 시험이다.

## 4. Phase 2 회귀 시험 (T01–T13)

Phase 2의 기존 테스트 코드와 결과를 **변경하지 않고** 그대로 실행한다. 기대 결과는 Phase 2 `TEST_RESULTS.md`의 13/13 PASS다.

| ID | 시험 | 기대 |
|---|---|---|
| T01 | 정상 신규 RUN_ID | PASS |
| T02 | 이미 존재하는 RUN_DIR | REJECT |
| T03 | 중복 RUN_ID | REJECT |
| T04 | running 상태 RUN 재사용 | REJECT |
| T05 | completed 상태 RUN 재사용 | REJECT |
| T06 | 필수 Manifest 필드 누락 | REJECT |
| T07 | 잘못된 JSON | REJECT |
| T08 | 입력 SHA 불일치 | REJECT |
| T09 | 산출물 SHA 불일치 | REJECT |
| T10 | 정상 SHA 검증 | PASS |
| T11 | `--force` 사용 시도 | REJECT |
| T12 | SHA256SUMS 불일치 | REJECT |
| T13 | 빈 기존 RUN_DIR 거부 | REJECT |

회귀 판정: 13/13 PASS. 하나라도 FAIL이면 Phase 3 시험을 중단하고 Phase 2 회귀 실패로 보고한다.

## 5. Phase 3 신규 시험 (T14–T24)

### T14. 동시 Preflight 2건 중 1건만 생성

- fixture: 같은 `run_id`, 같은 `RUNS_ROOT`, 두 프로세스를 barrier로 동시에 시작.
- 절차:
  1. Registry에 해당 ID가 없음을 확인한다.
  2. 두 프로세스가 동시에 Preflight → 예약 → `mkdir`을 시도한다.
  3. 결과 디렉터리와 manifest를 검사한다.
- 기대: 정확히 1건 PASS, 1건 `RUN_DIR_EXISTS` 또는 `RUN_ID_DUPLICATE` REJECT. RUN_DIR은 1개, manifest는 1개.
- 실패 시: 두 건 모두 생성되거나 한 건이 기존 디렉터리를 재사용하면 FAIL.
- 복구 확인: 승자 RUN_DIR은 보존, 패자는 아무 파일도 만들지 않았는지 확인.

### T15. Lock stale 처리

- fixture: `locks/<run_id>.lock`에 존재하지 않는 PID 또는 PID 재사용을 모사한 start time 기록.
- 절차:
  1. 자동 Preflight가 stale lock을 자동 삭제하지 않는지 확인한다.
  2. `--break-lock` 없이 재시도 → REJECT.
  3. `--break-lock --run-id ... --confirm-run-id ... --reason ...` 실행.
  4. lock이 `locks/quarantine/`으로 이동했는지 확인한다.
  5. 같은 ID로 새 실행 시도 → 여전히 RUN_DIR/Registry 중복으로 REJECT.
- 기대: 자동 break 없음, 수동 break는 증거 이동만 수행, RUN_DIR 삭제 없음.
- 복구 확인: break 기록과 quarantine lock이 남는다.

### T16. Symlink 방어

- fixture:
  - `RUNS_ROOT/<run_id>`가 외부 디렉터리를 가리키는 symlink.
  - `outputs.snapshots.first`가 `run_dir` 밖을 가리키는 symlink.
  - `inputs.binary`가 symlink.
- 절차: 각각 Preflight/Manifest 검증을 실행한다.
- 기대:
  - RUN_DIR symlink: `RUN_DIR_IS_SYMLINK` REJECT.
  - output symlink: `OUTPUT_OUTSIDE_RUN_DIR` REJECT.
  - binary symlink: realpath와 resolved path를 기록하고 regular file이면 허용. 대상이 실행 중 바뀌면 SHA 불일치로 REJECT.
- 복구 확인: symlink 대상 파일은 수정되지 않는다.

### T17. Path traversal

- fixture: `run_id`에 `../escape`, `a/b`, `..`, absolute path; manifest output path에 `../../outside`.
- 절차: 각 입력을 validator와 atomic creator에 전달한다.
- 기대: 전부 `INVALID_RUN_ID` 또는 `OUTPUT_OUTSIDE_RUN_DIR` REJECT. `RUNS_ROOT` 밖에 파일이 생기지 않는다.
- 복구 확인: `find`로 sandbox 밖 쓰기 0건 확인.

### T18. Running Manifest에 미생성 산출물 비필수

- fixture: RUN_DIR과 `run_manifest.json`만 있고 snapshot/statistics/restart가 0개.
- 절차: `execution.status=running`, `outputs.snapshots.count=0`으로 manifest validator 실행.
- 기대: PASS. `statistics`, `restart`, `sha256sums`가 없어도 REJECT하지 않는다.
- 추가: snapshot 2개만 있는 running manifest도 PASS. `count`는 실제 파일 수와 일치해야 한다.
- 실패 시: running에서 statistics/restart를 필수로 요구하면 FAIL.

### T19. planned → running → completed/failed 전이

- fixture: planned 예약 JSON, running manifest, completed manifest, failed manifest.
- 절차:
  1. planned 상태에서 RUN_DIR이 없고 outputs count=0인지 검증한다.
  2. running으로 전이할 때 start_utc/pid가 채워지는지 검증한다.
  3. completed로 전이할 때 exit 0, SHA256SUMS, statistics, postflight PASS가 채워지는지 검증한다.
  4. failed로 전이할 때 failure 객체와 postflight FAIL이 채워지는지 검증한다.
  5. completed/failed에서 다시 running으로 되돌리는 전이를 거부하는지 검증한다.
- 기대: 정방향 전이 PASS, 역방향 전이 REJECT, status_history 누락 REJECT.
- 복구 확인: 실패한 전이 시 기존 manifest가 그대로 남는다.

### T20. Registry 손상 복구

- fixture:
  - 정상 Registry + `last-good`.
  - 손상 JSON + `last-good`.
  - 손상 JSON + `last-good` 없음.
- 절차: Registry loader와 writer를 실행한다.
- 기대:
  - 손상 + last-good: corrupt 파일을 `RUN_REGISTRY.corrupt.<UTC>.json`으로 격리하고 last-good 복원, revision 유지.
  - 손상 + last-good 없음: fail closed, 빈 Registry로 자동 초기화하지 않음.
  - 복원 후 새 RUN 예약 가능.
- 복구 확인: corrupt 원본과 복원 로그가 남는다.

### T21. 디스크 공간 부족 모의

- fixture: 가짜 writer가 `ENOSPC`를 발생시키는 파일 시스템 래퍼.
- 절차:
  1. Preflight에서 여유 공간 임계값 미달 → 시작 거부.
  2. 실행 중 `ENOSPC` → SIGTERM/중단, failed manifest 시도.
  3. manifest/SHA 기록 중 `ENOSPC` → 기존 파일 유지.
- 기대: SWIFT 시작 전이면 프로세스 0; 실행 중이면 부분 산출물 보존, completed로 가장하지 않음.
- 복구 확인: 공간 확보 후 새 RUN_ID로만 재실행.

### T22. 강제 종료 후 재개

- fixture: `fake_swift_sleep`와 `fake_swift_kill`.
- 절차:
  1. 실행 중 SIGTERM → failed manifest, signal/exit code 기록.
  2. 실행 중 SIGKILL → running manifest + lock stale.
  3. 같은 RUN_ID 재시도 → REJECT.
  4. 새 RUN_ID로 재개 → PASS.
- 기대: 기존 RUN_DIR 재사용 0, 부분 산출물 보존, 새 RUN_ID만 통과.
- 복구 확인: stale lock은 수동 break 후에도 기존 RUN_DIR을 재사용하지 않는다.

### T23. `--force` 거부

- fixture: 정상 RUN_ID와 기존 RUN_DIR.
- 절차: `--force`, `-f`, `--force=true`를 각각 전달한다.
- 기대: 전부 `FORCE_NOT_ALLOWED` REJECT, RUN_DIR 변경 0.
- 추가: 알 수 없는 옵션은 argparse 오류로 종료하고, `--force`는 명시적 코드로 거부한다.

### T24. T4-2 무변경 WSL 읽기 전용 확인

- 이 시험은 Manus 클라우드 sandbox에서 실행하지 않는다. WSL `minhoo`에서 사용자가 읽기 전용 명령을 실행하고 출력을 제공한다.
- 확인 대상:
  - `DemoImpactRun4`의 25개 snapshot, statistics, run.log, restart, YAML, combined HDF5.
  - 기존 T4-2 SHA와 비교.
- 기대: 모든 SHA 불변, 파일 수 불변, 신규 파일 0.
- 이 시험은 Phase 3 코드가 WSL에 적용되지 않았음을 확인하는 **적용 전 안전성 검사**다. 자동화된 T14–T23과 별도로 PASS/FAIL을 기록한다.

## 6. 추가 방어 시험 (T25–T32)

| ID | 시험 | 기대 |
|---|---|---|
| T25 | Registry 동시 writer 2건 | revision이 1씩 증가, lost update 0 |
| T26 | Registry tmp 파일 중단 | 기존 Registry 유효, tmp는 격리 |
| T27 | completed manifest 덮어쓰기 시도 | `COMPLETED_IMMUTABLE` REJECT |
| T28 | failed manifest 덮어쓰기 시도 | `FAILED_IMMUTABLE` REJECT |
| T29 | output이 RUN_DIR 밖 절대경로 | `OUTPUT_OUTSIDE_RUN_DIR` REJECT |
| T30 | binary SHA 실행 전후 불일치 | `BINARY_CHANGED` REJECT, 실행 중단 |
| T31 | run.log가 completed 후 변경 | SHA 검증 FAIL, `quarantined` 표시 |
| T32 | Registry lock 획득 timeout | fail closed, RUN_DIR 생성 0 |

## 7. 시험 결과 판정

Phase 3 Sandbox PASS 조건:

1. Phase 2 회귀 T01–T13: 13/13 PASS.
2. 신규 T14–T23: 10/10 PASS.
3. 추가 T25–T32: 8/8 PASS.
4. T24: 사용자 WSL 읽기 전용 확인 PASS (별도 증거).
5. 모든 테스트 파일이 sandbox 안에만 존재.
6. 실제 SWIFT 프로세스 0.
7. 실제 `DemoImpactRun3`/`DemoImpactRun4` 변경 0.
8. Git working tree가 시작 전과 동일.
9. Phase 2 코드·결과 SHA 불변.
10. JSON 결과와 Markdown 결과표가 일치.

하나라도 FAIL이면 Phase 3 구현 적용을 중단한다. 실패 증거를 보존하고, 수정 전후 SHA와 원인을 보고한다.

## 8. 결과 파일

```text
results/
  phase3_results.json       # 테스트 ID, 기대, 실제, PASS/FAIL, 오류 코드
  TEST_RESULTS.md           # 사람이 읽는 결과표
  SHA256SUMS                # 테스트 산출물 SHA
  logs/                     # 각 테스트 stdout/stderr
evidence/
  <test-id>/                # 실패 시 fixture와 로그
```

`phase3_results.json`은 최소한 다음 필드를 가진다.

```json
{
  "schema_version": "1.0",
  "suite": "t8-phase3-sandbox",
  "started_utc": "2026-12-04T00:00:00Z",
  "ended_utc": "2026-12-04T00:00:00Z",
  "tests": [
    {"id": "T14", "expected": "one PASS, one REJECT", "actual": "...", "result": "PASS"}
  ],
  "summary": {"pass": 0, "fail": 0, "total": 0},
  "safety": {
    "all_paths_under_sandbox": true,
    "swift_processes": [],
    "real_run_dirs_unchanged": true,
    "git_unchanged": true
  }
}
```

## 9. 시험 중단·보고 조건

다음 중 하나가 발생하면 즉시 중단하고 사용자에게 보고한다.

- sandbox 밖 파일 쓰기 발견
- 실제 SWIFT 프로세스 발생
- 실제 RUN_DIR 변경 발견
- T4-2 SHA 불일치
- Git 상태 변화
- Phase 2 코드/결과 SHA 변화
- Registry 손상 복구 실패
- 반복 재현되는 교착 상태

중단 시 sandbox를 삭제하지 않고, 마지막 성공 단계와 실패 증거 경로를 보고한다.

## 13. 2026-12-12 추가 Safety Suite

기존 T14–T32 17개 시험은 유지한다. 별도 `GPT/scripts/t8/safety/run_safety_tests.py`가 S01–S12를 수행한다.

| ID | 검증 |
|---|---|
| S01 | YAML 절대경로 outside |
| S02 | YAML `..` traversal |
| S03 | YAML 기존 RUN_DIR 참조 |
| S04 | RUN_DIR 내부 symlink escape |
| S05 | command argv outside |
| S06 | timeout without `--kill-on-timeout` no kill |
| S07 | explicit `--kill-on-timeout` TIMEOUT |
| S08 | suspected stall diagnostics |
| S09 | early failure manifest validator |
| S10 | binary fd identity |
| S11 | path swap after start cannot change executed fd |
| S12 | schema/code enum consistency |
| S13 | YAML output path cannot alias an allowed input |
| S14 | command positional YAML must match the verified YAML |
| S15 | read-only InitialConditions input is accepted |
| S16 | output subdir inside RUN_DIR is accepted |

실행:

```bash
python3 GPT/scripts/t8/run_tests.py --scratch /tmp/t8-clean-clone-run
```

2026-12-12 결과는 Phase 2 13/13, Phase 3 17/17, safety 16/16, 합계 46/46 PASS다. 초기 v2의 safety 12/12는 S13–S16 추가 전 역사 기록으로 보존한다. 상세: `T8_SAFETY_TEST_PLAN.md`.

## 14. 2026-12-12 문서 정합성 정정

- `T8_SANDBOX_ROOT` 표기는 실제 구현에서 사용하지 않는 과거 설계 표기다. 현재는 `T8_PHASE2_SCRATCH`, `T8_PHASE3_SCRATCH`, `T8_PHASE2_RESULTS`를 사용한다.
- 고정 `/tmp/t8_phase3_sandbox_<timestamp>/src/` 구조는 초기 설계 기록이다. 현재 GitHub 정본은 `GPT/scripts/t8/run_tests.py`, `phase2/`, `phase3/`, `safety/`, `schemas/`이며, scratch는 실행 시 tempfile 또는 지정된 환경변수 아래에 생성된다.
- Schema 참조는 `GPT/scripts/t8/schemas/T8_MANIFEST_SCHEMA.json`, `T8_REGISTRY_SCHEMA.json`, `T8_HOST_PROFILE_SCHEMA.json`으로 통일한다.
- 운영 `RUNS_ROOT` 기본값은 WSL 운영 profile의 값이며, Sandbox 시험은 그 값을 사용하지 않는다. 이 구분은 `T8_PHASE3_DESIGN.md` 13절을 따른다.
