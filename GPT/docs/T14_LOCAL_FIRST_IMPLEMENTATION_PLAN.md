# T14 Local-First 실행 안전 시스템 구현 계획

작성: 2026-12-12 (KST)  
상태: **구현 계획. 실제 코드·Supabase schema·WSL 운영 적용 아님.**  
관련: T8, T14, `T8_MULTI_PC_CONTRACT.md`, `T14_OUTBOX_EVENT_CONTRACT.md`, `T14_OUTBOX_STORAGE_DECISION.md`, `T14_SUPABASE_INTERFACE_CONTRACT.md`

## 1. 결론

T14의 목표는 “DB가 죽어도 실행 기록은 남고, 프로세스가 죽어도 다음 실행이 그 사실을 알고, 여러 PC가 같은 프로젝트를 써도 실행 ID가 충돌하지 않는 것”이다. 이를 위해 로컬 제어면과 원격 장부를 다음처럼 분리한다.

- 로컬 WSL ext4: Host Profile, Registry, manifest, lock, outbox, sync state, incident evidence
- 원격 Supabase: hosts, runs, run_attempts, run_events, artifacts, incidents, render_jobs, raw outbox ledger
- 로컬이 source of truth, 원격은 idempotent projection
- `run_uid`/`attempt_uid`가 전역 키, `display_run_id`는 표시명
- 모든 상태 전이는 outbox event로 남기고, 원격 전송은 별도 sync worker가 담당
- 중단된 실행은 자동 재개하지 않고 `interrupted`로 봉인한 뒤 새 attempt를 요구

이 계획은 T8 Phase 3 위에 얹는 **T14 계층**이며, 기존 과학 원본과 RUN_DIR을 건드리지 않는다. 실제 SWIFT 실행은 포함하지 않는다.

## 2. 현재 상태와 빈칸

| 항목 | 현재 | T14에서 필요한 것 |
|---|---|---|
| RUN_ID | `run_id` 문자열, 단일 PC 순번 | `run_uid` + `attempt_uid` + `display_run_id` |
| Host 설정 | 코드·문서에 경로 혼재 | `T8_HOST_PROFILE_SCHEMA.json` 기반 로더 |
| Registry | JSON + lock + last-good | run/attempt 전이와 outbox 연결 |
| 실패 기록 | manifest/incident 일부 | 영구 incident event와 원격 추적 |
| DB 장애 | 미구현 | local-first outbox + replay |
| 재시작 | stale lock 일부 | 중단 attempt 봉인, outbox 복구 |
| 다중 PC | 계약 문서만 | 전역 ID 충돌 시험, profile 분리 |
| 원격 | T14 활성화 완료, schema 대기 | ChatGPT가 DDL/RLS, Manus가 client 계약 |

T8의 2026-12-12 v2 42/42 PASS와 이후 Safety 4건 추가로 46/46 PASS는 이 계획의 출발점이지 T14 완료 증거가 아니다.

## 3. 목표 구조

```text
[Runner / t8_run_guard]
  -> Host Profile load + validate
  -> Path Guard (RUNS_ROOT, 기존 RUN_DIR, symlink, TOCTOU)
  -> Registry reservation (run_uid, attempt_uid)
  -> Outbox append (run_reserved, attempt_started)
  -> SWIFT 실행 (별도 승인 전 금지)
  -> Outbox append (heartbeat, completed/failed)
  -> Local Registry / manifest / SHA256SUMS

[Local control plane]
  registry/RUN_REGISTRY.json
  outbox/events.jsonl
  outbox/state/sync_state.json
  outbox/quarantine/
  incidents/

[Sync worker]
  -> replay pending events
  -> Supabase REST upsert (idempotency_key)
  -> update sync_state
  -> dead-letter on permanent failure

[Supabase]
  hosts, runs, run_attempts, run_events,
  artifacts, incidents, render_jobs, outbox_events
```

## 4. 컴포넌트와 책임

