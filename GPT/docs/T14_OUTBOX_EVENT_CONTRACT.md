# T14 Durable Local Outbox 이벤트 계약

작성: 2026-12-12 (KST)  
상태: **설계 계약. 구현·Supabase 적용 아님.**  
관련: T8, T14, `T8_MULTI_PC_CONTRACT.md`, `T14_LOCAL_FIRST_IMPLEMENTATION_PLAN.md`, `T14_OUTBOX_STORAGE_DECISION.md`, `T14_SUPABASE_INTERFACE_CONTRACT.md`, `GPT/scripts/t8/schemas/T14_OUTBOX_EVENT_SCHEMA.json`

## 1. 결론

로컬 outbox는 **append-only JSONL event log**다. 각 이벤트 줄은 불변이며, `synced_utc`·`retry_count` 같은 동기화 상태를 이벤트 줄 안에 덮어쓰지 않는다. 동기화 상태는 별도 `sync_state.json`에 원자적으로 기록한다. 이 분리가 T14의 핵심이다.

실행 기록의 source of truth는 로컬 Registry, manifest, outbox다. Supabase는 중앙 장부이며, DB 장애가 로컬 실행 기록을 잃게 해서는 안 된다. 전달 보장은 **at-least-once local append + idempotent remote ingest RPC**로 구현하고, “정확히 한 번”이라고 주장하지 않는다. PC는 table에 직접 upsert하지 않는다.

이 문서는 계약이며 코드가 아니다. 실제 outbox 디렉터리 생성, Registry 변경, Supabase 연결, SWIFT 실행은 별도 승인 전 수행하지 않는다.

## 2. 저장 위치와 파일 역할

Host Profile의 `wsl.outbox_path`를 기준으로 다음 구조를 제안한다.

```text
<outbox_root>/
  events.jsonl                 # append-only, immutable event lines
  events.jsonl.lock            # append/recovery exclusive lock
  state/
    sync_state.json            # mutable sync ledger, atomic replace
    sync_state.json.lock       # sync worker lock
    dead_letter.jsonl          # permanent failures, append-only
    sync_report.json           # last sync summary, atomic replace
  quarantine/
    events.jsonl.<utc>.partial # crash tail, never deleted automatically
    OUTBOX_CORRUPT_<utc>.json  # emergency record when append is impossible
```

`events.jsonl`은 과학 산출물 디렉터리나 `RUNS_ROOT` 내부에 두지 않는다. `RUN_DIR`은 증거이고, outbox는 제어 메타데이터다. 두 영역을 같은 디렉터리에 섞지 않는다.

## 3. Event envelope

정본 schema는 `GPT/scripts/t8/schemas/T14_OUTBOX_EVENT_SCHEMA.json`이다. 모든 이벤트는 다음 필드를 가진다.

| 필드 | 형식 | 필수 | 의미 |
|---|---|---:|---|
| `schema_version` | `"1.0"` | 예 | envelope 버전 |
| `event_id` | UUIDv7 | 예 | 전역 이벤트 ID |
| `idempotency_key` | 문자열 | 예 | 원격 중복 방지 키 |
| `event_type` | enum | 예 | 아래 17종 |
| `event_sequence` | 정수 ≥1 | 예 | `(run_uid, attempt_uid or none)` 범위의 단조 증가 순번 |
| `occurred_utc` | RFC 3339 UTC | 예 | 발생 호스트 시각. 순서 판정에 쓰지 않음 |
| `recorded_utc` | RFC 3339 UTC | 예 | 로컬 append 완료 시각 |
| `host_id` | `host-...` | 예 | Host Profile의 영구 ID |
| `run_uid` | UUIDv7 | 예 | 전역 실행 ID |
| `attempt_uid` | UUIDv7 또는 null | 예 | 시도 ID. run-level 이벤트는 null |
| `display_run_id` | 문자열 | 예 | 사람이 읽는 표시명. 유일성 키 아님 |
| `producer` | object | 예 | `component`, `version`, 선택 `instance_id` |
| `sync_scope` | `remote`/`local_only` | 예 | 원격 전송 여부 |
| `payload` | object | 예 | 이벤트별 필드 |
| `prev_record_sha256` | 64 hex 또는 null | 예 | 직전 완전 레코드 해시. 첫 줄은 null |
| `record_sha256` | 64 hex | 예 | 이 레코드의 정규화 해시 |

