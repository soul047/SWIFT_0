# T14 Supabase 동기화 인터페이스 계약 v1.1

작성: 2026-12-12 (KST), v1.1 개정: 2026-12-13 (KST)
상태: **인터페이스 계약. 실제 Supabase schema·RLS·row 변경 아님.**  
역할: Manus는 로컬 client와 event 계약, ChatGPT는 실제 DB schema·RLS·migration을 담당한다.  
관련: `T14_OUTBOX_EVENT_CONTRACT.md`, `T14_LOCAL_FIRST_IMPLEMENTATION_PLAN.md`, `T8_MULTI_PC_CONTRACT.md`

## 0. v1.1 변경 — PC-scoped 제한 인증

v1.0의 다음 두 내용은 **폐기**한다.

1. sync worker가 service-role runtime secret을 직접 사용한다.
2. RPC가 없을 때 PostgREST direct upsert를 대안으로 사용한다.

v1.1의 원칙은 다음과 같다.

- PC는 **host-scoped 제한 JWT + anon public key**로 단일 RPC만 호출한다.
- service-role key는 **서버 측 migration/admin 작업에만** 사용하고 PC에는 배포하지 않는다.
- PC는 table에 직접 `insert`/`update`/`upsert`하지 않는다. Direct PostgREST upsert는 금지한다.
- RPC는 JWT의 `host_id` claim과 event의 `host_id`가 일치할 때만 원장 append와 projection을 수행한다.
- 원격 원장과 projection은 같은 transaction에서 처리한다.

## 1. 결론

권고 인터페이스는 **단일 RPC `t14_ingest_event`**다. 로컬 sync worker는 이벤트 envelope 하나를 RPC에 보내고, DB는 `outbox_events` 원장에 idempotency key로 한 번만 넣은 뒤, 같은 트랜잭션에서 `runs`, `run_attempts`, `run_events`, `artifacts`, `incidents`, `render_jobs`에 projection한다. 중복 이벤트는 새 row를 만들지 않고 `duplicate`를 반환한다.

Direct PostgREST upsert는 사용하지 않는다. client가 부모→자식 순서를 직접 지켜야 하며, `outbox_events`와 정규 테이블 사이의 원자성을 보장할 수 없고, PC별 권한 제한도 우회되기 쉽다. RPC가 준비되지 않았으면 실제 Supabase 연동을 시작하지 않는다.

이 문서는 DDL이 아니다. 실제 SQL, PK/FK/unique, index, RLS, migration은 ChatGPT 담당이다. Manus는 이번 작업에서 Supabase에 연결하지 않는다.

## 2. 공통 규약

| 항목 | 규약 |
|---|---|
| 시간 | RFC 3339 UTC, `Z` suffix |
| ID | `run_uid`/`attempt_uid`/`event_id`는 모두 UUIDv7. ULID와 UUIDv4 이하 버전은 거부 |
| 금액·크기 | 정수 bytes |
| payload | JSONB, 비밀값 금지 |
| 경로 | 절대경로 금지. `host_id` + 상대경로 + `storage_tier` |
| 문자열 | 빈 문자열 대신 null 사용 |
| 버전 | `schema_version="1.0"` |
| 인증 | `apikey`는 anon public key, `Authorization`은 host-scoped 제한 JWT. service-role key는 PC에 배포 금지 |
| RLS | PC 역할은 `t14_ingest_event` execute만 가능. table direct DML은 전면 거부 |
| host binding | RPC가 JWT의 `host_id` claim을 추출하고 event `host_id`와 일치할 때만 허용 |
| 실행 권한 | `SECURITY DEFINER` 함수, 고정 `search_path`, 최소 grant |
| 멱등성 | `outbox_events.idempotency_key` unique, `run_events.idempotency_key` unique |
| 순서 | `event_sequence`로 판단. `occurred_utc`는 표시·감사용 |

## 3. 논리 테이블

### 3.1 `hosts`

| 컬럼 | 논리 타입 | 제약 | 비고 |
|---|---|---|---|
| `host_id` | text | PK | `host-...` |
| `host_label` | text | not null | 표시명 |
| `role` | text | not null | education/operations/render/analysis |
| `os` | text | not null | windows-wsl2/linux |
| `profile_sha256` | text | not null | profile 파일 hash, 경로·secret 제외 |
| `first_seen_utc` | timestamptz | not null | |
| `last_seen_utc` | timestamptz | not null | |
| `last_event_id` | uuid | null | |

