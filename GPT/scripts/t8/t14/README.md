# T14 Local-First Runtime Prototype (B3/B4)

상태: **격리 Sandbox 프로토타입. 운영 적용 아님.**

이 디렉터리는 T8 Phase 3 위에 얹을 T14 로컬 제어면 후보를 검증한다. 실제 WSL 운영 코드, 운영 Registry/RUNS_ROOT, 실제 SWIFT 실행, 실제 Supabase 연결과 분리되어 있다.

## 구성

| 파일 | 책임 |
|---|---|
| `ids.py` | UUIDv7 생성·검증, `run_uid`/`attempt_uid`/`event_id`와 표시용 `display_run_id` 분리 |
| `profile.py` | Host Profile v1.0/v1.1 로더, Linux/WSL 조건 분리, 절대경로·symlink·control/RUNS_ROOT 분리 검증 |
| `events.py` | v1.0 event envelope, canonical bytes, `record_sha256`, hash chain, payload/path/SHA/range 검증 |
| `sqlite_store.py` | SQLite Registry+Outbox, 단일 transaction 예약, immutable event trigger, sync state, incident, recovery, backup/restore, JSON/JSONL export |
| `sync.py` | in-process fake Supabase adapter, 부모→자식 replay, idempotent sync, response-loss/network-failure 시험 |
| `tests/run_t14_runtime_tests.py` | B3 12 + B4 25 + Fault 15 = 52 시험 |
| `tests/fault_child.py` | SIGKILL/crash-window 시험용 자식 프로세스. SWIFT를 실행하지 않음 |

## 실행

```bash
cd <repository-root>
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_runtime_tests.py \
  --scratch /tmp/t14-runtime \
  --report GPT/evidence/T8_2026-12-13/T14_RUNTIME_RESULTS.json
```

기본 Python 3.10+에서 동작하며 `jsonschema` 패키지에 의존하지 않는다. 기존 T14 JSON Schema 시험은 `jsonschema` 4.x가 설치된 별도 Python 환경에서 실행한다.

## 안전 경계

- 실제 `RUNS_ROOT`, 운영 Registry, Host Profile 파일을 생성하지 않는다.
- 실제 SWIFT binary를 실행하지 않는다.
- 실제 Supabase endpoint/key에 연결하지 않는다.
- 기존 T4-1/T4-2 HDF5, YAML, 로그, Restart를 수정하지 않는다.
- SQLite transaction은 DB 내부 상태만 원자적이다. `RUN_DIR` 생성, manifest 기록, 프로세스 시작은 별도 상태·복구 규칙으로 다룬다.
- `fsync`/durable commit 이전 데이터 보존은 보장하지 않는다. 커밋 전 crash는 rollback되거나 보이지 않아야 한다.
- 실행 중 기록 저장 실패는 incident/diagnostics로 남기며, 자동 kill/restart를 하지 않는다.
