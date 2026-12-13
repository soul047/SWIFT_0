# T14 Outbox 저장 방식 결정 검토: JSONL vs SQLite

작성: 2026-12-12 (KST)  
상태: **검토 초안. 저장 방식 변경·코드 구현·Supabase 적용 아님.**  
관련: `T14_OUTBOX_EVENT_CONTRACT.md`, `T14_LOCAL_FIRST_IMPLEMENTATION_PLAN.md`, `T8_MULTI_PC_CONTRACT.md`

## 1. 결론

T14 v1.0의 저장 형식은 당분간 **append-only JSONL + 별도 `sync_state.json`**을 유지한다. SQLite는 다음 단계의 **우선 검토 후보**이지만 아직 채택하지 않는다.

이유는 SQLite 자체의 durability가 부족해서가 아니다. SQLite는 WAL, `synchronous=FULL`, `BEGIN IMMEDIATE`를 사용하면 JSONL보다 강한 transaction과 crash recovery를 제공할 수 있다. 막히는 지점은 **기존 JSON Registry와 Outbox 사이의 원자성**이다. Outbox를 별도 SQLite 파일로 옮겨도 Registry JSON 갱신과 한 transaction으로 묶을 수 없다. 반대로 Registry까지 SQLite로 옮기면 T8의 현재 source of truth, 기존 증거 파일, 복구 절차를 바꾸는 아키텍처 변경이 된다. 이 변경은 T14-P2/P3에서 별도 설계와 승인 없이 확정하지 않는다.

따라서 현재 결정은 **DEFERRED**다. v1.0 계약은 JSONL로 동결하고, SQLite 전환은 “단일 SQLite Registry+Outbox” 또는 “Outbox만 SQLite + 보상 transaction” 중 하나를 선택한 뒤 재검토한다.

## 2. 비교표

| 기준 | JSONL + `sync_state.json` (현재) | SQLite Outbox (후보) | 판단 |
|---|---|---|---|
| 기본 durability | `O_APPEND` + `fsync`로 한 줄 보존. 파일시스템·전원 손실에는 취약할 수 있음 | WAL + `synchronous=FULL`이면 commit 단위 내구성 확보 | SQLite 우위 |
| Transaction | 이벤트 append와 state 갱신이 분리됨. 둘 사이 crash window 존재 | `BEGIN IMMEDIATE`로 event insert + sync state insert를 한 transaction에 묶을 수 있음 | SQLite 우위 |
| Crash recovery | partial tail 탐지·quarantine·prefix 복구를 직접 구현 | WAL 자동 복구 + `PRAGMA integrity_check`; 애플리케이션은 미완료 transaction만 판정 | SQLite 우위 |
| 동시 append | `fcntl.flock` 전역 lock. writer가 많으면 직렬화 비용 | WAL에서 reader/writer 병행. `busy_timeout` 필요 | SQLite 우위 |
| Immutability | append-only 파일 관례와 hash chain으로 강제 | trigger로 UPDATE/DELETE 금지 가능. 실수 방지에 유리 | SQLite 우위 |
| 감사·사람이 읽기 | 한 줄 JSONL, `tail`, `grep`, diff가 쉬움 | `sqlite3` 조회 필요. 바이너리 파일이라 diff가 어려움 | JSONL 우위 |
| 외부 도구 호환 | 텍스트 로그·백업·전송이 단순 | SQLite 도구·schema migration 필요 | JSONL 우위 |
| Schema 진화 | 필드 추가는 쉬움. 대신 validator가 필요 | migration과 version 관리가 명시적 | SQLite 우위 |
| 손상 범위 | partial tail은 마지막 줄에 국한. 내부 손상은 수동 복구 | page/WAL 손상 시 DB 전체 복구 필요. 백업 전략 중요 | JSONL 우위 |
| Registry와 원자성 | 별도 파일. 원자성 없음 | 별도 파일이면 여전히 원자성 없음. 통합 DB일 때만 가능 | **미해결** |
| 구현 복잡도 | 낮음. 현재 계약과 시험 존재 | 중간~높음. connection, migration, lock, backup 시험 필요 | JSONL 우위 |

## 3. Registry와의 원자성 문제

### 3.1 현재 구조