### 3.1 정규화와 `record_sha256`

다음 Python 표현과 동일하게 계산한다.

```python
canonical = json.dumps(
    {k: v for k, v in event.items() if k != "record_sha256"},
    ensure_ascii=False,
    sort_keys=True,
    separators=(",", ":"),
).encode("utf-8")
record_sha256 = hashlib.sha256(canonical).hexdigest()
```

`prev_record_sha256`은 체인 무결성용이다. 첫 이벤트는 `null`, 이후 이벤트는 직전 완전 레코드의 `record_sha256`이다. 체인이 맞지 않으면 outbox를 자동 수정하지 않고 `OUTBOX_CHAIN_MISMATCH`로 중단한다.

JSON Schema는 `record_sha256`이 64자리 hex인지까지만 검사하며, 정규화 재계산 값과 일치하는지는 강제하지 못한다. append·read·replay 계층은 매 레코드의 canonical hash를 다시 계산해 불일치를 `T14_RECORD_SHA256_MISMATCH`로 거부해야 한다. 손상된 레코드를 제자리에서 고치거나 hash를 backfill하지 않는다.

### 3.2 `idempotency_key`

형식은 다음과 같다.

```text
v1:<run_uid>:<attempt_uid|none>:<event_type>:<event_sequence:06d>
```

예:

```text
v1:018f4c8e-7b2a-7c31-9e44-2b6f5d1a9c30:none:run_reserved:000001
v1:018f4c8e-7b2a-7c31-9e44-2b6f5d1a9c30:018f4d01-6c11-7a22-8f33-1a2b3c4d5e6f:attempt_started:000001
```

`event_sequence`는 전역 순번이 아니다. 같은 run의 run-level 이벤트와 attempt-level 이벤트는 각자의 범위에서 1부터 증가한다. `idempotency_key`는 `run_uid`·`attempt_uid`·`event_type`·`event_sequence`를 모두 포함하므로 두 범위가 충돌하지 않는다.

JSON Schema의 `idempotency_key` 검사는 형식 pattern까지만 강제한다. `run_uid`·`attempt_uid`·`event_type`·`event_sequence`로부터 기대 키를 재구성해 정확히 같지 않으면 `T14_IDEMPOTENCY_MISMATCH`로 거부하는 것은 T14-P2 런타임의 책임이다. 이 교차 필드 동등성은 표준 JSON Schema만으로 강제할 수 없다.

시험 증거는 `GPT/evidence/T8_2026-12-12/T14_EVENT_SCHEMA_NEGATIVE_TESTS.json`에 있다. 기존 sample 4/4 통과, ULID·UUIDv4·잘못된 key pattern·record hash 변조는 schema 계층에서 거부, 형식은 맞지만 의미가 어긋난 idempotency key는 런타임 의미 검사에서 거부하는 7/7 시험을 기록했다. 중복 `event_id`에 다른 payload가 오면 `OUTBOX_EVENT_ID_CONFLICT`로 격리하는 정책은 유지하되, 실제 append 구현은 아직 T14-P2 범위다.

### 3.3 ID 통일과 legacy 기록

`event_id`, `run_uid`, `attempt_uid`는 모두 **UUIDv7**로 통일한다. ULID와 UUIDv4 이하 버전은 v1.0 envelope에서 거부한다. UUIDv7은 시간순으로 정렬되는 128-bit 식별자이므로, 중앙 조정자 없이 생성해도 전역 충돌 확률이 무시할 수 있고 이벤트 정렬에도 유리하다.

