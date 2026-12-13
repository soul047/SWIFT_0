# T8/T11 다중 PC 프로필·전역 ID·데이터 계약

작성: 2026-12-12 (KST)  
상태: **설계 계약 초안. 구현·운영 적용 아님.**  
관련: T8, T11, T14, `T8_OPEN_DECISIONS.md`, `PLATFORM_REBASELINE_2026-12-04.md`

## 1. 결론

민후 PC와 부모 PC는 같은 GitHub 코드를 사용하되, 실행 환경은 **Host Profile**로 분리한다. 실행 기록의 전역 고유성은 표시용 `display_run_id`와 별도로 `run_uid`/`attempt_uid`를 사용해 보장한다. 로컬 WSL ext4는 실행 제어와 outbox의 source of truth이고, Supabase는 중앙 장부다. 두 계층은 같은 ID와 event contract를 공유한다.

이 문서는 T8 코드 통합과 T14 Supabase 구현 사이의 계약이다. 실제 profile 파일 생성, Registry/RUNS_ROOT 생성, Supabase schema 변경, SWIFT 실행은 별도 승인 전 수행하지 않는다.

## 2. 호스트 토폴로지

| 항목 | 민후 PC (Profile A) | 부모 PC (Profile B) |
|---|---|---|
| 역할 | 교육·소규모 impact/settling 시험 | 운영 impact/settling, 렌더링 |
| WSL 제어 루트 | `/home/<user>/SWIFT_0_runtime` | `/home/<user>/SWIFT_0_runtime` |
| 과학 원본 | WSL ext4 유지 | WSL ext4 유지 |
| Windows 데이터 루트 | `D:\SWIFT_DATA` | `D:\SWIFT_DATA` |
| SWIFT binary | profile별 impact/settling 경로 | profile별 impact/settling 경로 |
| Python/EOS | profile별 venv·EOS 경로 | profile별 venv·EOS 경로 |
| CPU/RAM 한도 | 낮은 thread/memory | 높은 thread/memory |
| Viewer port | 충돌 회피 port | 충돌 회피 port |
| Render backend | CPU 또는 제한 GPU | GPU 우선 |
| GPU 역할 | 렌더링 보조 | SWIFT 물리 계산과 렌더링을 별도 job으로 분리 |

공통 원칙은 다음과 같다.

- 코드 경로와 데이터 경로를 분리한다. 코드는 GitHub clone, 데이터는 `RUNS_ROOT`.
- WSL ext4에는 lock, reservation, local Registry, outbox, 작은 manifest를 둔다.
- `D:\SWIFT_DATA`에는 대용량 staging, render work, 최종 MP4, 실패 증거를 둔다.
- 과학 원본 HDF5/Restart는 WSL ext4에 유지하고 D:로 자동 이전하지 않는다.
- 같은 D: volume의 다른 폴더는 독립 백업이 아니다. 독립 Archive는 T13에서 검증한다.
- GPU는 “렌더링 GPU”와 “SWIFT 물리 계산 GPU”를 같은 자원으로 가정하지 않는다.

## 3. Host Profile 계약

Profile 파일은 JSON이며, schema는 `GPT/scripts/t8/schemas/T8_HOST_PROFILE_SCHEMA.json`이다. 예시는 다음과 같다.

```json
{
  "schema_version": "1.0",
  "host_id": "host-minho-01",
  "host_label": "민후 PC",
  "role": "education",
  "os": "windows-wsl2",
  "wsl": {
    "distro": "Ubuntu",
    "control_root": "/home/minho/SWIFT_0_runtime",
    "runs_root": "/home/minho/SWIFT_0_runtime/runs",
    "registry_path": "/home/minho/SWIFT_0_runtime/registry/RUN_REGISTRY.json",
    "outbox_path": "/home/minho/SWIFT_0_runtime/outbox/events.jsonl"
  },
  "windows": {
    "data_root": "D:\\SWIFT_DATA",
    "render_root": "D:\\SWIFT_DATA\\render",
    "final_video_root": "D:\\SWIFT_DATA\\final"
  },
  "swift": {
    "impact_binary": "/home/minho/SWIFT/bin/swift",
    "settling_binary": "/home/minho/SWIFT-settling-build/bin/swift",
    "python": "/home/minho/venvs/swift/bin/python",
    "eos_path": "/home/minho/SWIFT/eos"
  },
  "resources": {
    "cpu_threads": 4,
    "memory_limit_gib": 8,
    "viewer_port": 8501
  },
  "render": {
    "backend": "cpu",
    "gpu_device": null,
    "width": 1920,
    "height": 1080,
    "fps": 30
  },
  "gpu": {
    "physics_device": null,
    "render_device": null,
    "shared": false
  }
}
```

