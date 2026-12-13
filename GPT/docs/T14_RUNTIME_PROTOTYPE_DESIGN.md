# T14 B3-B7.1 Local-First Runtime Prototype 설계·판정

작성: 2026-12-13 (KST)

상태: **격리 Sandbox 프로토타입 검증 완료. 운영 채택은 DEFERRED.**

관련: `T14_LOCAL_FIRST_IMPLEMENTATION_PLAN.md`, `T14_OUTBOX_EVENT_CONTRACT.md`, `T14_OUTBOX_STORAGE_DECISION.md`, `T8_MULTI_PC_CONTRACT.md`

## 1. 결론

B3(ID/Profile runtime), B4(SQLite Registry+Outbox), B5(정합성·동기화 보강), B6(Runner 연결·crash window), B7(launch ambiguity hardening), B7.1(launch cleanup·running gate 보완)을 `GPT/scripts/t8/t14/`에 격리 구현했다. 시험은 **B3 12/12 + B4 25/25 + Fault 15/15 = 52/52**, **B5 20/20**, **B6 12/12**, **B7 17/17**로 분리 집계한다. 기존 T8 clean-clone **46/46**, T14 schema **11/11**도 유지됐다.

판정은 다음 두 단계로 나눈다.

| 판정 | 결과 | 의미 |
|---|---|---|
| B3-B7.1 prototype acceptance | **PASS (sandbox only)** | 52 + 20 + 12 + 17개 격리 시험 통과. 후속 운영 통합의 기술 후보로 채택 가능 |
| Operational adoption | **DEFERRED** | 실제 WSL ext4, 실제 Host Profile, 운영 Registry/RUNS_ROOT, 실제 SWIFT, 실제 Supabase 검증 전에는 채택 선언 불가 |

SQLite는 이번 시험 범위에서 **채택 가능한 후보**다. 다만 “SQLite를 운영 Registry로 즉시 전환”하는 결정은 아니다. 기존 JSONL v1.0 계약과 역사 증거는 그대로 보존하고, 새 실행부터 적용할 versioned migration path가 필요하다.

## 2. B3: ID와 Host Profile

### 2.1 UUIDv7

- `run_uid`, `attempt_uid`, `event_id`는 모두 RFC 9562 UUIDv7만 허용한다.
- `display_run_id`는 사람이 읽는 표시명이며 전역 유일성 키가 아니다.
- UUIDv4, ULID, 대문자/비정규 형식은 새 기록에서 거부한다.
- 같은 `display_run_id`가 두 PC에서 만들어져도 `run_uid`가 다르면 별도 실행이다.
- 기존 UID/legacy 기록을 자동으로 새 UUID로 바꾸지 않는다.
- Python 3.10+를 요구한다. 실제 Python 3.12.3에서 시험했고, 기존 SWIFT venv는 변경하지 않았다.

### 2.2 Host Profile

- v1.0 schema는 역사 호환을 위해 유지한다.
- v1.1 schema `GPT/scripts/t8/schemas/T8_HOST_PROFILE_SCHEMA_V2.json`은 `os=windows-wsl2`일 때만 Windows block을 요구하고, `os=linux`에서는 생략을 허용한다.
- 로더는 JSON Schema가 표현하지 못하는 다음을 추가로 검증한다.
  - `control_root`와 `runs_root`는 절대 POSIX 경로다.
  - `runs_root`는 `control_root`의 strict descendant다.
  - `registry_path`, `outbox_path`는 `control_root` 안에 있고 `runs_root` 밖에 있다.
  - 기존 경로 component에 symlink가 있으면 거부한다.
  - `..`, NUL, Windows drive path를 POSIX 필드에서 거부한다.
  - `sqlite_path`는 `control_root` 안, `runs_root` 밖이어야 한다.
  - protected science root와 `RUN_DIR`이 겹치면 거부한다.
- `RUN_DIR`은 `RUNS_ROOT`의 direct child여야 하고, 기존 디렉터리·symlink·protected root와 겹치면 거부한다.
- `windows.render_root`와 `windows.final_video_root`는 `windows.data_root`의 strict child여야 한다. 드라이브가 다르거나 `data_root` 밖이면 거부한다.
- 실제 Host Profile 파일은 만들지 않는다. 시험은 fixture dict만 사용한다.

## 3. B4: SQLite Registry+Outbox

### 3.1 저장 구조

단일 SQLite 파일에 다음 논리 테이블을 둔다.