현재 T8 Registry는 `RUN_REGISTRY.json`을 lock으로 보호하고, 임시 파일 작성 → `fsync` → `os.replace`로 교체한다. Outbox는 `events.jsonl`에 append하고 `fsync`한다. 두 저장소는 같은 디렉터리 아래에 둘 수 있지만, **하나의 원자적 commit으로 묶이지 않는다.**

```text
Registry lock
  -> RUN_REGISTRY.json.tmp 작성
  -> fsync
  -> os.replace
  -> Registry lock 해제

Outbox lock
  -> events.jsonl append
  -> fsync
  -> Outbox lock 해제
```

두 단계 사이에 프로세스가 죽으면 다음 중 하나가 남는다.

| 중단 지점 | Registry | Outbox | 복구 판정 |
|---|---|---|---|
| Registry 갱신 전 | 이전 revision | 이벤트 없음 | 실행 전이면 정상 거부. 실행 중이면 시작 실패로 기록 |
| Registry 갱신 후, Outbox append 전 | 새 revision | 이벤트 없음 | Registry를 스캔해 누락 event를 복구하거나 `registry_recovered` incident |
| Outbox append 후, Registry 갱신 전 | 이전 revision | 이벤트 있음 | Orphan event. Registry에 반영하지 않고 `sync_conflict`/incident로 격리 |
| 둘 다 완료 | 새 revision | 이벤트 있음 | 정상 |

현재 계약은 이 창을 **at-least-once + reconciliation**으로 처리한다. 즉, 원자성을 주장하지 않고 누락·중복을 복구한다. 이 방식은 과학 원본을 건드리지 않고 로컬 기록을 잃지 않는다는 목표에는 맞지만, “Registry와 Outbox가 항상 정확히 일치한다”고 주장할 수는 없다.

### 3.2 SQLite Outbox만 도입할 때

Outbox를 `outbox.sqlite3`로 옮겨도 Registry는 JSON으로 남는다면, 원자성 문제는 그대로다. SQLite transaction은 `outbox_events`와 `sync_state` 사이에서만 작동한다. Registry 갱신은 별도 파일이므로 여전히 두 단계다. 이 경우의 장점은 crash recovery와 동시성뿐이며, 원자성 문제를 해결했다고 표기해서는 안 된다.

### 3.3 Registry까지 SQLite로 통합할 때

`registry.sqlite3` 하나에 `runs`, `run_attempts`, `outbox_events`, `sync_state`를 넣으면 `BEGIN IMMEDIATE`로 실행 예약과 `run_reserved` append를 한 transaction에 묶을 수 있다. 이것이 유일하게 강한 원자성을 얻는 경로다. 그러나 다음 변경이 필요하다.

- T8의 `RUN_REGISTRY.json` source of truth와 `last-good` 복구 절차를 SQLite로 이전
- 기존 Registry JSON과 manifest의 읽기 전용 호환 계층
- 기존 T8 Phase 2/3/safety 시험의 Registry fixture 수정
- SQLite backup, `integrity_check`, WAL checkpoint, migration 시험
- 기존 증거 파일을 재작성하지 않는 migration 절차

이 변경은 T14-P2/P3의 별도 설계·승인 없이 수행하지 않는다.

## 4. Crash 복구 순서 제안

현재 v1.0 계약은 다음 순서를 유지한다.

1. Registry lock을 잡고 예약 가능 여부를 확인한다.
2. `run_reserved` 이벤트를 outbox에 append하고 `fsync`한다.
3. Registry에 run/attempt를 기록하고 atomic replace한다.
4. 두 기록이 모두 성공해야 RUN_DIR 생성을 허용한다.

3번이 실패하면 2번 이벤트는 orphan이 된다. 이 이벤트는 삭제하지 않고 `orphan=true`로 표시하거나 `sync_conflict` incident로 남긴다. 2번이 실패하면 Registry를 갱신하지 않고 실행을 거부한다.

반대 순서(Registry 먼저)를 택하면 3번 후 2번 실패 시 Registry에만 run이 남는다. 복구 스캔이 Registry를 읽어 누락 이벤트를 append할 수 있지만, 이벤트 없이 만들어진 run이 잠시 존재한다. 어느 순서든 **한쪽이 먼저 남는 창**은 사라지지 않는다. v1.0은 “이벤트 먼저, Registry 나중”을 유지하고 orphan event를 증거로 보존한다. 이 순서는 실행 전 거부를 우선하고, 이벤트 유실보다 중복·orphan을 감수하는 선택이다.