| 컴포넌트 | 제안 위치 | 책임 | 하지 않는 것 |
|---|---|---|---|
| ID/Profile loader | `GPT/scripts/t8/t14/ids.py`, `profile.py` | UUIDv7, Host Profile 검증, 경로 해석 | profile 파일 자동 생성 |
| Outbox core | `GPT/scripts/t8/t14/outbox.py` | append, fsync, chain, replay, quarantine | 원격 전송 |
| Recovery | `GPT/scripts/t8/t14/recovery.py` | partial tail, stale lock, interrupted attempt | SWIFT 자동 재개 |
| Sync state | `GPT/scripts/t8/t14/state.py` | atomic sync ledger, dead-letter | 이벤트 줄 수정 |
| Supabase client | `GPT/scripts/t8/t14/sync.py` | batch upsert, backoff, error mapping | schema/RLS 변경 |
| Incident | `GPT/scripts/t8/t14/incident.py` | 코드, severity, evidence 경로 | 증거 삭제 |
| Path Guard | 기존 `phase3/t8_pathguard.py` 재사용 | realpath, allowlist, no-overwrite | 과학 원본 수정 |
| Tests | `GPT/scripts/t8/t14/tests/` | fault injection, mock Supabase | 실제 SWIFT |

새 디렉터리는 **제안**이다. 이번 patch에서는 디렉터리를 만들지 않는다. 실제 구현 티켓에서 생성 여부를 승인받는다.

## 5. 데이터 흐름

### 5.1 실행 전

1. Host Profile을 읽고 schema validation한다. `host_id`, `control_root`, `runs_root`, `outbox_path`가 없으면 거부한다.
2. Path Guard로 `RUNS_ROOT`가 허용된 절대경로인지, `RUN_DIR`이 직계 자식인지, 기존 `DemoImpactRun3/4`가 아닌지 확인한다.
3. outbox 디렉터리와 lock 파일이 쓰기 가능한지 확인한다. `fsync` 시험용 probe를 쓰고 즉시 닫는다. 실패하면 실행을 시작하지 않는다.
4. Registry lock을 잡고 `run_uid`, `attempt_uid`, `display_run_id`를 예약한다.
5. `run_reserved` 이벤트를 append한다. 이 단계가 실패하면 RUN_DIR을 만들지 않는다.
6. `RUN_DIR`을 `os.mkdir(exist_ok=False)`로 만들고 manifest를 쓴다.
7. `attempt_started`를 append한다.

### 5.2 실행 중

- heartbeat는 기본 60초 간격, payload는 작게 유지한다.
- stdout/stderr는 `RUN_DIR/logs/`에 두고, outbox에는 경로와 SHA만 남긴다.
- outbox append 실패는 즉시 `attempt_failed`로 전이하고, 새 SWIFT 작업을 시작하지 않는다.
- DB 장애는 실행을 중단하지 않는다. sync worker만 `REMOTE_UNAVAILABLE`로 pending을 유지한다.

### 5.3 실행 후

- exit code, duration, snapshot count, manifest SHA, SHA256SUMS SHA를 `attempt_completed`/`attempt_failed`에 기록한다.
- 산출물은 `artifact_recorded`로 상대경로·SHA·크기·storage tier를 남긴다.
- Registry 상태와 manifest를 원자적으로 갱신한다.
- sync worker가 부모 row부터 순서대로 전송한다.

## 6. 재시작·복구

### 6.1 프로세스 중단

1. outbox lock을 잡고 partial tail을 복구한다.
2. Registry lock을 잡고 `running` attempt를 찾는다.
3. lock 파일의 `pid`, `boot_id`, `process_start_ticks`를 확인한다.
4. 같은 boot에서 process start ticks가 일치하고 프로세스가 살아 있으면 건드리지 않는다.
5. 그 외는 `STALE_LOCK`으로 판정하되, 프로세스를 kill하지 않는다.
6. 해당 attempt를 `interrupted`로 봉인하고 `attempt_failed` + `incident_opened`를 append한다.
7. SWIFT를 자동 재개하지 않는다. 새 attempt는 사용자 승인 또는 정책 승인 후 시작한다.

PID만으로 생존을 판단하지 않는다. PID 재사용을 막기 위해 Linux `/proc/<pid>/stat`의 start time과 boot ID를 함께 쓴다.

### 6.2 Registry 손상

- `RUN_REGISTRY.json`이 깨지면 `.last-good`을 우선 사용한다.
- last-good도 없으면 manifest와 outbox에서 재구성하되, 추정값은 `recovered=true`로 표시한다.
- 원본 손상 파일은 `registry/quarantine/`에 보존한다.
- `registry_recovered` 이벤트를 남긴다.

### 6.3 Outbox 손상

- partial tail은 5절의 quarantine/prefix 복구를 따른다.
- 내부 줄 손상은 자동 절단하지 않고 `OUTBOX_CORRUPT`로 중단한다.
- sync worker는 복구가 끝날 때까지 시작하지 않는다.

## 7. 실패 matrix