| 테이블 | 역할 |
|---|---|
| `schema_meta` | schema version |
| `hosts` | host_id, label, role, OS, profile SHA |
| `runs` | `run_uid` PK, display ID, host, stage/body, status, run_dir_relpath |
| `run_attempts` | `attempt_uid` PK, run FK, attempt_no, status, PID/boot/start ticks |
| `event_sequences` | `(run_uid, attempt_scope)`별 next sequence |
| `outbox_events` | immutable event, canonical bytes, hash chain |
| `sync_state` | event별 pending/retry/synced/dead_letter |
| `reservations` | token, reserved/committed/abandoned |
| `incidents` | 장애·복구·정합성 사건 |
| `quarantine_events` | event ID/idempotency/sequence 충돌 원문 |
| `legacy_registry`, `legacy_jsonl`, `legacy_runs` | 기존 JSON/JSONL 원문·SHA 보존 |

PRAGMA는 `journal_mode=WAL`, `synchronous=FULL`, `foreign_keys=ON`, `busy_timeout=5000`을 사용한다.

### 3.2 단일 transaction 예약

`reserve_run()`은 `BEGIN IMMEDIATE` 안에서 다음을 함께 수행한다.

1. host 존재 확인
2. `run_uid`/`display_run_id` 충돌 확인
3. `runs` insert
4. `reservations` insert
5. `run_reserved` outbox event insert
6. `sync_state=pending` insert

어느 단계든 실패하면 전부 rollback한다. 따라서 “Registry insert 성공, event insert 실패” 상태는 남지 않는다.

`start_attempt()`는 reservation이 `committed` 상태일 때만 허용한다. commit 전 process start는 `RESERVATION_NOT_COMMITTED`로 거부한다. 단, RUN_DIR의 실제 존재 여부는 호출자(runner)가 보장해야 하며, 이 prototype은 DB 상태만 검증한다.
같은 reservation token으로 `commit_reservation()`을 다시 호출하면 idempotent하게 기존 `committed` 상태를 반환한다. 다른 token은 `RESERVATION_TOKEN_MISMATCH`로 거부한다.

### 3.3 Event 불변성과 중복

- `outbox_events`에는 UPDATE/DELETE를 막는 trigger가 있다.
- 같은 `event_id` + 같은 canonical bytes는 정상 duplicate로 기존 event를 반환한다.
- 같은 `event_id` + 다른 payload는 `OUTBOX_EVENT_ID_CONFLICT`로 quarantine한다.
- 같은 `idempotency_key` + 다른 event는 `IDEMPOTENCY_CONFLICT`로 quarantine한다.
- 같은 `(run_uid, attempt_scope, event_sequence)`에서 event_type만 다른 경우 `EVENT_SEQUENCE_CONFLICT`로 거부한다.
- event의 `run_uid`는 존재하는 run이어야 하고, `host_id`·`display_run_id`는 그 run과 일치해야 한다. `attempt_uid`가 있으면 같은 run에 속해야 하며, 아니면 `EVENT_HOST_MISMATCH`/`EVENT_DISPLAY_ID_MISMATCH`/`EVENT_ATTEMPT_SCOPE_MISMATCH`로 거부한다.
- `record_sha256`은 `record_sha256`을 제외한 canonical JSON의 SHA-256이다. `prev_record_sha256` chain을 매 replay마다 재검증한다.
- event line 최대 64 KiB, finite JSON number, SHA 형식, 상대경로, payload 타입·범위를 검증한다.

### 3.4 Sequence 범위

- run-level event는 `attempt_scope='none'`에서 1부터 증가한다.
- attempt-level event는 `attempt_uid` scope에서 별도로 1부터 증가한다.
- `idempotency_key`는 `run_uid`, `attempt_uid|none`, `event_type`, `event_sequence`를 모두 포함한다.
- `occurred_utc`가 과거로 역행해도 `event_sequence`가 순서를 결정한다. 시각 보정으로 기존 event를 재작성하지 않는다.

### 3.5 Crash window와 복구

SQLite transaction은 DB 내부만 원자적이다. 다음 외부 단계는 별도 상태로 표현한다.

