# T8/T14 B3/B4 격리 런타임 증거 (2026-12-13)

상태: **격리 Sandbox 프로토타입 증거. 운영 WSL 적용 아님. T8/T14 OPEN 유지.**

## 1. 범위

이 증거는 `GPT/scripts/t8/t14/`의 B3(ID/Host Profile)와 B4(SQLite Registry+Outbox) 프로토타입을 Linux Sandbox에서 시험한 결과다. 실제 WSL ext4, 운영 Registry/RUNS_ROOT, 실제 Host Profile, 실제 SWIFT, 실제 Supabase에는 적용하지 않았다.

- Branch: `t8/phase3-safety-v2`
- Test-time HEAD: `5bd2ff29d619d103413db028fc9f3afe6738eb24` (B3 commit; B4 evidence commit is next)
- Kernel: `Linux 6.18.38+ aarch64 GNU/Linux`
- Python: `3.12.3`
- T14 schema runner: `jsonschema 4.26.0` (별도 venv)

## 2. 결과

| 시험 | 결과 | 증거 |
|---|---:|---|
| B3 ID/Host Profile | **12/12 PASS** | `T14_RUNTIME_RESULTS.json` |
| B4 SQLite Registry+Outbox | **25/25 PASS** | `T14_RUNTIME_RESULTS.json` |
| Fault injection | **15/15 PASS** | `T14_RUNTIME_RESULTS.json` |
| 신규 합계 | **52/52 PASS** | `T14_RUNTIME_RESULTS.json` |
| T8 Phase 2 | **13/13 PASS** | `T8_REGRESSION_RESULTS.json` |
| T8 Phase 3 | **17/17 PASS** | `T8_REGRESSION_RESULTS.json` |
| T8 Safety | **16/16 PASS** | `T8_REGRESSION_RESULTS.json` |
| T8 합계 | **46/46 PASS** | `T8_REGRESSION_RESULTS.json` |
| T14 schema positive | **4/4 PASS** | `T14_SCHEMA_REGRESSION_RESULTS.json` |
| T14 schema negative | **7/7 PASS** | `T14_SCHEMA_REGRESSION_RESULTS.json` |
| T14 schema 합계 | **11/11 PASS** | `T14_SCHEMA_REGRESSION_RESULTS.json` |

판정: **B3/B4 prototype PASS (sandbox only) / operational adoption DEFERRED.** SQLite는 단일 Registry+Outbox 후보로 기술 검증됐지만, 실제 WSL·운영 경로·실제 Supabase 검증 전에는 운영 전환이 아니다.

## 3. 재현 명령

```bash
# 신규 B3/B4/Fault 52
cd <repository-root>
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_runtime_tests.py \
  --scratch /tmp/t14-runtime \
  --report /tmp/T14_RUNTIME_RESULTS.json

# 기존 T8 46
python3 GPT/scripts/t8/run_tests.py \
  --scratch /tmp/t8-runtime \
  --report-dir /tmp/t8-reports

# 기존 T14 schema 11 (jsonschema 4.x가 설치된 Python)
python3 GPT/evidence/T8_2026-12-12/T14_EVENT_SCHEMA_NEGATIVE_TEST.py
```

T14 schema harness는 원래 `GPT/evidence/T8_2026-12-12/T14_EVENT_SCHEMA_NEGATIVE_TESTS.json`에 결과를 쓰도록 작성돼 있다. 이번 재실행은 그 역사 파일을 덮어쓰지 않기 위해 동일 코드를 `/tmp`로 복사하고 출력 경로만 `/tmp`로 바꿔 실행했다. 따라서 `T14_SCHEMA_REGRESSION_RESULTS.json`의 `date: 2026-12-12`는 schema fixture 날짜이며, 실행 날짜 표시가 아니다. 역사 파일의 bytes/SHA는 변경하지 않았다.

## 4. 증거 파일

| 파일 | 내용 |
|---|---|
| `T14_RUNTIME_RESULTS.json` | B3 12 + B4 25 + Fault 15, 각 시험의 status/details/duration |
| `T8_REGRESSION_RESULTS.json` | Phase 2 13 + Phase 3 17 + Safety 16, source SHA-256 포함 |
| `T14_SCHEMA_REGRESSION_RESULTS.json` | positive 4 + negative 7, schema/sample SHA-256 포함 |
| `SOURCE_SHA256SUMS` | B3/B4 코드·schema·문서의 SHA-256 |
| `SHA256SUMS` | 이 디렉터리 증거 파일의 SHA-256 |

## 5. 안전 경계

- 실제 WSL 운영 코드, 운영 Registry/RUNS_ROOT, 실제 Host Profile 파일을 생성하지 않았다.
- 실제 SWIFT binary를 실행하지 않았다. fault child와 fake runner만 사용했다.
- 실제 Supabase endpoint/key/DB에 연결하지 않았다. `FakeSupabase` in-process adapter만 사용했다.
- 기존 T4-1/T4-2 HDF5, YAML, 로그, Restart를 수정·이동·삭제하지 않았다.
- 기존 `GPT/evidence/T8_2026-12-12/` 역사 증거를 수정하지 않았다.
- T12 evidence, T4 판정, 기존 42/42·46/46 역사 증거는 불변이다.
- master merge, force push, T8/T14 완료 선언은 하지 않았다.

## 6. 남은 한계

1. 실제 WSL ext4 multi-process stress는 수행하지 않았다. Sandbox 4-writer 시험만 통과했다.
2. 실제 Host Profile 파일과 운영 RUNS_ROOT를 만들지 않았다. loader는 fixture 시험만 통과했다.
3. 실제 SWIFT binary를 실행하지 않았다. `start_attempt()`는 reservation commit만 확인하고 RUN_DIR 존재·manifest 기록은 호출자 책임으로 둔다.
4. 실제 Supabase schema/RPC/RLS/unique constraint와 연결하지 않았다. fake adapter만 사용했다.
5. JSON Registry → SQLite 운영 cutover/rollback 절차는 아직 설계·시험하지 않았다.
6. SQLite encryption, backup rotation, WAL checkpoint 정책은 구현하지 않았다.

상세 설계·판정은 `GPT/docs/T14_RUNTIME_PROTOTYPE_DESIGN.md`, `GPT/docs/T14_OUTBOX_STORAGE_DECISION.md` 9절, `GPT/scripts/t8/t14/README.md`에 있다.