| 상황 | 감지 | 로컬 처리 | 원격 처리 | 금지 |
|---|---|---|---|---|
| Supabase down | timeout/5xx | 실행 계속, event pending | backoff | 로컬 기록 삭제 |
| DNS/TLS 실패 | client error | pending 유지 | retry | 원인 추정으로 dead-letter |
| 401/403 | HTTP 401/403 | dead-letter, incident | 즉시 중단 | key 출력 |
| schema mismatch | 400/404/422 | dead-letter | schema 합의 전 중단 | 자동 migration |
| unique 충돌 | 409 | `sync_conflict` | 수동 검토 | 기존 row 덮어쓰기 |
| outbox append 실패 | write/fsync error | 실행 전 거부, 실행 중 중단 | 없음 | 성공으로 간주 |
| partial tail | 마지막 `\n` 없음 | quarantine + prefix 복구 | 없음 | tail 삭제 |
| 내부 줄 손상 | JSON/hash/chain 오류 | `OUTBOX_CORRUPT` | sync 중단 | 자동 절단 |
| 프로세스 SIGKILL | stale lock | interrupted 봉인 | `attempt_failed` | 자동 재개 |
| 디스크 full | ENOSPC | 새 실행 거부, 증거 보존 | 없음 | 기존 파일 삭제 |
| RUN_DIR 충돌 | `os.mkdir` 실패 | 거부 | `path_guard_rejected` | `--force` |
| 기존 RUN 수정 시도 | Path Guard | 거부 | incident | 덮어쓰기 |
| clock skew | `occurred_utc` 역전 | `event_sequence`로 순서 | 그대로 기록 | 시각 보정으로 재작성 |
| remote replay 중복 | idempotency hit | synced 표시 | row 1개 | 중복 insert |

## 8. 단계별 구현 계획

### T14-P0: 계약 동결 (이번 작업)

- Host Profile, event envelope, Supabase interface 문서 확정.
- schema parse 검증.
- 코드·DB 변경 없음.
- Gate: 사용자 문서 검토.

### T14-P1: ID와 Profile loader

- UUIDv7 생성, `run_uid`/`attempt_uid`/`display_run_id` 분리. ULID와 UUIDv4 이하 버전은 새 기록에서 사용하지 않는다.
- Host Profile load/validate, 경로 해석.
- 하드코딩 `/home/soulm` 금지.
- 단위 시험: 형식, 중복, 잘못된 profile.
- Gate: 실제 profile 파일 생성 없이 fixture만.

### T14-P2: Outbox core

- append, `fsync`, chain, replay, sync state.
- partial tail quarantine, internal corruption 중단.
- 단위 시험: SIGKILL, partial write, duplicate, 64 KiB limit.
- Gate: 실제 `RUNS_ROOT` 사용 금지, temp scratch만.

### T14-P3: Registry/attempt 통합

- `run_reserved`, `attempt_started`, `attempt_completed/failed`.
- stale lock, interrupted 봉인.
- 기존 T8 Phase 3 회귀 17/17 + safety 16/16 유지.
- Gate: 실제 SWIFT 없이 fake runner.

### T14-P4: Mock Supabase sync

- PostgREST 규약을 따르는 mock server 또는 in-process fake.
- 부모→자식 순서, idempotency, backoff, dead-letter.
- DB down/401/schema mismatch/409 시험.
- Gate: 실제 Supabase 연결 금지.

### T14-P5: 실제 Supabase 연동 검토

- ChatGPT가 schema/RLS/unique constraint와 `t14_ingest_event` RPC를 적용한 뒤 PC별 host-scoped 제한 JWT로 연결한다. PC에 service-role key를 배포하지 않는다.
- 읽기 전용 dry-run, RPC 1건 ingest, 중복 replay 순서. Direct PostgREST upsert는 사용하지 않는다.
- Gate: 사용자·ChatGPT 승인, 실제 DB 변경은 ChatGPT 담당.

### T14-P6: WSL dry-run

- 실제 WSL에서 profile만 읽고, outbox/Registry를 별도 test root에 생성.
- 실제 SWIFT 계산 없이 fake runner.
- 기존 T4-1/T4-2 읽기 전용 hash 검증.
- Gate: 운영 적용 별도 승인.

## 9. 수용 기준

