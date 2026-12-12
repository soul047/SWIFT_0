# T8 Phase 3 OPEN 결정 대장

- 작성: Manus
- 작성일: 2026-12-03 (KST)
- 범위: Phase 2 보고서의 OPEN-01–OPEN-10, Phase 3 설계 중 추가로 확인된 결정 사항
- 상태 표기:
  - **CLOSED**: 설계 확정. Phase 3 구현에서 이 결정을 따른다.
  - **OPEN**: 사용자 결정 또는 실제 환경 확인이 필요하다.
  - **DEFERRED**: 후속 Phase 또는 별도 승인으로 이관한다.

## 1. 집계

| 상태 | 건수 | 의미 |
|---|---:|---|
| CLOSED | 19 | 기술 설계 확정 |
| OPEN | 1 | 실제 Registry·RUNS_ROOT 초기 생성 승인 |
| DEFERRED | 6 | 구현·실데이터 적용·백업·복구 조사 |
| 합계 | 26 | |

**OPEN-01–OPEN-10은 모두 CLOSED다.** 남은 OPEN은 기술 설계의 미결정이 아니라, 실제 프로젝트에 파일을 만들기 전에 필요한 사용자 승인이다.

## 2. Phase 2 OPEN 항목 (OPEN-01–OPEN-10)

| ID | 결정 | 상태 | 선택 이유 | 예상 실패 | 복구 방법 |
|---|---|---|---|---|---|
| OPEN-01 | Registry 공식 경로를 `PROJECT_ROOT/GPT/registry/RUN_REGISTRY.json`, lock을 같은 디렉터리의 `RUN_REGISTRY.lock`으로 고정. Schema는 `T8_REGISTRY_SCHEMA.json` | CLOSED | 프로젝트 기록과 함께 Git으로 추적 가능하고, WSL·클라우드에서 상대경로로 재현 가능 | Registry와 lock이 다른 파일시스템에 있으면 `flock`이 무의미해짐 | 같은 디렉터리임을 `realpath`로 검사하고, 다르면 fail closed |
| OPEN-02 | 빈 기존 RUN_DIR도 거부. `--allow-empty-existing` 예외 폐지 | CLOSED | 빈 디렉터리와 “mkdir 직후 중단된 RUN”을 구분할 수 없고, 재사용은 감사 추적을 끊음 | 정상적인 빈 디렉터리를 거부해 사용자가 불편함 | 새 RUN_ID 발급. 기존 빈 디렉터리는 `quarantined`로 표시하고 수동 검토 |
| OPEN-03 | `--force`는 parser 이전 단계에서 명시적으로 거부. “인식 후 거부”를 표준으로 함 | CLOSED | 자동화·오타로 인한 강제 덮어쓰기를 조기에 차단하고, 미지원 옵션과 구분 가능 | 사용자가 `--force`로 우회하려 함 | `FORCE_NOT_ALLOWED` 반환. 우회 옵션 없음. 새 RUN_ID만 안내 |
| OPEN-04 | Manifest를 `planned`/`running`/`completed`/`failed` 4상태로 분리. running은 `execution`+`inputs`+빈 `outputs` 허용 | CLOSED | 실행 중 아직 없는 산출물을 요구하면 정상 실행이 실패함 | running에서 statistics/restart를 필수로 요구하는 구현 | `T8_MANIFEST_SCHEMA.json`의 상태별 조건을 validator가 강제 |
| OPEN-05 | 신규 RUN_DIR 이름을 `RUNS_ROOT/<run_id>`로 강제. 기존 legacy 디렉터리는 이름 변경 없이 Registry에 등록 | CLOSED | RUN_ID와 경로를 1:1로 만들어 중복·혼합 디렉터리를 방지 | 기존 `DemoImpactRun3`/`Run4`를 새 규칙으로 오인 | `manifest_scope=legacy`로 구분. 기존 디렉터리 이동·이름 변경 금지 |
| OPEN-06 | `outputs.run_log`를 정식 필드로 추가. running에서는 SHA `null`, 종료 후 SHA 확정. `SHA256SUMS`에 포함 | CLOSED | 로그와 manifest의 연결을 명시하고, 실행 중 로그 변경과 완료 후 고정을 구분 | 실행 중 로그 SHA를 기록해 완료 후 불일치 | running은 `null`, completed에서만 SHA 기록. 변경 시 `quarantined` |
| OPEN-07 | 외부 binary는 절대경로만 허용. realpath·regular file·실행권한·SHA를 검증하고, symlink는 resolved path를 기록 | CLOSED | SWIFT binary가 RUN_DIR 밖에 있는 실제 구조를 허용하면서 교체 공격을 줄임 | symlink 대상이 실행 중 바뀜 | 실행 전후 SHA 비교. 불일치 시 `BINARY_CHANGED`로 중단 |
| OPEN-08 | 전역 Registry lock + per-RUN lock + `os.mkdir(exist_ok=False)` + tmp/`os.replace`로 TOCTOU를 해결 | CLOSED | Preflight만으로는 검사와 생성 사이의 경쟁 조건을 막을 수 없음 | 두 프로세스가 동시에 같은 RUN_ID 생성 | 하나만 `mkdir` 성공, 다른 하나는 `RUN_DIR_EXISTS`/`RUN_ID_DUPLICATE` 거부 |
| OPEN-09 | `aborted`는 `failed`의 부분집합(`failure.kind=aborted`)으로 기록. `quarantined`는 Registry `data_status`/검토 표시로 사용 | CLOSED | Manifest 상태를 4개로 유지하면서 기존 상태 모델과 호환 | `aborted`를 별도 manifest 상태로 요구 | Manifest에는 `failed`+`kind=aborted`. Registry에는 `execution_status=aborted` 허용 |
| OPEN-10 | snapshot count는 `.hdf5` 파일 수만 센다. `.xmf`는 `outputs.xmf`로 분리. running/failed는 partial count 허용 | CLOSED | SWIFT 산출물의 실제 구조와 맞고, `.xmf`를 snapshot으로 오계산하지 않음 | partial snapshot을 completed로 오판 | completed는 기대 수·마지막 snapshot·SHA256SUMS 모두 일치해야 함 |

