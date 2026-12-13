# T14 Local-First Runtime Prototype (B3-B6)

상태: **격리 Sandbox 프로토타입. 운영 적용 아님.**

이 디렉터리는 T8 Phase 3 위에 얹을 T14 로컬 제어면 후보를 검증한다. 실제 WSL 운영 코드, 운영 Registry/RUNS_ROOT, 실제 SWIFT 실행, 실제 Supabase 연결과 분리되어 있다.

## 구성

| 파일 | 책임 |
|---|---|
| `ids.py` | UUIDv7 생성·검증, `run_uid`/`attempt_uid`/`event_id`와 표시용 `display_run_id` 분리 |
| `profile.py` | Host Profile v1.0/v1.1 로더, Linux/WSL 조건 분리, 절대경로·symlink·control/RUNS_ROOT 분리 검증 |
| `events.py` | v1.0 event envelope, canonical bytes, `record_sha256`, hash chain, payload/path/SHA/range 검증, "미지정"과 "명시적 null" 구분 |
| `state.py` | run/attempt/sync 상태 집합, terminal 상태, 전이표, `validate_transition()` |
| `sqlite_store.py` | SQLite Registry+Outbox, 단일 transaction 예약, owner/lease, prepared attempt, immutable event trigger, sync state, incident, recovery, backup/restore, JSON/JSONL export |
| `sync.py` | in-process FakeSupabase, canonical/idempotency/scope/host ownership 검증, local_only 차단, 부모→자식 replay, backoff, response-loss duplicate |
| `runner.py` | B6 external-state runner fixture. durable reservation → RUN_DIR → manifest/input → prepared attempt → fake process → PID/boot/ticks → running → finish/abort → artifact. 실제 SWIFT 실행 없음 |
| `tests/run_t14_runtime_tests.py` | B3 12 + B4 25 + Fault 15 = 52 시험 |
| `tests/run_t14_b5_tests.py` | B5 20 시험. remote 충돌, local_only, chain preflight, recovery guard, late attempt/start, retry gate, schema cross-check |
| `tests/run_t14_b6_tests.py` | B6 12 시험. crash window, fake process, manifest/artifact, completion artifact durability, no auto-kill/restart |
| `tests/fault_child.py` | SIGKILL/crash-window 시험용 자식 프로세스. SWIFT를 실행하지 않음 |
| `tests/t14_wsl_dryrun.py` | `/tmp` 전용 WSL dry-run 준비 스크립트. fixture + fake runner만 실행 |

## 실행

기존 52개:

```bash
cd <repository-root>
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_runtime_tests.py \
  --scratch /tmp/t14-runtime \
  --report /tmp/T14_RUNTIME_RESULTS.json
```

B5 20개:

```bash
PYTHONPATH=GPT/scripts/t8 /home/ubuntu/T12_work/t14venv/bin/python \
  GPT/scripts/t8/t14/tests/run_t14_b5_tests.py \
  --scratch /tmp/t14-b5 \
  --report /tmp/T14_B5_RESULTS.json
```

B6 12개:

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_b6_tests.py \
  --scratch /tmp/t14-b6 \
  --report /tmp/T14_B6_RESULTS.json
```

WSL dry-run 준비:

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/t14_wsl_dryrun.py \
  --report /tmp/t14-wsl-dryrun.json
```

실제 WSL ext4 시험은 별도 승인 후에만 수행한다. 이 스크립트는 운영 profile/Registry/RUNS_ROOT를 만들지 않고 `/tmp` 아래 새 디렉터리에서만 동작한다.

기본 Python 3.10+에서 동작한다. B5의 schema cross-check는 `jsonschema` 4.x가 설치된 별도 Python 환경이 필요하다.

## 안전 경계

- 실제 `RUNS_ROOT`, 운영 Registry, Host Profile 파일을 생성하지 않는다.
- 실제 SWIFT binary를 실행하지 않는다. B6 fake process는 `time.sleep()`만 실행한다.
- 실제 Supabase endpoint/key에 연결하지 않는다.
- 기존 T4-1/T4-2 HDF5, YAML, 로그, Restart를 수정하지 않는다.
- SQLite transaction은 DB 내부 상태만 원자적이다. `RUN_DIR` 생성, manifest 기록, 프로세스 시작은 별도 상태·복구 규칙으로 다룬다.
- `fsync`/durable commit 이전 데이터 보존은 보장하지 않는다. 커밋 전 crash는 rollback되거나 보이지 않아야 한다.
- 실행 중 기록 저장 실패는 incident/diagnostics로 남기며, 자동 kill/restart를 하지 않는다.
- recovery는 live/unknown process를 kill하거나 새 process로 대체하지 않는다. live process는 evidence가 있으면 누락된 `attempt_started`를 채택하고, dead/unknown이면 봉인·격리한다.
- `local_only` event는 원격으로 보내지 않는다.
- 원격 전송 전 로컬 outbox 전체 hash chain을 검증한다. 원격 chain은 `local_only` 생략 때문에 비연속일 수 있다.