`display_run_id`는 사람이 읽는 표시명이며 전역 유일성 키가 아니다. 같은 `display_run_id`가 두 PC에서 만들어져도 `run_uid`가 다르면 별도 실행이다. 로컬 RUN_DIR 이름은 `display_run_id`를 쓸 수 있지만, Registry·outbox·Supabase의 실행 키는 `run_uid`다.

기존 ULID 기반 초안이나 `run_id`만 있는 기록은 **읽기 전용 legacy**로 취급한다. 자동으로 UUIDv7을 발급해 덮어쓰거나, 기존 payload를 변환하거나, 기존 `record_sha256`을 다시 계산하지 않는다. legacy 기록을 v1.0 로그에 섞어야 하면 별도 `legacy=true` 격리 영역에 원문 그대로 보존하고, 새 실행부터 UUIDv7을 사용한다. 이 원칙은 “기존 실행 UID 자동 변경 금지, 기존 기록 덮어쓰기 금지”를 코드 수준에서 강제하기 위한 것이다.

## 4. 이벤트 종류와 payload

`payload`의 필수 필드는 schema의 `allOf` 조건으로 검증한다. 아래 표의 “원격”은 `sync_scope=remote` 권장 여부다.

| event_type | 원격 | payload 핵심 필드 | 의미 |
|---|---:|---|---|
| `run_reserved` | 예 | `stage`, `body`, `run_dir_relpath` | RUN_DIR 생성 전 예약 완료 |
| `attempt_started` | 예 | `attempt_no`, `pid`, `boot_id`, `process_start_ticks`, `command_sha256` | SWIFT 프로세스 시작 |
| `attempt_heartbeat` | 예 | `heartbeat_seq`, `elapsed_seconds` | 장기 실행 생존 신호 |
| `attempt_completed` | 예 | `exit_code`, `duration_seconds`, `snapshot_count`, `manifest_sha256`, `sha256sums_sha256` | 정상 종료 |
| `attempt_failed` | 예 | `exit_code`, `failure_code`, `failure_message`, `duration_seconds`, `evidence_relpath` | 비정상 종료 |
| `attempt_aborted` | 예 | `reason_code`, `signal`, `requested_by`, `duration_seconds` | 사용자·정책 중단 |
| `incident_opened` | 예 | `incident_id`, `severity`, `code`, `message`, `evidence_relpath` | 장애·정합성 사건 |
| `incident_closed` | 예 | `incident_id`, `resolution` | 사건 종료 |
| `artifact_recorded` | 예 | `artifact_id`, `kind`, `relative_path`, `sha256`, `size_bytes`, `storage_tier` | 산출물 메타데이터 |
| `render_job_queued` | 예 | `render_job_id`, `backend`, `gpu_device`, `input_run_uid` | 렌더 큐 등록 |
| `render_job_completed` | 예 | `render_job_id`, `output_relpath`, `sha256`, `size_bytes`, `duration_seconds` | 렌더 완료 |
| `render_job_failed` | 예 | `render_job_id`, `failure_code`, `message`, `evidence_relpath` | 렌더 실패 |
| `sync_conflict` | 예 | `conflict_type`, `remote_value`, `local_value`, `resolution` | 원격 충돌 |
| `registry_recovered` | 예 | `recovered_from`, `revision`, `details` | Registry 복구 |
| `outbox_recovered` | 아니오 | `valid_event_count`, `partial_tail_bytes`, `quarantine_relpath`, `rebuilt_index_sha256` | 로컬 outbox 복구 |
| `scientific_original_verified` | 예 | `original_relpath`, `sha256`, `file_count`, `verified_utc`, `read_only` | 기존 원본 읽기 전용 검증 |
| `path_guard_rejected` | 예 | `requested_path`, `reason_code`, `resolved_path` | 경로 보호 거부 |

`storage_tier`는 `wsl`, `windows`, `render`, `archive` 중 하나다. `severity`는 `info`, `warning`, `error`, `critical` 중 하나다. `artifact_recorded`의 `relative_path`는 절대경로가 아니라 Host Profile 기준 상대경로다.

## 5. Append 알고리즘