## 3. 추가 결정 (A-01–A-08)

| ID | 결정 | 상태 | 이유 | 예상 실패 | 복구 |
|---|---|---|---|---|---|
| A-01 | planned 예약은 `GPT/registry/planned/<run_id>.json`에 만들고 RUN_DIR에는 만들지 않음 | CLOSED | RUN_DIR 생성 전 manifest를 만들면 빈 디렉터리 정책과 충돌 | planned 파일과 RUN_DIR manifest가 이중으로 존재 | planned는 불변 증거로 보존. Registry `manifest_path`는 running부터 RUN_DIR manifest를 가리킴 |
| A-02 | Lock stale은 PID + `/proc/<pid>/stat` start time으로 판정. 자동 break 금지, 수동 `--break-lock`만 허용 | CLOSED | PID 재사용과 자동 삭제 사고를 방지 | 살아 있는 프로세스의 lock을 잘못 break | PID/start time 재확인. 살아 있으면 거부. break 기록·quarantine lock 보존 |
| A-03 | completed/failed manifest는 불변. 수정은 새 파일/status history로만 | CLOSED | 완료·실패 증거를 덮어쓰지 않기 위함 | 운영자가 오타를 고치려고 직접 수정 | 새 정정 이벤트와 새 파일 사용. 기존 파일은 읽기 전용 |
| A-04 | Registry 손상 시 corrupt 파일 격리 후 last-good 복원. last-good 없으면 fail closed | CLOSED | 빈 Registry 자동 초기화는 중복 RUN_ID 재사용을 허용함 | 손상 파일을 빈 파일로 덮어써 이력 상실 | corrupt 원본 보존, last-good SHA 검증, 복구 불가 시 새 RUN 금지 |
| A-05 | Binary symlink는 realpath로 해석하고, 링크와 대상 경로를 모두 기록. 실행 전후 SHA 비교 | CLOSED | `/usr/bin/swift` 같은 정상 symlink를 허용하면서 교체를 감지 | 링크 대상이 실행 중 교체됨 | `BINARY_CHANGED`로 중단. 기존 RUN_DIR 보존 |
| A-06 | 디스크 여유 공간 기본 임계값 5 GiB. 미달이면 SWIFT 시작 거부 | CLOSED | T4-2 snapshot 약 356 MB보다 충분히 크고, 작은 디스크에서 조기 중단 가능 | 임계값이 너무 높아 정상 실행 거부 | `T8_MIN_FREE_BYTES`로 조정하되, 0으로 낮추는 것은 금지 |
| A-07 | `RUNS_ROOT` 기본값 `/home/soulm/SWIFT/runs`. `T8_RUNS_ROOT`로만 변경 | CLOSED | 기존 examples/공식 예제와 새 RUN을 분리 | 기존 디렉터리와 섞임 | realpath 검사. 기본값 밖은 명시적 환경변수와 승인 필요 |
| A-08 | `--allow-empty-existing`를 Phase 3에서 제거. Phase 2 코드는 기록용으로만 보존 | CLOSED | 예외를 남기면 OPEN-02 결정이 무력화됨 | Phase 2 코드를 그대로 재사용해 예외가 되살아남 | Phase 3 wrapper에서 옵션 자체를 거부. Phase 2 코드 수정 없음 |
| A-09 | 두 JSON Schema는 `.gitignore:427`의 `*.json` 때문에 Git 미추적. 커밋 시 `git add -f` 또는 명시적 예외 규칙 사용 | CLOSED | Schema는 문서 산출물이므로 누락되면 Phase 3 구현이 참조할 수 없음 | `git add .`로는 Schema가 커밋되지 않음 | 이번 단계에서는 `.gitignore` 수정·커밋 없음. Phase 3 커밋 전에 추적 여부를 확인 |