Profile 검증 규칙은 다음과 같다.

- `host_id`는 영구 고유값이며 재설치 후에도 바뀌지 않는다. hostname을 그대로 쓰지 않는다.
- `control_root`와 `runs_root`는 WSL ext4 절대경로다.
- `data_root`는 Windows 드라이브 절대경로다. WSL에서는 `/mnt/d/...`로 변환해 사용한다.
- `impact_binary`와 `settling_binary`는 서로 다른 빌드일 수 있다.
- `viewer_port`는 PC별로 달라야 한다.
- `gpu.physics_device`와 `gpu.render_device`는 별도 필드다. 같은 GPU를 쓰더라도 `shared=true`를 명시한다.
- profile에는 secret/token/password를 넣지 않는다. Supabase key는 환경변수나 secret store에서 읽는다.

## 4. 전역 고유 ID 계약

### 4.1 ID 종류

| 필드 | 형식 | 목적 | 예 |
|---|---|---|---|
| `run_uid` | UUIDv7 (36자) | 전역 고유 실행 식별자 | `018f4c...` |
| `attempt_uid` | UUIDv7 (36자) | 재시도·재개 포함 실행 시도 식별자 | `018f4d...` |
| `display_run_id` | 기존 정규식 | 사람이 읽는 표시명 | `swift0-impact-20261212-03` |
| `host_id` | profile의 영구 ID | 실행 PC 식별 | `host-minho-01` |
| `idempotency_key` | `run_uid:attempt_uid:event_type:sequence` | outbox/Supabase 중복 방지 | `...:attempt_completed:0001` |

기존 `run_id`는 표시와 호환성을 위해 유지한다. 그러나 다중 PC uniqueness key로 사용하지 않는다. `display_run_id`가 충돌해도 `run_uid`가 다르면 별도 실행이다. 로컬 파일 경로는 `display_run_id`를 쓸 수 있지만, Registry/Supabase의 primary key는 `run_uid`다.

`run_uid`, `attempt_uid`, `event_id`는 모두 UUIDv7로 통일한다. ULID와 UUIDv4 이하 버전은 새 기록에서 사용하지 않는다. 기존 ULID 기반 초안이나 `run_id`만 있는 기록은 읽기 전용 legacy로 보존하고, 자동으로 UUID를 발급해 덮어쓰거나 payload를 변환하지 않는다. 새 실행부터 UUIDv7을 사용하며, legacy 기록이 필요하면 `legacy=true` 격리 영역에 원문 그대로 둔다.

### 4.2 오프라인 예약

1. PC는 `host_id`와 로컬 단조 증가 sequence로 `display_run_id`를 만든다.
2. `run_uid`는 UUIDv7로 로컬 생성한다. 중앙 연결 없이도 전역 충돌 확률이 무시 가능해야 한다.
3. 로컬 Registry에 `run_uid`, `attempt_uid`, `display_run_id`, `host_id`를 함께 기록한다.
4. Supabase 동기화 시 `(run_uid)` unique constraint와 `(host_id, display_run_id)` unique constraint를 함께 적용한다.
5. 중앙 충돌이 발견되면 기존 실행을 덮어쓰지 않고 `sync_conflict` incident를 남기고 새 `run_uid`로 재예약한다.

### 4.3 다중 PC RUN_ID 표시 규칙

기존 2자리 순번은 단일 PC에서만 유일하다. 다중 PC에서는 다음 중 하나를 사용한다.

- 권고: `swift0-impact-<host_short>-YYYYMMDD-NN`
- 대안: 기존 표시명 유지 + `run_uid`를 manifest/Registry에 필수 기록

어느 쪽이든 `run_uid`가 없으면 T14 적재를 거부한다.

## 5. 데이터 계약

### 5.1 Supabase 논리 테이블