### 5.1 정상 append

1. `events.jsonl.lock`에 `fcntl.flock(LOCK_EX)`를 건다. 대기 상한을 두고, 초과 시 `OUTBOX_LOCK_TIMEOUT`.
2. 마지막 완전 레코드의 `record_sha256`을 읽는다. 구현은 tail cache를 써도 되지만, 시작 시 전체 체인을 검증해야 한다.
3. `prev_record_sha256`을 채우고 `record_sha256`을 계산한다.
4. `os.open(events.jsonl, O_APPEND|O_CREAT|O_WRONLY, 0o600)`로 연다.
5. UTF-8 JSON 한 줄 + `\n`을 `os.write`로 끝까지 쓴다. 부분 write는 반복한다.
6. `os.fsync(fd)` 후 close. lock을 해제한다.
7. `sync_state.json`에 이벤트를 `pending`으로 등록한다. 여기서 실패해도 이벤트는 이미 로그에 있으므로 재시작 시 rebuild한다.

한 줄 최대 크기는 64 KiB로 제한한다. 초과 payload는 이벤트를 자르지 않고 `OUTBOX_EVENT_TOO_LARGE`로 거부하며, 호출자가 작은 evidence 참조로 바꿔야 한다.

### 5.2 중복과 재시도

같은 `event_id`가 이미 로그에 있으면 다시 append하지 않는다. 기존 레코드와 새 레코드가 정규화 기준으로 완전히 같으면 정상 중복으로 처리하고 기존 이벤트를 반환한다. `event_id`는 같지만 payload·`event_type`·`run_uid` 등이 다르면 **덮어쓰지 않고** `OUTBOX_EVENT_ID_CONFLICT`로 격리하며, 원본 줄과 새 요청을 증거로 보존하고 `incident_opened`를 남긴다.

같은 `idempotency_key`가 이미 있으면 `OUTBOX_DUPLICATE_IDEMPOTENCY`로 거부하고 기존 이벤트를 반환한다. 내용이 같으면 정상 중복, 다르면 `IDEMPOTENCY_CONFLICT` incident를 연다. 어떤 경우에도 기존 이벤트 줄을 제자리에서 수정하거나 삭제하지 않는다.

### 5.3 프로세스 중단

append 도중 SIGKILL·전원 손실이 나면 마지막 줄이 `\n` 없이 끝나거나 JSON이 깨질 수 있다. 이 경우 이전 완전 레코드는 보존한다. 복구는 6절을 따른다.

## 6. 재시작·복구 절차

복구는 sync worker보다 먼저, 단일 프로세스로 실행한다.

1. `events.jsonl.lock`을 잡는다.
2. 파일 전체를 바이트로 읽어 `\n` 기준으로 나눈다.
3. 마지막 조각이 비어 있지 않고 `\n`으로 끝나지 않으면 **partial tail**로 판정한다.
4. partial tail이 있으면 원본 전체를 `quarantine/events.jsonl.<utc>.partial`로 복사하고 `fsync`한다. 원본은 삭제하지 않는다.
5. 완전한 prefix만 새 temp 파일에 쓰고 `fsync`한 뒤 `os.replace`로 `events.jsonl`을 교체한다. 디렉터리도 `fsync`한다.
6. 완전한 각 줄의 JSON parse, `record_sha256`, `prev_record_sha256` 체인을 검증한다.
7. 내부 줄이 깨졌거나 체인이 맞지 않으면 자동 절단하지 않는다. `state/OUTBOX_CORRUPT_<utc>.json`을 원자적으로 쓰고 `OUTBOX_CORRUPT`로 중단한다.
8. `sync_state.json`을 읽고, 로그에 있지만 state에 없는 이벤트를 `pending`으로 추가한다. state에 있지만 로그에 없는 이벤트는 `STATE_ORPHAN`으로 표시하고 자동 삭제하지 않는다.
9. `outbox_recovered` 이벤트를 `sync_scope=local_only`로 append한다. 여기서도 append가 실패하면 `OUTBOX_RECOVERY_APPEND_FAILED`로 중단한다.
10. `state/sync_report.json`에 복구 요약을 원자적으로 쓴다.