## 4. OPEN 항목 (O-01)

| ID | 항목 | 상태 | 필요한 결정 | 결정 전 금지 |
|---|---|---|---|---|
| O-01 | 실제 Registry·RUNS_ROOT 최초 생성 승인 | **OPEN** | `GPT/registry/RUN_REGISTRY.json`과 `/home/soulm/SWIFT/runs`를 실제 WSL에 만들 시점과 담당자. 빈 Registry 부트스트랩은 별도 승인 필요 | 실제 Registry 생성, 디렉터리 생성, 기존 RUN 등록, SHA backfill |

이 항목은 설계 미결정이 아니다. 설계는 확정됐지만, 실제 파일을 만드는 행위는 별도 승인 없이 하지 않는다. Phase 3 Sandbox 시험은 테스트용 Registry만 사용하므로 O-01 없이 진행할 수 있다.

## 5. DEFERRED 항목 (D-01–D-06)

| ID | 항목 | 상태 | 이관 대상 | 이유 |
|---|---|---|---|---|
| D-01 | Phase 3 실제 코드 구현 (`t8_run_guard.py` 등) | DEFERRED | Phase 3 구현 승인 | 이번 단계는 설계만 |
| D-02 | 실제 프로젝트 적용·기존 RUN 등록 | DEFERRED | Phase 4 | O-01 승인과 Sandbox PASS 필요 |
| D-03 | Archive·복구 시험 | DEFERRED | Phase 5 | 대용량 복사·복구 정책 별도 |
| D-04 | T4-2 원본 SHA의 WSL 독립 검증 | DEFERRED | 사용자 WSL 읽기 전용 확인 | 클라우드 sandbox에 WSL이 마운트되지 않음 |
| D-05 | T4-1 원본 복구 조사 | DEFERRED | 별도 사건 조사 | 현재 로컬 범위에서 복구 불가 |
| D-06 | Windows 그림자 복사본·OneDrive 버전 기록·외장 백업 확인 | DEFERRED | 사용자 환경 조사 | Manus가 접근할 수 없는 범위 |

## 6. Phase 3 구현 전 최종 확인

| 확인 | 기준 | 상태 |
|---|---|---|
| Registry Schema JSON parse | `json.loads()` PASS | 설계 파일 기준 PASS |
| Manifest Schema JSON parse | `json.loads()` PASS | 설계 파일 기준 PASS |
| OPEN-01–OPEN-10 | 모두 CLOSED | PASS |
| 남은 OPEN | O-01만 존재 | PASS (승인 대기) |
| 실제 데이터 변경 | 없음 | PASS |
| Phase 2 코드·결과 변경 | 없음 | PASS |
| Git commit/push | 없음 | PASS |

**결론:** Phase 3 기술 설계는 확정됐다. 실제 구현은 별도 승인 전까지 시작하지 않는다. 실제 Registry·RUNS_ROOT 생성은 O-01 승인 후에만 수행한다.