| 시점 | 남는 상태 | 복구 판정 |
|---|---|---|
| transaction 시작 전 SIGKILL | 없음 | 재시도 가능 |
| `runs` insert 후 event insert 전 SIGKILL | rollback | 없음 |
| event insert 후 commit 전 SIGKILL | rollback | 없음 |
| commit 후 `RUN_DIR` 생성 전 SIGKILL | run=`reserved`, reservation=`reserved` | `RESERVATION_NOT_COMMITTED`로 abandon |
| `RUN_DIR` 생성 후 process start 전 SIGKILL | run=`reserved`, reservation=`committed` | `PROCESS_NOT_STARTED` / `failed_before_start` |
| `attempt_started` 후 process 사망 | attempt=`running`, PID stale | `RUN_INTERRUPTED`로 seal, 자동 재개 없음 |
| 같은 boot/PID/start ticks가 살아 있음 | attempt=`running` | `LIVE_PROCESS_NOT_KILLED`, 자동 kill 없음 |

`recover_after_crash()`는 어떤 경우에도 SWIFT를 kill하거나 restart하지 않는다.

### 3.6 기록 저장 실패

- 새 실행 예약 중 event/commit 실패: fail-closed. `RUN_DIR`을 만들지 않는다.
- 실행 중 기록 실패: `record_runtime_failure()`가 incident를 시도하고, DB가 실패하면 `diagnostics/runtime_failure_<uuid>.json`을 남긴다. 프로세스를 자동 kill하지 않는다.
- `fsync`/durable commit 이전 데이터 보존은 보장하지 않는다. 이 경계는 문서와 시험(F03/F06/B4-24)에 명시했다.

### 3.7 Sync

- `FakeSupabase`는 `run_reserved` → `attempt_started` → 나머지 event 순서를 강제한다.
- `SyncWorker`는 pending/retry event를 replay하고 성공 시 `synced`, 네트워크 실패 시 `retry`, 영구 충돌 시 `dead_letter`로 기록한다.
- 같은 event를 두 번 보내도 adapter의 `idempotency_key` index 때문에 원격 row는 1개다.
- remote commit 후 response loss가 나면 local은 retry로 남고, 다음 replay는 duplicate로 처리되어 최종 `synced`가 된다.
- 실제 Supabase endpoint/key에는 접속하지 않는다.
- B5부터 `event_id`/canonical bytes/idempotency/scope sequence/host ownership을 모두 검증하고, `local_only`는 원격 후보에서 제외한다.
- 원격 전송 전 로컬 outbox 전체 chain을 검증한다. `local_only` 생략·다중 host 때문에 원격 chain이 비연속일 수 있으므로 원격에는 chain 연속성을 강제하지 않는다.
- `next_retry_utc`가 있으면 그 이전에는 재전송하지 않는다. B5 시험은 명시적 backoff schedule로 due-time gate를 검증한다.

### 3.8 Backup/restore와 legacy 보존

- `backup_to()`는 SQLite backup API를 사용하고 `integrity_check`를 수행한다.
- `restore_from()`은 새 target에만 복원하며, target이 이미 있으면 거부한다.
- 기존 JSON Registry는 raw bytes/SHA 그대로 `legacy_registry`에 보존하고, `export_registry_json(legacy_compatible=True)`로 바이트 동일 export가 가능하다.
- 기존 JSONL은 line raw bytes/SHA 그대로 `legacy_jsonl`에 보존하고, `export_legacy_jsonl()`로 바이트 동일 export가 가능하다.
- 같은 legacy 파일을 다시 import하면 동일 bytes/SHA는 idempotent하게 통과하고, bytes가 달라지면 `LEGACY_REGISTRY_CONFLICT`/`LEGACY_JSONL_CONFLICT`로 거부한다. 기존 증거를 덮어쓰지 않는다.
- 새 event의 JSONL export는 canonical bytes + newline 순서다.

### 3.9 B7: durable launch intent와 launch ambiguity

B6까지의 launch 순서는 `launcher.launch()` → `PROCESS_STARTING.json` → `attempt_started`였다. launch 직후 evidence write 전에 runner가 죽으면, 실제 child가 살아 있어도 DB에는 `starting` attempt만 남는다. 기존 recovery는 이를 `failed_before_start`로 seal할 수 있었고, 실제 WSL B5-09 결과에서 `child_alive=true`인데도 `sealed_before_start`가 나와 이 결함이 확인됐다.

B7은 다음 순서로 바꾼다.

1. `LAUNCH_INTENT.json`을 원자적으로 쓰고, 같은 내용의 `launch_intent_utc`, `launch_intent_sha256`, `launch_nonce`를 SQLite `run_attempts`에 commit한다.
2. 그 뒤에만 child를 생성한다.
3. child는 computation 전에 `PROCESS_REGISTRATION.json`에 PID, boot ID, start ticks, run/attempt, nonce, token SHA-256, command SHA-256을 원자적으로 기록하고 `LAUNCH_GO` gate에서 대기한다.
4. parent는 registration을 검증하고 `PROCESS_STARTING.json`을 쓴 뒤 `attempt_started`를 commit한다.
5. commit 후 `LAUNCH_GO`를 열어 child가 computation에 들어가게 한다.