## 5. SQLite 후보 설계 스케치 (채택 아님)

승인 후 검토할 최소 schema는 다음과 같다. 실제 DDL이 아니다.

```sql
-- sketch only; not applied
CREATE TABLE outbox_events (
  event_id TEXT PRIMARY KEY,
  idempotency_key TEXT NOT NULL UNIQUE,
  run_uid TEXT NOT NULL,
  attempt_uid TEXT,
  event_type TEXT NOT NULL,
  event_sequence INTEGER NOT NULL,
  record_json TEXT NOT NULL,
  prev_record_sha256 TEXT,
  record_sha256 TEXT NOT NULL,
  recorded_utc TEXT NOT NULL,
  sync_scope TEXT NOT NULL
);
CREATE TABLE sync_state (
  event_id TEXT PRIMARY KEY REFERENCES outbox_events(event_id),
  status TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  last_attempt_utc TEXT,
  next_retry_utc TEXT,
  synced_utc TEXT,
  remote_table TEXT,
  remote_id TEXT,
  last_error_code TEXT,
  last_error_message TEXT
);
CREATE TRIGGER outbox_events_no_update
BEFORE UPDATE ON outbox_events
BEGIN SELECT RAISE(ABORT, 'outbox events are immutable'); END;
CREATE TRIGGER outbox_events_no_delete
BEFORE DELETE ON outbox_events
BEGIN SELECT RAISE(ABORT, 'outbox events are immutable'); END;
```

권장 PRAGMA는 `journal_mode=WAL`, `synchronous=FULL`, `foreign_keys=ON`, `busy_timeout=5000`이다. Append는 `BEGIN IMMEDIATE`로 시작하고, event insert와 sync_state insert를 함께 commit한다. `record_json`은 canonical JSON을 저장해 JSONL export와 hash 검증이 가능해야 한다.

## 6. Migration Gate

SQLite로 전환하려면 다음 조건을 모두 만족해야 한다.

| Gate | 조건 | 증거 |
|---|---|---|
| G1 | 사용자·ChatGPT가 저장 방식 변경을 승인 | 승인 기록 |
| G2 | Registry 원자성 모델 선택 | 설계 문서 |
| G3 | 기존 JSONL을 읽기 전용으로 export·검증 | line count, hash chain, SHA256SUMS |
| G4 | 기존 event를 재작성하지 않고 `event_id`·`record_sha256` 보존 | before/after 비교 |
| G5 | dual-read 기간 동안 JSONL과 SQLite 결과가 동일 | fixture 비교 |
| G6 | SIGKILL, partial write, disk full, WAL corruption 시험 | fault injection |
| G7 | T8 Phase 2/3/safety와 T14 회귀 통과 | clean clone report |
| G8 | 실제 WSL·운영 Registry 적용은 별도 승인 | 운영 Gate |

G3~G5 없이 기존 event를 SQLite에 넣거나, `record_sha256`을 다시 계산하거나, 원본 JSONL을 삭제하는 것은 금지한다.

## 7. 결정 기록

| 항목 | 값 |
|---|---|
| Decision ID | `DECISION-T14-STORAGE-001` |
| 상태 | **DEFERRED** |
| 현재 v1.0 | append-only JSONL + `sync_state.json` |
| 우선 검토 후보 | SQLite Outbox (별도 파일) |
| 강한 원자성 후보 | SQLite Registry+Outbox 통합 (아키텍처 변경) |
| 결정자 | 사용자 (최종), Manus (로컬 구현), ChatGPT (Supabase schema) |
| 결정 예정 시점 | T14-P2 착수 전 |
| 금지 | 승인 없는 저장 방식 변경, 기존 event 재작성, Registry JSON 삭제 |

## 8. 다음 단계

1. T14-P1에서 UUIDv7 생성기와 Host Profile loader를 fixture로 시험한다.
2. T14-P2에서 JSONL append·fsync·chain·partial tail 복구를 구현하고, 동시에 SQLite 후보를 별도 spike로 비교한다.
3. T14-P3에서 Registry/attempt 통합을 설계할 때 원자성 모델을 결정한다.
4. SQLite 채택 여부는 G1~G8을 통과한 뒤에만 확정한다.

