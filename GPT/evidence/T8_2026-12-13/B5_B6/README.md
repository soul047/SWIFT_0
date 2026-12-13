# T14 B5/B6 격리 증거 (2026-12-13)

상태: **B5/B6 격리 Sandbox 증거. 운영 WSL 적용 아님. T8/T14 OPEN 유지.**

## 1. 범위

이 디렉터리는 `GPT/scripts/t8/t14/`의 B5(데이터 정합성·동기화 보강)와 B6(Runner 연결·crash window)를 Linux Sandbox에서 시험한 결과다. 실제 WSL ext4, 운영 Host Profile/Registry/RUNS_ROOT, 실제 SWIFT, 실제 Supabase에는 적용하지 않았다.

- Branch: `t8/phase3-safety-v2`
- B5 base HEAD: `6f444d6fdbbaa33882843c8b9a743b237e927ba7` (B4)
- B5 commit: `f3ff84073e51c22b5d9b512d7993b0602828aab1`
- B6 base HEAD: `f3ff84073e51c22b5d9b512d7993b0602828aab1` (B5)
- Kernel: `Linux 6.18.38+ aarch64 GNU/Linux`
- Python: `3.12.3`
- T14 schema runner: `jsonschema 4.26.0` (별도 venv)
- B5 scratch: `/tmp/t14-b5-fix3`
- B6 scratch: `/tmp/t14-b6-fix3`
- 기존 52 scratch: `/tmp/t14-52-b5b6`
- T8 46 scratch: `/tmp/t8-b5b6-scratch2`
- schema 11: `/tmp/T14_SCHEMA_B5B6.json` (역사 harness를 `/tmp`로 복사해 실행)
- WSL dry-run root: `/tmp/t14-wsl-dryrun-b5b6`

## 2. B5 결과: 20/20 PASS

| 시험 | 내용 | 결과 |
|---|---|---:|
| B5-01 | same remote event_id different payload | PASS |
| B5-02 | same idempotency key different event ID | PASS |
| B5-03 | same scope/sequence different event_type | PASS |
| B5-04 | local_only remote send blocked | PASS |
| B5-05 | first record prev hash mismatch | PASS |
| B5-06 | internal hash chain corruption replay blocked | PASS |
| B5-07 | normal reservation and recovery concurrent | PASS |
| B5-08 | RUN_DIR created before process start | PASS |
| B5-09 | process started but attempt record failed | PASS |
| B5-10 | interrupted and failed_before_start remote status | PASS |
| B5-11 | late old attempt event | PASS |
| B5-12 | multi-host ownership conflict | PASS |
| B5-13 | retry not before due time | PASS |
| B5-14 | response loss then duplicate | PASS |
| B5-15 | PID/start ticks unverifiable | PASS |
| B5-16 | scientific original protection | PASS |
| B5-17 | runtime validator and JSON Schema cross-check | PASS |
| B5-18 | immutable event and mutable sync state | PASS |
| B5-19 | run/attempt status vocabulary and transitions | PASS |
| B5-20 | late or duplicate attempt_started cannot overwrite current attempt | PASS |
| **합계** | | **20/20 PASS** |

B5-20은 같은 attempt의 두 번째 `attempt_started`를 로컬에서 `ATTEMPT_ALREADY_STARTED`로 거부하고, 원격에서 늦은 이전 attempt의 start가 현재 attempt를 덮지 않는지 확인한다. 추가로 running attempt에 `failed_before_start` 전이를 요청하는 잘못된 terminal event가 와도 run/attempt 상태를 바꾸지 않는지 함께 고정했다.

## 3. B6 결과: 12/12 PASS