절대 WSL/Windows 경로는 DB에 넣지 않는다. 경로는 Host Profile과 로컬에만 둔다.

### 3.2 `runs`

| 컬럼 | 논리 타입 | 제약 | 비고 |
|---|---|---|---|
| `run_uid` | text | PK | 전역 실행 키 |
| `display_run_id` | text | not null | 사람이 읽는 이름 |
| `host_id` | text | FK hosts | |
| `stage` | text | not null | impact/ic/settling/analysis |
| `body` | text | not null | target/impactor/combined |
| `status` | text | not null | reserved/running/completed/failed/aborted/interrupted/failed_before_start/abandoned/quarantined |
| `latest_attempt_uid` | text | null | |
| `created_utc` | timestamptz | not null | |
| `updated_utc` | timestamptz | not null | |

Unique: `(host_id, display_run_id)`.  
Index: `(status)`, `(created_utc)`, `(host_id, created_utc)`.

### 3.3 `run_attempts`

| 컬럼 | 논리 타입 | 제약 | 비고 |
|---|---|---|---|
| `attempt_uid` | text | PK | |
| `run_uid` | text | FK runs | |
| `attempt_no` | integer | not null, ≥1 | run 내 순번 |
| `status` | text | not null | starting/running/completed/failed/aborted/interrupted/failed_before_start/unknown/suspected |
| `started_utc` | timestamptz | null | prepared attempt는 process 시작 전 null |
| `ended_utc` | timestamptz | null | |
| `exit_code` | integer | null | |
| `failure_code` | text | null | |
| `failure_message` | text | null | |
| `pid` | integer | null | 감사용 |
| `boot_id` | text | null | stale lock 판정 |
| `process_start_ticks` | bigint | null | PID 재사용 방지 |
| `manifest_sha256` | text | null | |

Unique: `(run_uid, attempt_no)`.  
Index: `(run_uid, started_utc)`, `(status)`.

### 3.4 `run_events`

| 컬럼 | 논리 타입 | 제약 | 비고 |
|---|---|---|---|
| `event_id` | uuid | PK | |
| `idempotency_key` | text | unique, not null | 중복 방지 |
| `schema_version` | text | not null | |
| `host_id` | text | FK hosts | |
| `run_uid` | text | FK runs | |
| `attempt_uid` | text | null, FK run_attempts | |
| `event_type` | text | not null | |
| `event_sequence` | bigint | not null | |
| `occurred_utc` | timestamptz | not null | |
| `recorded_utc` | timestamptz | not null | |
| `payload` | jsonb | not null | |
| `record_sha256` | text | not null | |
| `received_utc` | timestamptz | not null | |

Unique: `(run_uid, attempt_uid, event_type, event_sequence)`를 추가로 둘 수 있다. 단, `attempt_uid` null 처리 때문에 partial unique index가 필요할 수 있다. `idempotency_key` unique만으로도 중복 방지는 충분하다.  
Index: `(run_uid, event_sequence)`, `(event_type)`, `(occurred_utc)`, `(host_id, occurred_utc)`.

### 3.5 `artifacts`

| 컬럼 | 논리 타입 | 제약 | 비고 |
|---|---|---|---|
| `artifact_id` | text | PK | |
| `run_uid` | text | FK runs | |
| `attempt_uid` | text | null | |
| `host_id` | text | FK hosts | |
| `kind` | text | not null | snapshot/restart/log/yaml/hdf5/xmf/statistics/video/other |
| `relative_path` | text | not null | 절대경로 금지 |
| `storage_tier` | text | not null | wsl/windows/render/archive |
| `sha256` | text | not null | |
| `size_bytes` | bigint | not null | |
| `verified_utc` | timestamptz | null | |

Unique: `(run_uid, kind, relative_path)`.  
Index: `(run_uid, kind)`, `(sha256)`.

### 3.6 `incidents`

| 컬럼 | 논리 타입 | 제약 | 비고 |
|---|---|---|---|
| `incident_id` | text | PK | |
| `run_uid` | text | null | run 없이 발생 가능 |
| `attempt_uid` | text | null | |
| `host_id` | text | FK hosts | |
| `severity` | text | not null | info/warning/error/critical |
| `code` | text | not null | 오류 코드 |
| `message` | text | not null | |
| `status` | text | not null | open/closed |
| `opened_utc` | timestamptz | not null | |
| `closed_utc` | timestamptz | null | |
| `evidence_relpath` | text | null | 상대경로 |

Index: `(status, severity)`, `(run_uid, opened_utc)`, `(code)`.