복구 판정은 다음과 같다.

| 관찰 상태 | 판정 | 자동 kill/restart |
|---|---|---|
| launch intent 없음, process evidence 없음 | `failed_before_start` | 없음 |
| launch intent 있음, PID/evidence/scan 없음 | attempt=`unknown`, run=`quarantined` | 없음 |
| launch intent + registration/`PROCESS_STARTING`/proc scan, live | `attempt_started` 재구성, run=`running` | 없음 |
| launch intent + recorded PID dead | attempt=`interrupted`, run=`interrupted` | 없음 |
| recorded PID/boot/ticks를 검증할 수 없음 | attempt=`unknown`, run=`quarantined` | 없음 |
| running, `LAUNCH_GO` 없음, live identity 검증됨 | gate 1회 공개, run=`running` 유지 | 없음 |
| running, `LAUNCH_GO` 없음, live identity 불확실 | attempt=`unknown`, run=`quarantined`, gate 없음 | 없음 |
| `/proc` scan 일치 process가 2개 이상 | attempt=`unknown`, run=`quarantined` | 없음 |
| `LAUNCH_GO`가 이미 존재 | 재기록 없음, 기존 gate 유지 | 없음 |
| run이 `quarantined` | 재예약·추가 attempt 거부 | 없음 |

`PROCESS_REGISTRATION.json`이 없어도 child argv의 run/attempt/nonce가 일치하는 live process를 `/proc`에서 찾으면 채택한다. 이 scan은 Linux/WSL 전용이며, 같은 사용자 권한의 cmdline 위조 가능성은 남는다. 따라서 nonce·run·attempt 세 값이 모두 일치할 때만 채택하고, 불확실하면 quarantine한다.

#### B7.1: PID-only cleanup, running gate window, multi-match ambiguity

B7.1은 B7 commit `9811bed107730ca09a4eef98c12e308da97903c3` 리뷰에서 확인된 세 결함을 보완한다.

1. **PID-only cleanup 제거.** B7-11은 `/proc/<pid>` 존재 여부만 보고 `SIGKILL`을 보냈다. B7.1은 `terminate_verified_process()`를 사용해 PID, boot ID, process start ticks, run/attempt/nonce, child argv, `T14_TOKEN_SHA256`, `T14_COMMAND_SHA256`을 검증한다. Linux에서는 `pidfd_open()` + `signal.pidfd_send_signal()`로 신호를 보내며, 신원이 불확실하거나 pidfd를 사용할 수 없으면 임의 PID에 신호를 보내지 않는다. 직접 소유한 `Popen` child만 pidfd 미지원 시 명시적 fallback을 사용한다.
2. **running commit 직후 crash window 보완.** `start_prepared_attempt()`가 SQLite `running`을 commit한 직후, `LAUNCH_GO` 생성 전에 runner가 죽을 수 있다. B7.1은 `running` attempt도 reconciliation 대상으로 삼는다. gate가 없고 기록된 PID/boot/ticks가 live이며 launch identity가 검증되면 gate를 한 번만 공개한다. live이지만 신원이 불확실하면 gate를 열지 않고 attempt=`unknown`, run=`quarantined`로 전환한다. process가 dead/unknown이면 gate를 만들지 않고 store recovery가 `interrupted`로 seal한다. `start_prepared_attempt()`를 다시 호출하거나 새 attempt를 만들지 않는다.
3. **복수 `/proc` 일치 격리.** `_discover_launch_process()`는 일치 process를 모두 수집한다. 2개 이상이면 첫 번째 PID를 채택하지 않고 `PROCESS_LAUNCH_AMBIGUOUS_MULTIPLE`로 quarantine하며 gate를 열지 않는다. 1개일 때만 durable identity를 재검증한 뒤 채택한다.

gate는 `_create_gate_once()`가 임시 파일을 fsync한 뒤 hard-link로 공개한다. 기존 gate가 있으면 덮어쓰지 않으므로 중복 gate 공개와 중복 실행 승인이 발생하지 않는다. `quarantine_attempt()`는 live process를 kill하지 않고, run=`quarantined`, attempt=`unknown`, incident를 한 transaction에 기록한다.