| ID | 기준 | 시험 |
|---|---|---|
| `A-T14-01` | 두 가상 host가 같은 display ID를 써도 run_uid가 다르다 | ID collision fixture |
| `A-T14-02` | Host Profile 없이 실행이 거부된다 | missing/invalid profile |
| `A-T14-03` | outbox append + fsync 후 event가 남는다 | 정상 append |
| `A-T14-04` | SIGKILL 후 partial tail이 quarantine되고 완전 event는 보존된다 | fault injection |
| `A-T14-05` | DB down에서 실행 완료 후 local event가 전부 pending이다 | mock 503 |
| `A-T14-06` | 같은 event 2회 replay 시 원격 row가 1개다 | mock ingest RPC |
| `A-T14-07` | 중단 attempt가 interrupted로 봉인되고 자동 재개되지 않는다 | stale lock |
| `A-T14-08` | 기존 RUN_DIR hash가 실행 전후 동일하다 | read-only tree hash |
| `A-T14-09` | symlink/`..`/기존 RUN 재사용이 거부된다 | path guard |
| `A-T14-10` | 401/schema mismatch가 dead-letter로 가고 원본은 남는다 | mock 401/422 |
| `A-T14-11` | `sync_state.json` 손실 후 pending이 재구성된다 | state 삭제 |
| `A-T14-12` | T8 Phase 2/3/safety 46/46가 유지된다 | clean clone |
| `A-T14-13` | event schema positive 4/4, negative 7/7; UUIDv4·ULID·idempotency 의미 불일치·hash 변조를 거부한다 | JSON Schema + 의미 검사 |
| `A-T14-14` | 문서·schema·Host Profile 경로가 일치한다 | consistency check |
| `A-T14-15` | JWT `host_id`가 없거나 event `host_id`와 다르면 원장 insert 전에 거부된다 | RPC auth fixture |
| `A-T14-16` | PC 역할은 RPC `EXECUTE`만 가능하고 table direct DML은 거부된다 | RLS/grant negative test |
| `A-T14-17` | PC runtime에 service-role key가 존재하지 않는다 | config/secret scan |

## 10. 보호 경계

- `RUNS_ROOT`는 Host Profile의 `runs_root`만 허용한다. `/home/soulm` 하드코딩은 시험 코드에서 금지한다.
- 기존 `DemoImpactRun3`, `DemoImpactRun4`, T4-1/T4-2 산출물은 읽기 전용이다.
- `RUN_DIR`은 `os.mkdir(exist_ok=False)`로만 만든다. `--force`, 빈 디렉터리 재사용, 완료 RUN 재사용 금지.
- Path Guard는 `realpath` 기준으로 `RUN_DIR.parent == RUNS_ROOT`를 확인하고, symlink·`..`·mount escape를 거부한다.
- outbox/Registry/incident는 `control_root` 아래에 두고 `RUNS_ROOT`와 분리한다.
- 대용량 HDF5/Restart/frame은 DB에 넣지 않는다. 원격에는 상대경로·SHA·크기만 둔다.
- 렌더 출력은 `windows.render_root`/`final_video_root`에 두고 과학 원본과 분리한다.
- 기존 과학 원본은 이동·압축·삭제하지 않는다. 검증은 읽기 전용 hash만 한다.
- 비밀키는 profile, manifest, event payload, 로그에 넣지 않는다.

## 11. Supabase 담당과의 경계

Manus 담당:

- 로컬 outbox/Registry/Recovery/Sync client 계약과 시험
- event payload와 idempotency 규칙
- mock Supabase 시험

ChatGPT 담당:

- 실제 Supabase schema, PK/FK/unique, index, RLS
- host-scoped JWT claim, anon public key, service-role 서버 전용 권한 분리
- migration 적용과 rollback
- 실제 DB에서의 단일 RPC ingest·중복 replay·host mismatch 거부 확인

Manus는 이번 작업에서 Supabase에 연결하지 않는다. 실제 endpoint/key를 문서에 쓰지 않는다.

## 12. 승인 Gate

1. 이 계획·event contract·Supabase interface 문서 승인.
2. T14-P1/P2 코드 착수 승인.
3. 실제 Host Profile 생성 승인.
4. 실제 `RUNS_ROOT`/Registry 생성 승인.
5. ChatGPT schema/RLS 적용 완료 통보.
6. 실제 Supabase dry-run 승인.
7. WSL 운영 적용·실제 SWIFT 실행 별도 승인.

## 13. 이번 작업에서 하지 않는 것

- 실제 outbox/Registry/RUNS_ROOT 생성
- 실제 SWIFT 계산
- 실제 WSL 운영 코드 적용
- Supabase 연결·schema 변경·row 변경
- 기존 T4-1/T4-2 데이터 수정·이동·삭제
- master commit/push