복구는 과학 산출물을 수정하지 않는다. outbox quarantine은 메타데이터 격리이며, HDF5·Restart·YAML·로그를 이동·삭제하지 않는다.

## 7. `sync_state.json`

`sync_state.json`은 mutable이지만 원자적으로 교체한다. 임시 파일에 쓰고 `fsync`, `os.replace`, 디렉터리 `fsync` 순서다.

```json
{
  "schema_version": "1.0",
  "updated_utc": "2026-12-12T13:00:00Z",
  "outbox_file": "events.jsonl",
  "events": {
    "018f4c8e-7b2a-7c31-9e44-2b6f5d1a9c30": {
      "idempotency_key": "v1:...:run_reserved:000001",
      "status": "synced",
      "attempts": 1,
      "last_attempt_utc": "2026-12-12T13:00:00Z",
      "next_retry_utc": null,
      "synced_utc": "2026-12-12T13:00:01Z",
      "remote_table": "run_events",
      "remote_id": "018f4c8e-7b2a-7c31-9e44-2b6f5d1a9c30",
      "last_error_code": null,
      "last_error_message": null
    }
  }
}
```

`status`는 `pending`, `retry`, `synced`, `dead_letter`, `local_only` 중 하나다. `synced_utc`는 이벤트 줄에 쓰지 않는다. state가 손실되면 로그와 원격 조회로 재구성한다.

`local_only`는 원격 전송 대상이 아니다. `outbox_recovered`처럼 로컬 복구 증거로만 남기는 이벤트는 처음부터 `local_only`로 등록하고, pending/retry/dead-letter 집계와 분리한다. 원격 adapter가 `local_only`를 받으면 `REMOTE_LOCAL_ONLY_REJECTED`로 거부해야 하며, 로컬 sync worker는 후보 선택 단계에서 제외한다.

## 8. Replay와 원격 동기화 순서

Replay는 다음 순서를 지킨다.

1. `hosts` (host 요약)
2. `runs` (`run_reserved`)
3. `run_attempts` (`attempt_started`)
4. `run_events` (나머지 이벤트)
5. `artifacts`, `incidents`, `render_jobs` (참조 대상이 존재한 뒤)

같은 `run_uid` 안에서는 `event_sequence` 오름차순으로 보낸다. 다른 run끼리는 병렬화할 수 있지만, 한 run의 부모 row가 자식보다 먼저 가야 한다. `sync_conflict`와 `outbox_recovered`는 원격 테이블 매핑이 다르므로 9절의 매핑을 따른다.

원격 전송 전에 **로컬 outbox 전체의 `record_sha256`/`prev_record_sha256` chain을 먼저 검증**한다. 첫 레코드는 `prev_record_sha256=null`이어야 하며, 내부 줄이 깨졌거나 chain이 맞지 않으면 한 건도 보내지 않고 `OUTBOX_CHAIN_MISMATCH`/`T14_RECORD_SHA256_MISMATCH`로 중단한다.

`local_only` 이벤트를 생략하거나 여러 host가 하나의 중앙 장부에 기록하면, 원격에 도착한 이벤트의 `prev_record_sha256`은 직전 원격 레코드와 연속하지 않을 수 있다. 이것은 정상이다. **연속성 계약은 로컬 outbox chain에만 적용하고, 원격 `run_events`는 `event_sequence`와 idempotency로 판정한다.** 원격에서 hash chain을 강제하지 않는다.

원격 전송 전에 `idempotency_key`를 batch로 조회해 이미 존재하는 이벤트를 `synced`로 표시할 수 있다. 조회 실패는 전송 실패로 간주하지 않고 `REMOTE_UNAVAILABLE`로 재시도한다.

## 9. 원격 테이블 매핑