B7.1 신규 시험은 B7-13~B7-17이다. B7-13은 신원 불일치 PID에 신호를 보내지 않는지, B7-14는 running+gate 누락을 검증 후 1회만 해제하는지, B7-15는 검증 불가 running process를 gate 없이 quarantine하는지, B7-16은 복수 `/proc` 일치를 첫 PID 채택 없이 quarantine하는지, B7-17은 gate 공개가 idempotent한지 확인한다.

#### B5-09 역사 기준과 B7 새 기준

| 구분 | fixture | 기대 결과 | 의미 |
|---|---|---|---|
| B5-09 역사 기준 | launch intent를 기록하지 않은 직접 store fixture | `failed_before_start` | “launch 결정 자체가 durable하지 않았다”는 증거 |
| B7 새 기준 | launch intent를 기록한 뒤 process/evidence가 불확실 | attempt=`unknown`, run=`quarantined` | “시작하지 않았다”는 증거가 아니라 “시작 여부를 모른다”는 상태 |

B5-09의 역사 결과와 시험 코드는 변경하지 않는다. B7은 별도 시험 파일에서 새 기준을 검증한다. 이 차이는 판정 기준의 변경이지 역사 결과의 소급 수정이 아니다.

## 4. 시험 결과

| 그룹 | 결과 | 범위 |
|---|---:|---|
| B3 | **12/12 PASS** | UUIDv7, ID 분리, Host Profile v1.0/v1.1, path escape, symlink, control/RUNS_ROOT 분리, protected root |
| B4 | **25/25 PASS** | transaction, immutable event, duplicate/quarantine, sequence, hash chain, finite JSON, sync state, replay order, recovery, diagnostics, backup/restore, legacy export, clock regression |
| Fault | **15/15 PASS** | SIGKILL 5종, ENOSPC/fsync, multi-writer, UID/idempotency collision, duplicate send, network failure, WAL/backup, profile escape, science original, clock regression, response loss |
| B5 | **20/20 PASS** | remote event_id/idempotency/scope/host conflict, local_only, chain preflight, owner/lease recovery guard, prepared attempt, live/unknown PID, late attempt/start, retry due-time, response-loss duplicate, runtime↔schema cross-check |
| B6 | **12/12 PASS** | durable reservation → RUN_DIR → manifest/input → prepared attempt → fake process → PID/boot/ticks → running → finish/abort → artifact, completion artifact durability, crash windows, no auto-kill/restart |
| B7 | **17/17 PASS** | 기존 B7-01~B7-12 (launch intent 전/후 crash, process 생성 전/후, evidence 전/후, handshake adoption, unregistered live process, PID unknown, concurrent recovery, repeated recovery, remote projection, real SIGKILL, normal exit) + B7.1 B7-13~B7-17 (verified pidfd cleanup, running gate recovery, unverified running quarantine, multi-match quarantine, exclusive gate) |
| 기존 T8 | **46/46 PASS** | Phase 2 13/13 + Phase 3 17/17 + Safety 16/16 |
| 기존 T14 | **11/11 PASS** | positive 4/4 + negative 7/7 |

증거: `GPT/evidence/T8_2026-12-13/T14_RUNTIME_RESULTS.json`, `GPT/evidence/T8_2026-12-13/B7/`, `GPT/evidence/T8_2026-12-13/B7_1/`.

## 5. 남은 결함·한계