### 3.7 `render_jobs`

| 컬럼 | 논리 타입 | 제약 | 비고 |
|---|---|---|---|
| `render_job_id` | text | PK | |
| `run_uid` | text | FK runs | |
| `attempt_uid` | text | null | |
| `backend` | text | not null | cpu/cuda/rocm/metal |
| `gpu_device` | text | null | |
| `status` | text | not null | queued/running/completed/failed/aborted |
| `queued_utc` | timestamptz | not null | |
| `started_utc` | timestamptz | null | |
| `ended_utc` | timestamptz | null | |
| `output_relpath` | text | null | 상대경로 |
| `sha256` | text | null | |
| `failure_code` | text | null | |

Unique: `(run_uid, attempt_uid, render_job_id)`는 불필요할 수 있다. `render_job_id` PK로 충분하다.  
Index: `(status)`, `(run_uid)`.

### 3.8 `outbox_events`

| 컬럼 | 논리 타입 | 제약 | 비고 |
|---|---|---|---|
| `idempotency_key` | text | PK | |
| `event_id` | uuid | unique, not null | |
| `schema_version` | text | not null | |
| `host_id` | text | not null | |
| `run_uid` | text | not null | |
| `attempt_uid` | text | null | |
| `event_type` | text | not null | |
| `event_sequence` | bigint | not null | |
| `occurred_utc` | timestamptz | not null | |
| `recorded_utc` | timestamptz | not null | |
| `payload` | jsonb | not null | |
| `record_sha256` | text | not null | |
| `raw_event` | jsonb | not null | envelope 전체 |
| `received_utc` | timestamptz | not null | |
| `projection_status` | text | not null | pending/projected/conflict/error |
| `projected_utc` | timestamptz | null | |
| `last_error_code` | text | null | |
| `last_error_message` | text | null | |

`outbox_events`는 원격 ingest 원장이다. `run_events`는 정규화된 조회용 projection이다. 두 테이블을 모두 두는 이유는 schema 변경·재처리·감사 때문이다.

## 4. 권고 RPC 계약

### 4.1 호출

```http
POST /rest/v1/rpc/t14_ingest_event
apikey: <anon public key>
Authorization: Bearer <host-scoped limited JWT>
Content-Type: application/json
```

```json
{
  "p_event": {
    "schema_version": "1.0",
    "event_id": "018f4c8e-7b2a-7c31-9e44-2b6f5d1a9c30",
    "idempotency_key": "v1:018f4c8e-7b2a-7c31-9e44-2b6f5d1a9c30:none:run_reserved:000001",
    "event_type": "run_reserved",
    "event_sequence": 1,
    "occurred_utc": "2026-12-12T12:00:00Z",
    "recorded_utc": "2026-12-12T12:00:01Z",
    "host_id": "host-minho-01",
    "run_uid": "018f4c8e-7b2a-7c31-9e44-2b6f5d1a9c30",
    "attempt_uid": null,
    "display_run_id": "swift0-impact-minho-20261212-01",
    "producer": {"component": "t14.sync", "version": "0.1.0"},
    "sync_scope": "remote",
    "payload": {
      "stage": "impact",
      "body": "combined",
      "run_dir_relpath": "runs/swift0-impact-minho-20261212-01"
    },
    "prev_record_sha256": null,
    "record_sha256": "<64 hex>"
  }
}
```

### 4.2 반환

```json
{
  "status": "inserted",
  "event_id": "018f4c8e-7b2a-7c31-9e44-2b6f5d1a9c30",
  "idempotency_key": "v1:...:run_reserved:000001",
  "server_utc": "2026-12-12T12:00:02Z"
}
```

`status`:

| 값 | 의미 | client 처리 |
|---|---|---|
| `inserted` | 새로 원장+projection 완료 | `synced` |
| `duplicate` | 같은 key, 같은 `record_sha256` | `synced` |
| `conflict` | 같은 key, 다른 hash 또는 unique 충돌 | `sync_conflict`, 수동 검토 |
| `validation_error` | envelope/schema 오류 | dead-letter |
| `projection_error` | 원장은 들어갔지만 projection 실패 | `retry` 또는 수동 |

RPC는 다음을 한 트랜잭션에서 수행해야 한다.