| event_type | 원격 테이블 | 비고 |
|---|---|---|
| `run_reserved` | `runs` + `run_events` | RPC transaction 안에서 run projection 후 event insert |
| `attempt_started` | `run_attempts` + `run_events` | RPC transaction 안에서 attempt projection 후 event insert |
| `attempt_completed` | `run_attempts` update + `run_events` | status/exit_code 반영 |
| `attempt_failed` | `run_attempts` update + `run_events` | failure_code 반영 |
| `attempt_aborted` | `run_attempts` update + `run_events` | aborted 반영 |
| `incident_opened` | `incidents` + `run_events` | incident row 생성 |
| `incident_closed` | `incidents` update + `run_events` | closed_utc 반영 |
| `artifact_recorded` | `artifacts` + `run_events` | path는 상대경로 |
| `render_job_*` | `render_jobs` + `run_events` | 상태 전이 |
| `sync_conflict` | `incidents` + `run_events` | 수동 검토 대상 |
| `registry_recovered` | `run_events` | local 복구 증거 |
| `outbox_recovered` | 없음 | `local_only` |
| `scientific_original_verified` | `artifacts`? + `run_events` | T14에서 테이블 확정 필요 |
| `path_guard_rejected` | `incidents` + `run_events` | 보호 거부 증거 |

`scientific_original_verified`의 원격 저장 위치는 T14 Supabase 담당과 확정한다. 그 전까지는 `run_events`에만 적재하고 `artifacts`에 억지로 넣지 않는다.

## 10. 오류 코드와 처리

| 코드 | 성격 | 로컬 처리 | 원격/재시도 |
|---|---|---|---|
| `OUTBOX_APPEND_FAILED` | 치명 | 실행 전이면 시작 거부, 실행 중이면 중단 | 재시도 없음, incident |
| `OUTBOX_FSYNC_FAILED` | 치명 | append 성공으로 간주하지 않음 | 재시도 없음 |
| `OUTBOX_LOCK_TIMEOUT` | 일시 | 상위 호출에 실패 반환 | 짧은 backoff 후 1회 재시도 |
| `OUTBOX_EVENT_TOO_LARGE` | 영구 | 이벤트 거부 | 재시도 없음 |
| `OUTBOX_DUPLICATE_EVENT_ID` | 정상 중복 | 기존 이벤트 반환 | 없음 |
| `OUTBOX_DUPLICATE_IDEMPOTENCY` | 정상 중복 | 기존 이벤트 반환 | 없음 |
| `IDEMPOTENCY_CONFLICT` | 영구 | `incident_opened` | 수동 검토 |
| `OUTBOX_PARTIAL_TAIL` | 복구 가능 | quarantine 후 prefix 복구 | 없음 |
| `OUTBOX_CORRUPT` | 영구 | 자동 절단 금지, 수동 복구 | sync 중단 |
| `OUTBOX_CHAIN_MISMATCH` | 영구 | 자동 절단 금지, 수동 복구 | sync 중단 |
| `STATE_ORPHAN` | 조사 | state 항목 격리 | 자동 삭제 금지 |
| `REMOTE_UNAVAILABLE` | 일시 | pending 유지 | 지수 backoff |
| `REMOTE_AUTH_FAILED` | 영구 | dead_letter | key 교체 전 재시도 중단 |
| `REMOTE_SCHEMA_MISMATCH` | 영구 | dead_letter | schema 합의 전 중단 |
| `REMOTE_CONFLICT` | 조사 | `sync_conflict` | 수동 검토 |
| `REMOTE_LOCAL_ONLY_REJECTED` | 영구 | 로컬 `local_only` 유지 | 원격 전송 금지 |
| `EVENT_SEQUENCE_CONFLICT` | 영구 | `sync_conflict` | 기존 원격 row 덮어쓰기 금지 |
| `HOST_OWNERSHIP_CONFLICT` | 영구 | `sync_conflict` | 다른 host 소유 run/attempt 덮어쓰기 금지 |
| `SYNC_RETRY_EXHAUSTED` | 영구 | dead_letter, 원본 유지 | 알림 |
| `REGISTRY_LOCK_TIMEOUT` | 일시 | 실행 거부 | backoff |
| `RUN_INTERRUPTED` | 복구 | `attempt_failed`/incident | 자동 재개 금지 |
| `STALE_LOCK` | 복구 | 이전 lock을 증거로 보존 | 자동 kill 금지 |
| `PATH_GUARD_REJECT` | 영구 | 실행 거부 | 없음 |
| `SCIENTIFIC_ORIGINAL_PROTECTED` | 정상 | 읽기 전용 검증 | 없음 |