1. 실제 WSL ext4에서 multi-process stress를 수행하지 않았다. 4-writer sandbox 시험만 통과했다.
2. 실제 Host Profile 파일을 만들지 않았다. v1.1 loader는 fixture 시험만 통과했다.
3. 실제 SWIFT binary를 실행하지 않았다. fake child만 사용했다.
4. 실제 Supabase RPC/schema/RLS와 연결하지 않았다. fake adapter만 사용했다.
5. SQLite DB encryption, backup rotation, WAL checkpoint 정책은 구현하지 않았다.
6. JSON Registry → SQLite migration은 read/import/export prototype만 있고, 운영 cutover/rollback 절차는 없다.
7. event payload 전체를 JSON Schema로 재검증하지 않고, `events.py`의 의미 검증과 기존 T14 schema 시험을 병행한다.
8. `sync_state` orphan은 보존 테이블에 기록하지만, 운영자 UI/알림은 없다.
9. remote replay의 run 단위 병렬화는 구현하지 않았다. 단일 worker 순차 replay만 시험했다.
10. `attempt_started`의 `boot_id`/`process_start_ticks`는 Linux `/proc` 기반이다. Windows/WSL 재부팅 경계는 실제 WSL에서 추가 검증이 필요하다.
11. `start_attempt()`는 reservation commit만 확인하고 RUN_DIR 존재·manifest 기록은 호출자 책임으로 둔다. B6 `Runner`는 `prepare_run()`에서 RUN_DIR/manifest를 먼저 만들고 `prepare_attempt()`/`launch_prepared()`로 순서를 강제하지만, 실제 T8 runner 연결은 아직 별도 통합 작업이다.
12. B7.1은 PID-only cleanup, running commit 직후 gate 누락, 복수 `/proc` 일치의 첫 PID 채택을 보완했다. 다만 process 생성과 child registration 사이의 아주 짧은 구간, 실제 WSL ext4 전원 손실·fsync 순서, `/proc/<pid>/environ` 권한, hard-link를 지원하지 않는 파일시스템은 아직 실증되지 않았다. 운영 채택 전 실제 WSL ext4에서 별도 시험이 필요하다.
13. FakeSupabase는 실제 PostgreSQL unique constraint/transaction을 대체하지 않는다. `event_id`, idempotency, scope sequence, host ownership을 실제 schema에서도 unique/FK/trigger로 강제해야 한다.
14. B5/B6는 sandbox fake process만 사용했다. 실제 SWIFT process group, signal, exit code, HDF5 writer, restart 파일은 시험하지 않았다.
15. `RUN_SUMMARY.json`은 completion event 전에는 `completion_pending`, event 후에는 `completed`로 원자 교체된다. `after_complete` crash에서는 summary가 `completion_pending`으로 남을 수 있으므로 DB event를 정본으로 삼고, summary만으로 완료를 판정하지 않는다.
16. 늦은 `attempt_started`는 같은 attempt면 `ATTEMPT_ALREADY_STARTED`, 다른 attempt면 `attempt_no` 비교로 late 여부를 판정한다. 다만 여러 host가 같은 run에 동시에 attempt를 만들지 못하도록 하는 전역 attempt_no 할당은 아직 로컬 transaction 범위다.
17. `PROCESS_STARTING.json`에는 기존 계약대로 reservation token 원문이 남는다. B7 registration은 token SHA-256만 기록하지만, `PROCESS_STARTING.json`의 token 원문 제거는 기존 B5/B6 evidence 계약을 바꾸므로 별도 승인·migration이 필요하다.
18. `/proc` scan은 Linux/WSL 전용이다. Windows native 또는 권한이 제한된 환경에서는 registration/evidence가 없을 때 `unknown`/`quarantined`로 남는다.
19. `terminate_verified_process()`는 handshake child의 `/proc/<pid>/environ`을 읽어 token/command hash를 검증한다. 권한 제한으로 environ을 읽을 수 없으면 신호를 보내지 않는다. 이는 안전 우선 실패지만, 운영에서는 종료되지 않은 child가 handshake timeout까지 남을 수 있다.
20. `pidfd_open()` 또는 `signal.pidfd_send_signal()`이 없는 Python/Linux에서는 helper가 신호를 보내지 않는다. 직접 소유한 `Popen` child만 명시적 fallback을 사용한다. 실제 WSL Python 버전에서 pidfd API 존재를 사전 확인해야 한다.
21. `/proc` cmdline/environ 검증은 process가 살아 있는 동안 읽는 시점의 스냅샷이다. 검증과 gate 공개 사이의 PID 재사용은 boot ID와 start ticks로 차단하지만, 같은 사용자 권한의 악의적 process가 argv/environ을 위조할 수 있는 위협 모델은 별도 보안 검토가 필요하다.

## 6. 운영 채택 권고

권고 순서는 다음과 같다.

1. B5/B6 commit을 `t8/phase3-safety-v2` 개발 브랜치에 B3/B4와 분리해 보존한다.
2. Draft PR #23에서 ChatGPT가 schema/RPC/RLS 관점 검토를 한다.
3. 실제 WSL ext4에서 Host Profile fixture + fake runner로 T14-P6 dry-run을 수행한다. 스크립트는 `tests/t14_wsl_dryrun.py`이며, 실제 실행은 별도 승인 후다.
4. 실제 Supabase는 ChatGPT가 schema/RLS/unique constraint를 적용한 뒤 read-only dry-run부터 시작한다.
5. 그 뒤에만 운영 Registry/RUNS_ROOT 전환을 별도 승인한다.

이번 판정은 T8/T14 완료 선언이 아니다. T8과 T14는 계속 **OPEN**이다.