이 문서는 설계 검토이며, 실제 SQLite 파일·outbox·Registry·Supabase를 만들지 않는다.

## 9. 2026-12-13 B4 격리 프로토타입 결과 — DECISION-T14-STORAGE-002

상태: **PROTOTYPE_ACCEPTED (sandbox only) / OPERATIONAL_ADOPTION_DEFERRED.**

기존 `DECISION-T14-STORAGE-001`의 역사 기록은 삭제하지 않는다. 이 절은 그 위에 추가하는 새 decision version이다. v1.0 JSONL 계약과 기존 증거는 그대로 유효하며, 이번 결과는 “SQLite가 후보로서 실제로 동작하는가”를 격리 Sandbox에서 검증한 것이다.

### 9.1 구현·시험 결과

- 구현: `GPT/scripts/t8/t14/sqlite_store.py` (단일 SQLite Registry+Outbox), `events.py`, `ids.py`, `profile.py`, `sync.py`.
- 신규 시험: B3 **12/12**, B4 **25/25**, Fault **15/15**, 합계 **52/52 PASS**.
- 기존 회귀: T8 Phase 2 13/13 + Phase 3 17/17 + Safety 16/16 = **46/46 PASS**; T14 schema **11/11 PASS**.
- 핵심 검증:
  - 실행 예약과 최초 `run_reserved` event가 한 transaction에서 함께 commit/rollback.
  - `outbox_events` UPDATE/DELETE trigger 차단.
  - 같은 event/payload duplicate, 같은 ID·다른 payload quarantine, 같은 scope+sequence 다른 event_type 거부.
  - canonical bytes, `record_sha256`, `prev_record_sha256` chain.
  - run-level/attempt-level sequence 분리.
  - SIGKILL 5개 창, ENOSPC/fsync 실패, 4-writer 동시 예약, UID/idempotency 충돌, duplicate send, network failure/reconnect, WAL backup/restore, Host Profile escape, science original 보호, clock regression, remote response loss.
  - sync state 재구성, fake Supabase 부모→자식 replay, backup/restore/integrity_check.
  - 기존 JSON Registry/JSONL bytes/SHA 보존.

### 9.2 판정

| 항목 | 판정 | 근거 |
|---|---|---|
| SQLite 단일 Registry+Outbox 기술 가능성 | **PASS (prototype)** | 52/52, transaction/immutability/recovery 시험 |
| 기존 JSONL v1.0 계약 | **유지** | 기존 bytes/SHA export 보존, 역사 증거 불변 |
| 운영 Registry 전환 | **DEFERRED** | 실제 WSL ext4, 실제 Host Profile, 운영 RUNS_ROOT, 실제 SWIFT, 실제 Supabase 미검증 |
| T8/T14 완료 | **아님** | T8/T14 모두 OPEN 유지 |

### 9.3 남은 Gate

1. 실제 WSL ext4에서 Host Profile fixture + fake runner dry-run.
2. 실제 Supabase schema/RPC/RLS/unique constraint는 ChatGPT 담당이 적용.
3. 실제 DB read-only dry-run → 1건 upsert → duplicate replay 순서.
4. JSON Registry → SQLite migration/cutover/rollback 절차 별도 설계.
5. 운영 Registry/RUNS_ROOT 생성은 별도 사용자 승인.

### 9.4 결정 기록

| 항목 | 값 |
|---|---|
| Decision ID | `DECISION-T14-STORAGE-002` |
| 상태 | **PROTOTYPE_ACCEPTED / OPERATIONAL_ADOPTION_DEFERRED** |
| 채택 후보 | 단일 SQLite Registry+Outbox (`T14_RUNTIME.sqlite3`) |
| 유지 대상 | v1.0 JSONL event contract, 기존 JSONL/JSON evidence bytes/SHA |
| 시험 증거 | `GPT/evidence/T8_2026-12-13/T14_RUNTIME_RESULTS.json` |
| 상세 설계 | `GPT/docs/T14_RUNTIME_PROTOTYPE_DESIGN.md` |
| 금지 | 운영 전환 선언, 기존 event 재작성, 운영 Registry/RUNS_ROOT 생성, 실제 Supabase 변경 |