| 테이블 | primary key | 핵심 필드 | 비고 |
|---|---|---|---|
| `hosts` | `host_id` | label, role, os, last_seen_utc | profile 원본은 Git/로컬, DB는 요약 |
| `runs` | `run_uid` | display_run_id, host_id, stage, body, status, created_utc | 실행 1건 |
| `run_attempts` | `attempt_uid` | run_uid, attempt_no, status, started/ended, exit_code, failure_code | 재시도 포함 |
| `run_events` | `event_id` | run_uid, attempt_uid, event_type, occurred_utc, payload, idempotency_key | append-only |
| `artifacts` | `artifact_id` | run_uid, kind, path, sha256, size_bytes, storage_tier, verified_utc | HDF5/Restart/MP4 metadata |
| `incidents` | `incident_id` | run_uid, severity, code, opened/closed, evidence_path | 장애·정합성 |
| `render_jobs` | `render_job_id` | run_uid, backend, gpu, status, output_path | 렌더링 |
| `outbox_events` | `idempotency_key` | event_id, run_uid, payload, synced_utc, retry_count | 재동기화 |

대용량 HDF5/Restart/frame은 DB에 넣지 않는다. `artifacts.path`는 host-relative path와 `host_id`를 함께 기록하고, 절대 Windows 경로를 DB의 portable key로 쓰지 않는다.

### 5.2 로컬 outbox event

로컬 outbox는 append-only JSONL이다. **2026-12-12 T14 계약에서 이벤트 줄은 불변으로 확정되었고, `synced_utc`·`retry_count` 같은 동기화 상태는 이벤트 줄에 덮어쓰지 않고 별도 `sync_state.json`에 기록한다.** 정본 envelope와 필수 필드는 `GPT/docs/T14_OUTBOX_EVENT_CONTRACT.md`와 `GPT/scripts/t8/schemas/T14_OUTBOX_EVENT_SCHEMA.json`을 따른다.

정본 이벤트의 핵심 필드는 다음과 같다.

```json
{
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
  "producer": {"component": "t8_run_guard", "version": "0.1.0"},
  "sync_scope": "remote",
  "payload": {"stage": "impact", "body": "combined", "run_dir_relpath": "runs/swift0-impact-minho-20261212-01"},
  "prev_record_sha256": null,
  "record_sha256": "<64 hex>"
}
```

초기 계약 예시(역사 기록)는 `synced_utc`와 `retry_count`를 이벤트 줄에 넣었으나, 이는 append-only 원칙과 충돌하므로 T14 정본에서는 사용하지 않는다. 기존 예시는 폐기하지 않고 `T14_OUTBOX_EVENT_CONTRACT.md` 7절의 `sync_state.json`으로 대체한다.

### 5.3 Supabase 장애·재동기화

- 로컬 Registry/manifest/outbox가 source of truth다. Supabase가 unavailable이어도 실행 기록을 잃지 않는다.
- sync worker는 지수 backoff로 재시도하고, `retry_count`와 `last_error`를 남긴다.
- 반복 실패는 dead-letter 파일로 이동하되 원본 outbox line은 삭제하지 않는다.
- 재연결 시 `idempotency_key` unique constraint로 upsert한다.
- `run_uid`/`attempt_uid`가 없는 legacy event는 `legacy=true`로 격리하고 자동 추정하지 않는다.

## 6. T8 코드와의 연결

T8의 `t8_run_guard.py`는 현재 `run_id` 기반 로컬 Registry를 사용한다. 다음 단계에서 다음을 추가한다.

- `run_uid`/`attempt_uid`를 reservation/manifest에 optional field로 추가
- `host_id`를 profile에서 주입
- `display_run_id`와 `run_uid`를 분리
- outbox event를 `attempt_started`, `attempt_completed`, `attempt_failed`, `incident_opened`에 대해 append
- Supabase sync는 T14로 분리

이번 T8 패치에는 ID/profile **계약 문서와 schema만** 포함하고, 실제 Supabase 연결·profile 파일 생성·outbox 구현은 포함하지 않는다.

## 7. 승인 Gate

- T8 코드 통합: 사용자 diff 검토 후.
- 실제 Host Profile 생성: 사용자 PC별 경로·하드웨어 확인 후.
- 실제 Registry/RUNS_ROOT 생성: O-01 승인 후.
- Supabase schema/RLS/unique constraint 적용: T14 담당(ChatGPT) 승인 후.
- WSL ext4에서 T14/T20/T25/T30/S06–S11 재시험: 운영 적용 전.