| 시험 | 내용 | 결과 |
|---|---|---:|
| B6-01 | happy path and artifact evidence | PASS |
| B6-02 | crash after reservation before RUN_DIR | PASS |
| B6-03 | crash after RUN_DIR before manifest | PASS |
| B6-04 | crash after prepare before process | PASS |
| B6-05 | crash after process start adopts live process | PASS |
| B6-06 | crash after process start dead is interrupted | PASS |
| B6-07 | running crash before finish leaves live process | PASS |
| B6-08 | normal preparation recovery guard | PASS |
| B6-09 | abort path | PASS |
| B6-10 | existing RUN_DIR and science original protection | PASS |
| B6-11 | fake process identity mismatch without kill | PASS |
| B6-12 | crash after completion preserves artifact evidence | PASS |
| **합계** | | **12/12 PASS** |

B6-12는 artifact를 `attempt_completed`보다 먼저 기록하도록 순서를 바꾼 수정의 회귀다. 완료 event 직후 crash가 나도 artifact 증거가 남는지 확인한다. `RUN_SUMMARY.json`은 completion 전 `completion_pending`, event 후 `completed`로 원자 교체된다. 어떤 시험에서도 자동 kill/restart는 하지 않았다.

## 4. WSL dry-run 준비 결과

`tests/t14_wsl_dryrun.py`를 `/tmp/t14-wsl-dryrun-b5b6`에서 실행했다. 결과는 **PASS**이며 run/attempt 모두 `completed`다.

| 항목 | 값 |
|---|---|
| run_status | `completed` |
| attempt_status | `completed` |
| manifest_sha256 | `225011a2aae6c8a931c635e44ba2631672c05ef777fcccfc6a8d7c8f0b26e9d1` |
| sha256sums_sha256 | `5948d97d024b1ecba065c9a27404181dd7241b6b1067fdce53f90d37827ed906` |
| artifact_event_count | 4 |
| sync | 7 events, 7 synced, 0 retries, 0 dead-letter, 0 local_only |
| auto_kill | false |
| auto_restart | false |
| swift_invoked | false |
| supabase_connected | false |

이 시험은 `/tmp` 아래 새 디렉터리에서 Host Profile fixture와 fake runner만 사용했다. 실제 WSL ext4 격리 시험은 별도 승인 후 수행하며, 운영 Host Profile/Registry/RUNS_ROOT는 만들지 않는다.

## 5. 기존 회귀 결과

| 시험 | 결과 | 증거 |
|---|---:|---|
| B3 ID/Host Profile | **12/12 PASS** | `T14_52_REGRESSION_RESULTS.json` |
| B4 SQLite Registry+Outbox | **25/25 PASS** | `T14_52_REGRESSION_RESULTS.json` |
| Fault injection | **15/15 PASS** | `T14_52_REGRESSION_RESULTS.json` |
| 기존 신규 합계 | **52/52 PASS** | `T14_52_REGRESSION_RESULTS.json` |
| T8 Phase 2 | **13/13 PASS** | `T8_46_REGRESSION_RESULTS.json` |
| T8 Phase 3 | **17/17 PASS** | `T8_46_REGRESSION_RESULTS.json` |
| T8 Safety | **16/16 PASS** | `T8_46_REGRESSION_RESULTS.json` |
| T8 합계 | **46/46 PASS** | `T8_46_REGRESSION_RESULTS.json` |
| T14 schema positive | **4/4 PASS** | `T14_SCHEMA_REGRESSION_RESULTS.json` |
| T14 schema negative | **7/7 PASS** | `T14_SCHEMA_REGRESSION_RESULTS.json` |
| T14 schema 합계 | **11/11 PASS** | `T14_SCHEMA_REGRESSION_RESULTS.json` |

B5/B6 신규 시험은 기존 52/52와 분리 집계한다. T8 46/46과 T14 schema 11/11은 역사 회귀이며, B5/B6 변경이 기존 동작을 깨지 않았음을 확인하는 용도다.

## 6. 재현 명령