## 14. 2026-12-13 B3-B6 격리 구현 상태

상태: **B3-B6 prototype PASS (sandbox only). 운영 적용 DEFERRED.**

| 단계 | 구현 | 시험 | 판정 |
|---|---|---|---|
| T14-P1 ID/Profile | `GPT/scripts/t8/t14/ids.py`, `profile.py` | B3 12/12 | PASS (fixture only) |
| T14-P2 Outbox/SQLite | `events.py`, `sqlite_store.py` | B4 25/25 | PASS (sandbox only) |
| T14-P3 attempt 통합 후보 | `start_attempt`, `complete_attempt`, `fail_attempt`, `recover_after_crash` | B4-06/16/17 | PASS (fake process only) |
| T14-P4 fake sync | `sync.py`, `FakeSupabase` | F09/F10/F15 | PASS (in-process fake) |
| Fault injection | `tests/fault_child.py`, `tests/run_t14_runtime_tests.py` | 15/15 | PASS |
| T14-P2/P4 정합성 보강 | `state.py`, `events.py`, `sqlite_store.py`, `sync.py` | B5 20/20 | PASS (sandbox only) |
| T14-P3/P6 Runner 연결 | `runner.py`, `tests/run_t14_b6_tests.py` | B6 12/12 | PASS (fake process only) |

신규 시험 합계는 **52/52 + B5 20/20 + B6 12/12**이다. 기존 T8 **46/46**, T14 **11/11**은 별도 회귀로 유지한다.

### 14.1 B5: 정합성·동기화 보강

- `state.py`가 run/attempt/sync 상태 집합과 전이표를 공유한다.
- 예약 소유자 PID/boot/start ticks/token/lease를 기록하고, recovery는 live/unknown 소유자나 유효 lease를 건드리지 않는다.
- prepared attempt는 process 시작 전 `starting`으로 남으며, 소유자가 dead이고 lease가 만료된 경우에만 `failed_before_start`로 봉인한다.
- process 시작 후 attempt 기록 전 중단은 `PROCESS_STARTING.json` evidence로 복구한다. live는 누락 `attempt_started`를 채택하고, dead는 `interrupted`, 판정 불가면 `unknown`/quarantine이다. 자동 kill/restart는 없다.
- 같은 attempt의 두 번째 `attempt_started`는 `ATTEMPT_ALREADY_STARTED`로 거부한다. 다른 attempt의 늦은 start는 `attempt_no`가 현재보다 낮거나 같으면 late로만 기록하고, 더 높은 번호는 새 attempt로 채택한다.
- FakeSupabase는 event_id/canonical bytes/idempotency/scope sequence/host ownership을 검증하고, `local_only`를 거부한다. SyncWorker는 local chain preflight, local_only 제외, next_retry_utc gate, response-loss duplicate를 구현한다.

### 14.2 B6: Runner 연결과 crash window

`runner.py`는 durable reservation → 새 RUN_DIR → input/`RUN_MANIFEST.json` → reservation preparing → prepared attempt → fake process → `PROCESS_STARTING.json` → PID/boot/start ticks 확인 → `attempt_started`/running → fake process 종료 → `SHA256SUMS`/artifact → `attempt_completed` 순서를 강제한다. Artifact를 completion event보다 먼저 기록해 완료 직후 crash에서도 증거가 남는다. `tests/run_t14_b6_tests.py`는 reservation 직후, RUN_DIR 직후, manifest/prepare 직후, process 시작 직후(live/dead), running 중 finish 직전, 완료 event 직후, 정상 준비 중 recovery, abort, 기존 RUN_DIR/과학 원본 보호를 시험한다.

WSL dry-run 스크립트 `tests/t14_wsl_dryrun.py`는 `/tmp` 아래의 새 디렉터리에서만 fixture + fake runner를 실행한다. 실제 WSL ext4 시험은 별도 승인 후 수행하며, 운영 Host Profile/Registry/RUNS_ROOT는 만들지 않는다.

이번 구현은 다음을 하지 않았다.

- 실제 Host Profile 파일 생성
- 실제 운영 `RUNS_ROOT`/Registry 생성
- 실제 SWIFT 실행
- 실제 WSL ext4 적용
- 실제 Supabase 연결·schema·row 변경
- master merge 또는 T8/T14 완료 선언

상세 설계·남은 결함은 `GPT/docs/T14_RUNTIME_PROTOTYPE_DESIGN.md`와 `GPT/docs/T14_OUTBOX_STORAGE_DECISION.md` 9절에 기록한다.
