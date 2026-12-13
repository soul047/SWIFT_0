# T14 B5/B6 격리 증거 (2026-12-13)

상태: **B5 격리 Sandbox 증거. B6 결과는 다음 commit에서 이 디렉터리에 추가된다. 운영 WSL 적용 아님. T8/T14 OPEN 유지.**

## 1. 범위

이 디렉터리는 `GPT/scripts/t8/t14/`의 B5(데이터 정합성·동기화 보강)를 Linux Sandbox에서 시험한 결과다. 실제 WSL ext4, 운영 Host Profile/Registry/RUNS_ROOT, 실제 SWIFT, 실제 Supabase에는 적용하지 않았다.

- Branch: `t8/phase3-safety-v2`
- Base HEAD: `6f444d6fdbbaa33882843c8b9a743b237e927ba7` (B4). B5/B6 commit은 이 HEAD 뒤에 별도로 생성한다.
- Kernel: `Linux 6.18.38+ aarch64 GNU/Linux`
- Python: `3.12.3`
- T14 schema runner: `jsonschema 4.26.0` (별도 venv)
- B5 test scratch: `/tmp/t14-b5-fix3`
- 기존 52 scratch: `/tmp/t14-52-b5b6`
- T8 46 scratch: `/tmp/t8-b5b6-scratch2`
- schema 11: `/tmp/T14_SCHEMA_B5B6.json` (역사 harness를 `/tmp`로 복사해 실행)

## 2. B5 결과

| 시험 | 결과 | 증거 |
|---|---:|---|
| B5-01 same remote event_id different payload | PASS | `T14_B5_RESULTS.json` |
| B5-02 same idempotency key different event ID | PASS | `T14_B5_RESULTS.json` |
| B5-03 same scope/sequence different event_type | PASS | `T14_B5_RESULTS.json` |
| B5-04 local_only remote send blocked | PASS | `T14_B5_RESULTS.json` |
| B5-05 first record prev hash mismatch | PASS | `T14_B5_RESULTS.json` |
| B5-06 internal hash chain corruption replay blocked | PASS | `T14_B5_RESULTS.json` |
| B5-07 normal reservation and recovery concurrent | PASS | `T14_B5_RESULTS.json` |
| B5-08 RUN_DIR created before process start | PASS | `T14_B5_RESULTS.json` |
| B5-09 process started but attempt record failed | PASS | `T14_B5_RESULTS.json` |
| B5-10 interrupted and failed_before_start remote status | PASS | `T14_B5_RESULTS.json` |
| B5-11 late old attempt event | PASS | `T14_B5_RESULTS.json` |
| B5-12 multi-host ownership conflict | PASS | `T14_B5_RESULTS.json` |
| B5-13 retry not before due time | PASS | `T14_B5_RESULTS.json` |
| B5-14 response loss then duplicate | PASS | `T14_B5_RESULTS.json` |
| B5-15 PID/start ticks unverifiable | PASS | `T14_B5_RESULTS.json` |
| B5-16 scientific original protection | PASS | `T14_B5_RESULTS.json` |
| B5-17 runtime validator and JSON Schema cross-check | PASS | `T14_B5_RESULTS.json` |
| B5-18 immutable event and mutable sync state | PASS | `T14_B5_RESULTS.json` |
| B5-19 run/attempt status vocabulary and transitions | PASS | `T14_B5_RESULTS.json` |
| B5-20 late or duplicate attempt_started cannot overwrite current attempt | PASS | `T14_B5_RESULTS.json` |
| **B5 합계** | **20/20 PASS** | `T14_B5_RESULTS.json` |

B5-20은 같은 attempt의 두 번째 `attempt_started`를 로컬에서 `ATTEMPT_ALREADY_STARTED`로 거부하고, 원격에서 늦은 이전 attempt의 start가 현재 attempt를 덮지 않는지 확인한다. 추가로 running attempt에 `failed_before_start` 전이를 요청하는 잘못된 terminal event가 와도 run/attempt 상태를 바꾸지 않는지 함께 고정했다.

## 3. 기존 회귀 결과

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

B5 신규 시험은 기존 52/52와 분리 집계한다. T8 46/46과 T14 schema 11/11은 역사 회귀이며, 이번 B5 변경이 기존 동작을 깨지 않았음을 확인하는 용도다.