“영구”는 재시도로 해결되지 않는다는 뜻이지, 데이터를 삭제해도 된다는 뜻이 아니다. 원본 이벤트와 증거는 항상 보존한다.

## 11. Backoff와 dead-letter

- 기본 backoff: 5초, 15초, 1분, 5분, 15분, 1시간, 최대 6시간.
- jitter를 넣어 여러 PC가 동시에 몰리지 않게 한다.
- `retry_count`는 `sync_state.json`에만 기록한다.
- 최대 시도(기본 12회) 후 `dead_letter.jsonl`에 요약을 append하되, `events.jsonl` 원본은 삭제하지 않는다.
- `REMOTE_AUTH_FAILED`, `REMOTE_SCHEMA_MISMATCH`는 즉시 dead-letter로 보내고 운영자 알림을 발생시킨다.
- dead-letter에서 복구할 때는 새 event를 만들지 않고 기존 `idempotency_key`로 재시도한다.
- `next_retry_utc` 이전에는 같은 event를 재전송하지 않는다. SQLite prototype의 기본값은 `retry_backoff_seconds=()`(즉시 재시도, 기존 B4 호환)이며, B5 회귀는 `(5, 15, ...)` schedule을 명시해 due-time gate를 시험한다. 운영 기본값은 위 5초 시작 schedule을 사용한다.

## 12. 수용 기준

- `A-O1`: 정상 append 후 `fsync` 전후 모두에서 이벤트가 원격 없이 로컬에 남는다.
- `A-O2`: append 중 SIGKILL 후 재시작하면 완전한 이벤트는 전부 남고, partial tail은 quarantine에 보존된다.
- `A-O3`: 같은 이벤트를 두 번 replay해도 원격 `run_events` row가 1개다.
- `A-O4`: DB unavailable 상태에서 실행을 완료해도 로컬 outbox와 Registry가 남는다.
- `A-O5`: 내부 줄 손상 시 자동 절단하지 않고 `OUTBOX_CORRUPT`로 중단한다.
- `A-O6`: `record_sha256`과 `prev_record_sha256` 체인이 검증된다.
- `A-O7`: `sync_state.json` 손실 후 로그와 원격 조회로 pending을 재구성한다.
- `A-O8`: outbox와 Registry가 `RUNS_ROOT` 밖에 있고, 기존 RUN_DIR을 수정하지 않는다.
- `A-O9`: 64 KiB 초과 이벤트는 거부되고 작은 evidence 참조로 대체된다.
- `A-O10`: schema validation을 통과한다.

## 13. 금지

- 이벤트 줄을 제자리에서 수정해 `synced_utc`를 넣지 않는다.
- outbox 파일을 `RUNS_ROOT`나 과학 원본 디렉터리에 만들지 않는다.
- partial tail을 증거 없이 삭제하지 않는다.
- 내부 손상 줄을 자동으로 잘라내지 않는다.
- Supabase 장애를 이유로 로컬 실행 기록을 지우지 않는다.
- 실제 SWIFT 실행, 실제 Supabase 연결, 실제 WSL 적용은 별도 승인 전 하지 않는다.

## 14. 저장 방식 결정과의 관계

이 계약의 v1.0 저장 형식은 **append-only JSONL + 별도 `sync_state.json`**이다. SQLite 기반 outbox는 더 강한 transaction·crash recovery·동시성을 제공할 수 있지만, 기존 JSON Registry와의 원자성 경계를 아직 확정하지 않았으므로 v1.0 계약을 SQLite로 바꾸지 않는다. 비교와 권고는 `GPT/docs/T14_OUTBOX_STORAGE_DECISION.md`에 기록하며, SQLite 전환은 별도 승인과 Registry 통합 설계 후에만 검토한다.