1. `auth.jwt()->>'host_id'`를 읽는다. null/빈 값이면 `AUTH_HOST_CLAIM_MISSING`으로 거부한다.
2. JWT `host_id`와 event `host_id`가 같은지 확인한다. 다르면 `AUTH_HOST_MISMATCH`로 거부한다.
3. `schema_version`, event type, UUIDv7, idempotency key, canonical `record_sha256`를 검증한다.
4. `outbox_events`에 `ON CONFLICT (idempotency_key) DO NOTHING` insert.
5. 이미 있으면 `record_sha256` 비교 후 `duplicate` 또는 `conflict`.
6. 새 insert면 event_type에 따라 `hosts`/`runs`/`run_attempts`/`run_events`/`artifacts`/`incidents`/`render_jobs` projection.
7. `projection_status='projected'`, `projected_utc=now()`.
8. 반환.

projection이 실패하면 transaction 전체를 rollback하거나, 원장 row를 `projection_status='error'`로 남기고 재처리 가능하게 한다. 둘 중 하나를 ChatGPT가 선택하되, **원장 row와 normalized row가 반쯤 어긋난 상태를 정상으로 반환하지 않는다.**

RPC는 `SECURITY DEFINER`로 만들되 `search_path`를 고정하고, 함수 소유자는 migration/admin role로 제한한다. PC 역할에는 함수 `EXECUTE`만 부여하고 table `INSERT`/`UPDATE`/`DELETE`/`TRUNCATE` 권한은 부여하지 않는다.

### 4.3 `local_only` 이벤트

`sync_scope=local_only`는 RPC로 보내지 않는다. `outbox_recovered`가 대표적이다. 원격 감사가 필요하면 `run_events`가 아니라 별도 로컬 evidence로 남긴다. FakeSupabase/RPC는 `local_only`를 받으면 `REMOTE_LOCAL_ONLY_REJECTED`로 거부해야 하며, `sync_state`는 `pending`/`retry`가 아니라 `local_only`로 기록한다.

### 4.4 Fake adapter와 RPC의 공통 검증 순서

B5의 in-process `FakeSupabase.ingest_event()`는 실제 RPC 구현이 지켜야 할 순서를 다음과 같이 고정한다.

1. `schema_version`, event type, payload, UUIDv7, idempotency key, canonical `record_sha256` 검증.
2. JWT `host_id` claim 존재와 event `host_id` 일치 검증.
3. `sync_scope=local_only` 거부.
4. `event_id` 조회. canonical bytes가 같으면 `duplicate`, 다르면 `OUTBOX_EVENT_ID_CONFLICT`; 기존 row를 UPDATE하지 않는다.
5. `idempotency_key` 조회. 다른 event_id면 `IDEMPOTENCY_CONFLICT`.
6. `(run_uid, attempt_uid, event_sequence)` 조회. 다른 event면 `EVENT_SEQUENCE_CONFLICT`; event_type이 달라도 같은 slot을 덮지 않는다.
7. `run_reserved`의 host/display/stage/body/run_dir, 모든 후속 event의 run host ownership, attempt의 run 소속·host ownership 검증.
8. `run_reserved` → `runs`, `attempt_started` → `run_attempts`, 나머지 event type별 projection. `attempt_started`가 없어도 `attempt_failed`가 `PROCESS_NOT_STARTED`/`PROCESS_STATE_UNKNOWN`/`RUN_INTERRUPTED`이면 prepared attempt의 첫 원격 증거로 허용한다.
9. run/attempt 상태는 공유 전이표로만 갱신한다. 늦은 이전 attempt event는 `run_events`에는 남기되 현재 run 상태를 덮지 않는다. 같은 attempt의 두 번째 `attempt_started`는 late로만 기록하고, 다른 attempt의 start는 `attempt_no`가 현재보다 높을 때만 current attempt를 교체한다.
10. `lose_next_response` 같은 시험 훅은 projection+저장 **후** 응답만 잃는다. client는 `retry`로 남고, 다음 전송은 4번의 canonical duplicate로 끝난다.

`attempt_failed` payload에는 prepared attempt의 원격 row를 만들 수 있도록 선택 필드 `attempt_no`를 포함할 수 있다. JSON Schema는 추가 payload 필드를 허용하지만, 실제 RPC는 이 필드를 projection 보조로만 사용하고 event 원문을 변경하지 않는다.

## 5. Direct PostgREST upsert 금지

v1.0의 direct PostgREST upsert 대안은 **폐기**한다. 다음 이유로 사용하지 않는다.