## 8. 다음 구현 단계 (2026-12-12)

이 계약은 다음 T14 구현 계획과 함께 읽는다.

| 문서 | 역할 |
|---|---|
| `GPT/docs/T14_LOCAL_FIRST_IMPLEMENTATION_PLAN.md` | 단계·컴포넌트·실패 matrix·수용 기준·보호 경계 |
| `GPT/docs/T14_OUTBOX_EVENT_CONTRACT.md` | event envelope·append·복구·replay·sync state |
| `GPT/docs/T14_SUPABASE_INTERFACE_CONTRACT.md` | ChatGPT handoff용 table/RPC/upsert/retry/error 계약 |
| `GPT/scripts/t8/schemas/T14_OUTBOX_EVENT_SCHEMA.json` | event JSON Schema |

구현 순서는 T14-P0(계약) → P1(ID/Profile) → P2(Outbox core) → P3(Registry/attempt 통합) → P4(Mock Supabase sync) → P5(실제 Supabase 검토) → P6(WSL dry-run)이다. 이번 문서 patch는 P0이며, P1 이후 코드·실제 profile·실제 RUNS_ROOT·실제 Supabase는 별도 승인 전 만들지 않는다.

특히 다음 경계를 유지한다.

- `run_uid`/`attempt_uid`는 profile과 독립인 전역 키이고, `display_run_id`는 표시명이다.
- outbox/Registry/incident는 `control_root` 아래에 두고 `RUNS_ROOT`와 분리한다.
- 기존 `DemoImpactRun3`, `DemoImpactRun4`, T4-1/T4-2 원본은 읽기 전용이다.
- DB 장애는 로컬 실행 기록을 지우는 이유가 아니다.
- 중단된 attempt는 자동 재개하지 않고 `interrupted`로 봉인한다.
- Supabase schema/RLS/migration은 ChatGPT 담당이며, Manus는 이번 작업에서 Supabase에 연결하지 않는다.

## 9. 2026-12-13 B3/B4 구현 계약 보강

### 9.1 Host 등록 데이터·인터페이스

로컬 SQLite 후보는 `hosts` 테이블에 다음 최소 필드를 둔다.

| 필드 | 형식 | 의미 |
|---|---|---|
| `host_id` | `host-...` | 영구 ID. hostname 대체 아님 |
| `host_label` | 문자열 | 표시명 |
| `role` | `education`/`operations`/`render`/`analysis` | 역할 |
| `os` | `windows-wsl2`/`linux` | profile branch |
| `profile_sha256` | 64 hex | canonical profile bytes SHA |
| `registered_utc` | RFC3339 UTC | 최초 등록 시각 |

인터페이스는 `register_host(profile)`이며, 같은 `host_id` + 같은 `profile_sha256`은 idempotent, 같은 `host_id` + 다른 SHA는 `HOST_PROFILE_CONFLICT`로 거부한다. 기존 host row를 덮어쓰지 않는다.

### 9.2 Sequence scope

`event_sequence`는 전역 순번이 아니다.

- run-level event: `attempt_scope='none'`, 1부터 증가
- attempt-level event: `attempt_scope=<attempt_uid>`, 별도로 1부터 증가
- `idempotency_key = v1:<run_uid>:<attempt_uid|none>:<event_type>:<sequence:06d>`

같은 `(run_uid, attempt_scope, event_sequence)`에서 event_type만 다른 event는 `EVENT_SEQUENCE_CONFLICT`로 거부한다. `occurred_utc` 역행은 순서를 바꾸지 않는다.

### 9.3 Replay와 복구

- Replay는 `run_reserved` → `attempt_started` → 나머지 event 순서를 지킨다. wall-clock 정렬은 금지한다.
- process start 전 실패는 `failed_before_start`/`PROCESS_NOT_STARTED`, 실행 중 stale process는 `interrupted`/`RUN_INTERRUPTED`로 구분한다.
- live PID + 같은 boot ID + 같은 process start ticks는 건드리지 않는다. 자동 kill/restart는 없다.
- 새 실행 예약의 기록 저장 실패는 fail-closed다. 실행 중 기록 실패는 incident/diagnostics로 남긴다.