## 15. 2026-12-13 SQLite prototype compatibility note

`GPT/scripts/t8/t14/sqlite_store.py`는 이 v1.0 envelope를 그대로 사용한다. 달라지는 것은 저장 매체뿐이다.

- `outbox_events.canonical_bytes`는 `record_sha256`을 제외한 canonical JSON bytes를 저장한다.
- JSONL export는 `canonical_bytes + "\n"`이며, 기존 JSONL은 별도 `legacy_jsonl` 테이블에 raw bytes/SHA로 보존한다.
- `sync_state`는 별도 SQLite 테이블로 분리하며 event row를 UPDATE하지 않는다.
- `outbox_events` UPDATE/DELETE는 trigger로 차단한다.
- SQLite transaction은 DB 내부만 원자적이다. `RUN_DIR` 생성, manifest 기록, process start는 transaction 밖이며, crash window는 reservation/attempt 상태와 `recover_after_crash()`로 판정한다.
- `fsync`/durable commit 이전 데이터 보존은 보장하지 않는다. commit 전 crash는 rollback되거나 보이지 않아야 한다.
- 실제 운영 전환은 아직 아니다. 판정은 `DECISION-T14-STORAGE-002` (PROTOTYPE_ACCEPTED / OPERATIONAL_ADOPTION_DEFERRED)를 따른다.

## 16. 2026-12-13 B5 정합성·동기화 보강

`GPT/scripts/t8/t14/state.py`가 run/attempt/sync 상태 집합과 전이표를 공유한다. B5는 다음을 추가로 고정했다.

- `runs.status`: `reserved`, `running`, `completed`, `failed`, `aborted`, `interrupted`, `failed_before_start`, `abandoned`, `quarantined`.
- `run_attempts.status`: `starting`, `running`, `completed`, `failed`, `aborted`, `interrupted`, `failed_before_start`, `unknown`, `suspected`.
- terminal run/attempt는 새 running으로 되돌리지 않는다. 늦은 이전 attempt event는 event 원문을 보존하되 현재 run 상태를 덮지 않는다.
- 같은 attempt의 두 번째 `attempt_started`는 정확한 중복이면 기존 event를 반환하고, 새 event_id/sequence면 `ATTEMPT_ALREADY_STARTED`로 거부한다. 다른 attempt의 늦은 start는 `attempt_no`가 현재보다 낮거나 같을 때만 late로 계산하고, 더 높은 번호는 새 attempt로 채택한다.
- 예약 소유자 `pid`/`boot_id`/`process_start_ticks`/token/lease를 기록한다. recovery는 소유자가 live/unknown이거나 lease가 유효하면 건드리지 않는다.
- prepared attempt(`starting`, pid 없음)는 RUN_DIR/manifest만 만들고 process를 시작하지 않은 상태다. 소유자가 dead이고 lease가 만료된 경우에만 `failed_before_start`로 봉인한다.
- process를 시작한 뒤 attempt 기록 전에 중단되면 `PROCESS_STARTING.json`의 PID/boot/start ticks를 복구 근거로 사용한다. live면 누락된 `attempt_started`를 append해 채택하고, dead면 `interrupted`, 판정 불가면 `unknown`/quarantine으로 둔다. 어떤 경우에도 자동 kill/restart는 하지 않는다.
- FakeSupabase는 event_id, idempotency key, canonical bytes, `record_sha256`, `(run_uid, attempt_uid, event_sequence)` scope, host ownership, run/attempt projection을 검증한다. 같은 event_id라도 canonical bytes가 다르면 기존 row를 덮어쓰지 않는다.
- B5 전용 시험은 `tests/run_t14_b5_tests.py`의 20/20이며, 기존 B3/B4/Fault 52/52와 분리 집계한다.