| 문제 | 결과 |
|---|---|
| 원자성 | `outbox_events` insert와 `runs`/`run_attempts`/`run_events` projection이 별도 요청이 되어 반쯤 반영된 상태가 생긴다 |
| 권한 | PC가 여러 table에 직접 DML을 해야 하므로 host-scoped 최소 권한을 유지하기 어렵다 |
| 우회 | RPC의 host claim, validation, idempotency, 상태 전이 검증을 건너뛸 수 있다 |
| 감사 | 어떤 요청이 원장과 projection을 함께 만들었는지 단일 transaction으로 입증하기 어렵다 |

따라서 PC client에는 다음 권한을 주지 않는다.

- `hosts`, `runs`, `run_attempts`, `run_events`, `outbox_events`, `artifacts`, `incidents`, `render_jobs`에 대한 `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`
- RPC를 거치지 않는 PostgREST table endpoint 호출
- `service_role` 또는 그에 준하는 bypass role

RPC가 아직 준비되지 않았거나 `EXECUTE` 권한이 없으면 sync는 `T14_AUTH_ERROR`/`T14_SCHEMA_MISMATCH`로 dead-letter 처리하고, direct upsert로 우회하지 않는다.

## 6. Batch와 순서

- batch 크기: 최대 50 events 또는 1 MiB 중 먼저 도달한 쪽.
- 한 batch는 가능하면 같은 `run_uid`로 묶는다.
- 부모 row가 없으면 child를 보내지 않는다.
- `run_events`는 `event_sequence` 오름차순으로 보낸다.
- 다른 run은 병렬 가능하지만, 같은 run의 event를 동시에 보내 순서를 뒤집지 않는다.
- 429는 `Retry-After`를 우선한다.
- 5xx/네트워크는 backoff, 4xx는 원칙적으로 재시도하지 않는다.

## 7. 재시도·오류 매핑

| HTTP/상황 | 코드 | 재시도 | 처리 |
|---|---|---:|---|
| 200/201 | `T14_OK` | 아니오 | synced |
| 200 `duplicate` | `T14_DUPLICATE` | 아니오 | synced |
| 200 `conflict` | `T14_CONFLICT` | 아니오 | sync_conflict |
| 400 | `T14_VALIDATION_ERROR` | 아니오 | dead-letter |
| 401 | `T14_AUTH_ERROR` | 아니오 | dead-letter, key 점검 |
| 403 | `T14_AUTH_ERROR` | 아니오 | dead-letter, RLS 점검 |
| 403 `AUTH_HOST_CLAIM_MISSING` | `T14_AUTH_HOST_CLAIM_MISSING` | 아니오 | dead-letter, JWT claim 점검 |
| 403 `AUTH_HOST_MISMATCH` | `T14_AUTH_HOST_MISMATCH` | 아니오 | dead-letter, event host와 JWT 불일치 조사 |
| 403 `AUTH_HOST_UNKNOWN` | `T14_AUTH_HOST_UNKNOWN` | 아니오 | dead-letter, host 등록·비활성 상태 점검 |
| 404 | `T14_SCHEMA_MISMATCH` | 아니오 | dead-letter, RPC/table 점검 |
| 408 | `T14_UNAVAILABLE` | 예 | backoff |
| 409 | `T14_CONFLICT` | 아니오 | sync_conflict |
| 422 | `T14_SCHEMA_MISMATCH` | 아니오 | dead-letter |
| 429 | `T14_RATE_LIMITED` | 예 | Retry-After/backoff |
| 500/502/503/504 | `T14_UNAVAILABLE` | 예 | backoff |
| network timeout | `T14_UNAVAILABLE` | 예 | backoff |
| JSON parse 실패 | `T14_VALIDATION_ERROR` | 아니오 | dead-letter |

`T14_AUTH_ERROR`와 `T14_SCHEMA_MISMATCH`는 즉시 dead-letter다. 키나 endpoint를 로그에 출력하지 않는다.

## 8. RLS·보안

### 8.1 PC 인증 모델

| 항목 | 계약 |
|---|---|
| `apikey` | Supabase anon public key. 비밀값이 아니지만 PC별 권한을 부여하지는 않는다 |
| `Authorization` | Supabase Auth가 발급한 **host-scoped JWT**. `host_id` claim 필수 |
| JWT 발급 | host별 Auth user 또는 제한된 custom JWT. 발급·폐기는 서버 측 admin이 수행 |
| JWT 저장 | OS keychain/secret store. Git, Host Profile, event, 로그, ZIP에 저장 금지 |
| JWT 수명 | 짧은 access token + rotation. 폐기 시 해당 host의 ingest 즉시 차단 |
| RPC 실행 | `authenticated` 역할에 `t14_ingest_event` execute만 grant |
| Table 접근 | `anon`, `authenticated`의 direct DML 전면 revoke |