```bash
# B5 20
cd <repository-root>
PYTHONPATH=GPT/scripts/t8 /path/to/python-with-jsonschema \
  GPT/scripts/t8/t14/tests/run_t14_b5_tests.py \
  --scratch /tmp/t14-b5-final \
  --report /tmp/T14_B5_FINAL.json

# B6 12
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_b6_tests.py \
  --scratch /tmp/t14-b6-final \
  --report /tmp/T14_B6_FINAL.json

# 기존 B3/B4/Fault 52
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_runtime_tests.py \
  --scratch /tmp/t14-52-final \
  --report /tmp/T14_52_FINAL.json

# T8 46
python3 GPT/scripts/t8/run_tests.py \
  --scratch /tmp/t8-b5b6-scratch \
  --report-dir /tmp/t8-b5b6-reports

# WSL dry-run (temp-only)
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/t14_wsl_dryrun.py \
  --root /tmp/t14-wsl-dryrun-evidence \
  --report /tmp/T14_WSL_DRYRUN_RESULT.json

# T14 schema 11
# 역사 harness를 /tmp로 복사하고 REPO_ROOT/REPORT_PATH만 바꿔 실행한다.
# 원본 GPT/evidence/T8_2026-12-12/T14_EVENT_SCHEMA_NEGATIVE_TEST.py와
# T14_EVENT_SCHEMA_NEGATIVE_TESTS.json은 수정하지 않는다.
```

T14 schema harness의 `date: 2026-12-12`는 fixture 날짜이며 실행 날짜가 아니다. 역사 결과 JSON은 덮어쓰지 않았다.

## 7. 증거 파일

| 파일 | 내용 |
|---|---|
| `T14_B5_RESULTS.json` | B5 20개 시험의 status/details/duration |
| `T14_B6_RESULTS.json` | B6 12개 시험의 status/details/duration |
| `T14_WSL_DRYRUN_RESULT.json` | `/tmp` 전용 WSL dry-run 결과 |
| `T14_52_REGRESSION_RESULTS.json` | B3 12 + B4 25 + Fault 15 |
| `T8_46_REGRESSION_RESULTS.json` | Phase 2 13 + Phase 3 17 + Safety 16 |
| `T14_SCHEMA_REGRESSION_RESULTS.json` | positive 4 + negative 7 |
| `SOURCE_SHA256SUMS` | B5/B6 코드·시험·계약 문서의 SHA-256 |
| `SHA256SUMS` | 이 디렉터리 증거 파일 SHA-256 |
| `DIFFSTAT.txt` | B5/B6 변경 범위와 untracked 파일 줄 수 |
| `TEST_COMMANDS.txt` | 실제 실행 명령과 환경 |

## 8. 기존 증거와의 관계

- 기존 `GPT/evidence/T8_2026-12-13/README.md`, `SHA256SUMS`, `SOURCE_SHA256SUMS`, B3/B4 결과 JSON은 수정하지 않았다.
- 기존 `SHA256SUMS` 5개 파일은 현재도 5/5 OK다.
- 기존 `SOURCE_SHA256SUMS` 17개는 B4 시점의 역사 source 스냅샷이다. B5/B6에서 `events.py`, `sqlite_store.py`, `sync.py` 등이 의도적으로 바뀌었으므로 현재 source와 일치하지 않는 것이 정상이다. 역사 17/17 검증은 B4 commit `6f444d6fdbbaa33882843c8b9a743b237e927ba7`의 tree를 임시로 추출해 수행했다.
- T12 evidence git tree `6321ae90dd37788c36a402abbc1bc08586d17476`은 변경하지 않았다.
- T12/T4-1/T4-2 판정, 기존 42/42·46/46 역사 증거는 불변이다.

## 9. 안전 경계

- 실제 WSL 운영 코드, 운영 Registry/RUNS_ROOT, 실제 Host Profile 파일을 생성하지 않았다.
- 실제 SWIFT binary를 실행하지 않았다. fake process와 fault child만 사용했다.
- 실제 Supabase endpoint/key/DB에 연결하지 않았다. `FakeSupabase` in-process adapter만 사용했다.
- 기존 T4-1/T4-2 HDF5, YAML, 로그, Restart를 수정·이동·삭제하지 않았다.
- master merge, force push, T8/T14 완료 선언은 하지 않았다.
- 비밀정보/PII를 증거에 포함하지 않았다.