## 4. 재현 명령

```bash
# B5 20
cd <repository-root>
PYTHONPATH=GPT/scripts/t8 /path/to/python-with-jsonschema \
  GPT/scripts/t8/t14/tests/run_t14_b5_tests.py \
  --scratch /tmp/t14-b5-final \
  --report /tmp/T14_B5_FINAL.json

# 기존 B3/B4/Fault 52
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_runtime_tests.py \
  --scratch /tmp/t14-52-final \
  --report /tmp/T14_52_FINAL.json

# T8 46
python3 GPT/scripts/t8/run_tests.py \
  --scratch /tmp/t8-b5b6-scratch \
  --report-dir /tmp/t8-b5b6-reports

# T14 schema 11
# 역사 harness를 /tmp로 복사하고 REPO_ROOT/REPORT_PATH만 바꿔 실행한다.
# 원본 GPT/evidence/T8_2026-12-12/T14_EVENT_SCHEMA_NEGATIVE_TEST.py와
# T14_EVENT_SCHEMA_NEGATIVE_TESTS.json은 수정하지 않는다.
```

T14 schema harness의 `date: 2026-12-12`는 fixture 날짜이며 실행 날짜가 아니다. 역사 결과 JSON은 덮어쓰지 않았다.

## 5. 증거 파일

| 파일 | 내용 |
|---|---|
| `T14_B5_RESULTS.json` | B5 20개 시험의 status/details/duration |
| `T14_52_REGRESSION_RESULTS.json` | B3 12 + B4 25 + Fault 15 |
| `T8_46_REGRESSION_RESULTS.json` | Phase 2 13 + Phase 3 17 + Safety 16 |
| `T14_SCHEMA_REGRESSION_RESULTS.json` | positive 4 + negative 7 |
| `SOURCE_SHA256SUMS` | 이번 B5 코드·시험·계약 문서의 SHA-256 |
| `SHA256SUMS` | 이 디렉터리의 B5 증거 파일 SHA-256 |
| `DIFFSTAT.txt` | B5 변경 범위와 untracked 파일 줄 수 |
| `TEST_COMMANDS.txt` | 실제 실행 명령과 환경 |

B6 결과(`T14_B6_RESULTS.json`, `T14_WSL_DRYRUN_RESULT.json`)는 B6 commit에서 추가하고, 이 README와 `SHA256SUMS`/`SOURCE_SHA256SUMS`를 그때 갱신한다.

## 6. 기존 증거와의 관계

- 기존 `GPT/evidence/T8_2026-12-13/README.md`, `SHA256SUMS`, `SOURCE_SHA256SUMS`, B3/B4 결과 JSON은 수정하지 않았다.
- 기존 `SHA256SUMS` 5개 파일은 현재도 5/5 OK다.
- 기존 `SOURCE_SHA256SUMS` 17개는 B3 시점의 역사 source 스냅샷이다. B4/B5에서 `events.py`, `sqlite_store.py`, `sync.py`가 의도적으로 바뀌었으므로 현재 source와 일치하지 않는 것이 정상이다. 역사 17/17 검증은 B3 commit `5bd2ff29d619d103413db028fc9f3afe6738eb24`의 tree를 임시로 추출해 수행한다.
- T12 evidence git tree `6321ae90dd37788c36a402abbc1bc08586d17476`은 변경하지 않았다.
- T12/T4-1/T4-2 판정, 기존 42/42·46/46 역사 증거는 불변이다.

## 7. 안전 경계

- 실제 WSL 운영 코드, 운영 Registry/RUNS_ROOT, 실제 Host Profile 파일을 생성하지 않았다.
- 실제 SWIFT binary를 실행하지 않았다. fake process와 fault child만 사용했다.
- 실제 Supabase endpoint/key/DB에 연결하지 않았다. `FakeSupabase` in-process adapter만 사용했다.
- 기존 T4-1/T4-2 HDF5, YAML, 로그, Restart를 수정·이동·삭제하지 않았다.
- master merge, force push, T8/T14 완료 선언은 하지 않았다.
- 비밀정보/PII를 증거에 포함하지 않았다.