### 8.2 RPC 내부 host binding

RPC는 payload의 `host_id`를 신뢰하지 않는다. `auth.jwt()->>'host_id'`를 서버 측 정본으로 사용한다.

```text
v_claim_host := auth.jwt()->>'host_id'
if v_claim_host is null or v_claim_host = '' -> AUTH_HOST_CLAIM_MISSING
if v_claim_host <> p_event->>'host_id' -> AUTH_HOST_MISMATCH
if host row is missing/disabled -> AUTH_HOST_UNKNOWN
```

JWT `host_id`와 event `host_id`가 다르면 원장 insert 전에 거부한다. 다른 host의 run/attempt/artifact를 projection하려는 시도도 같은 이유로 거부한다.

### 8.3 service-role key

- service-role key는 **서버 측 migration/admin 작업에만** 사용한다.
- PC runtime, sync worker, Host Profile, `.env`, 로그, event payload, ZIP에 넣지 않는다.
- PC가 탈취돼도 service-role key로 다른 host의 원장을 읽거나 projection을 바꿀 수 없어야 한다.
- service-role key가 PC에 존재한다는 증거가 발견되면 해당 PC의 sync를 중단하고 key를 폐기·재발급한다.

### 8.4 RLS 정책 방향

- `hosts`, `runs`, `run_attempts`, `run_events`, `outbox_events`, `artifacts`, `incidents`, `render_jobs`는 RLS enable.
- PC 역할에는 SELECT도 최소화한다. 필요한 dashboard/read-only 역할은 별도로 둔다.
- write는 RPC만 허용하고, RPC 내부에서 host claim과 event host를 다시 검증한다.
- `SECURITY DEFINER` 함수는 고정 `search_path`와 최소 owner 권한을 사용한다.
- migration/admin role과 PC runtime role을 분리한다.

ChatGPT는 실제 RLS 정책·grant·JWT claim 설정을 적용하고, Manus는 client가 이 계약을 지키는지만 시험한다. 실제 key 값은 이 문서에 쓰지 않는다.

## 9. Supabase 담당 인수인계 체크리스트

ChatGPT가 확인해 줄 항목:

- [ ] project ref와 schema 이름
- [ ] `t14_ingest_event` RPC 존재 여부와 반환 형식
- [ ] 8개 테이블의 PK/FK/unique/index
- [ ] `(host_id, display_run_id)` unique
- [ ] `run_events.idempotency_key` unique
- [ ] `outbox_events.idempotency_key` PK
- [ ] JWT `host_id` claim 발급·rotation·revocation 절차
- [ ] RLS: anon/authenticated table direct DML 차단
- [ ] `authenticated`에 `t14_ingest_event` EXECUTE만 grant
- [ ] RPC 내부 `auth.jwt()->>'host_id'`와 event `host_id` 일치 검증
- [ ] PC runtime에 service-role key가 없음을 확인
- [ ] `projection_status` 재처리 정책
- [ ] migration version과 rollback 방법
- [ ] dry-run용 test row 정리 정책

Manus가 제공할 항목:

- [ ] `T14_OUTBOX_EVENT_SCHEMA.json`
- [ ] event type/payload 표
- [ ] sample envelope 3종 (`run_reserved`, `attempt_completed`, `incident_opened`)
- [ ] mock sync 시험 결과
- [ ] local-first 보존 증거

## 10. 비목표

- Supabase schema를 이 문서에서 SQL로 확정하지 않는다.
- 실제 DB row를 만들거나 지우지 않는다.
- 실제 SWIFT 결과를 업로드하지 않는다.
- HDF5/Restart/frame을 DB에 넣지 않는다.
- Supabase를 source of truth로 만들지 않는다.
- PC에 service-role key를 배포하지 않는다.
- Direct PostgREST upsert로 RPC를 우회하지 않는다.
- master commit/push를 이 문서에서 승인하지 않는다.

## 11. 변경 기록

| 버전 | 날짜 | 변경 |
|---|---|---|
| v1.0 | 2026-12-12 | 단일 RPC 권고, service-role runtime secret, direct upsert 대안 포함 |
| v1.1 | 2026-12-13 | PC-scoped 제한 JWT, RPC host claim binding, direct upsert 전면 금지, service-role PC 배포 금지 |

v1.0의 service-role/direct upsert 내용은 역사 기록으로만 남기며, 새 구현은 v1.1을 따른다.
