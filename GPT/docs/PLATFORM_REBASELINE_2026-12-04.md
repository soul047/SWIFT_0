# SWIFT Platform Rebaseline & Sequential Roadmap

기준일: 2026-12-12  
저장소 기준: soul047/SWIFT_0, T12 A1 base commit e911636911ea7b929d09c730da91eb981d756821  
상태: T12 CLOSED (2026-12-12) / T8 OPEN / 실제 WSL 환경 적용 전

## 1. 결정 요약

이번 개편은 SWIFT의 계산·저장·실험 이력·장애 감시·렌더링을 분리하는 플랫폼 재설계다.

1. WSL ext4는 코드/빌드/가상환경 및 실행 제어 계층(RUN_ID reservation, lock, local Registry, outbox)을 담당한다.
2. Windows D:\SWIFT_DATA는 렌더링 작업·대용량 임시 파일·최종 MP4 우선 영역이다. 과학 원본 HDF5/Restart/YAML/log는 WSL ext4에 유지하며 자동 이전하지 않는다. WSL /mnt/d 접근, filesystem, free space, physical disk identity, IO 및 rename/copy 동작은 T13에서 검증한다.
3. Supabase PostgreSQL은 영구 실험 장부와 운영 이벤트 DB다. `swift-run-registry`는 ACTIVE_HEALTHY(PostgreSQL 17, public tables 0, migrations 0)로 확인됐지만 schema/RLS/SWIFT 연동은 아직 미구축이다. 대용량 HDF5, Restart, frame sequence를 PostgreSQL에 저장하지 않는다.
4. 원본 과학 데이터는 보존하고, 파생/임시 렌더링 파일은 재생성 가능성과 검증 여부에 따라 관리한다.
5. FHD 1920×1080을 기본 렌더링 목표로 한다. 4K는 같은 pipeline의 향후 profile이며 현재 기본 범위가 아니다.
6. T4-1 손실 사건과 T4-2 CONDITIONAL PASS는 역사적 판정 그대로 유지한다.

## 2. 현재 기준선과 사실

### 과학 결과
- T4-1: Engineering PASS / Scientific FAIL. 원본은 최종 116,282 particles, removed 2,045로 보고됐다.
- 2026-12-03 Run3 비계획 재실행: 최종 116,382 particles, removed 1,945로 보고됐다. 현재 Run3는 원본 T4-1을 대체하지 않으며 별도 run으로 격리한다.
- T4-1의 원본 snapshots/Restart는 현재 조사된 로컬 범위에서 발견되지 않았다. 원본 swift_run.log, YAML, combined HDF5는 보존된 것으로 보고됐다. 2026-12-12 종료: **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**. VSS/File History/외장 백업에서 사고 이전 사본은 확인되지 않았다.
- T4-2: Engineering PASS / Scientific CONDITIONAL PASS. bound loss 0.07756%, energy residual -0.0483%, final mass 99.29%, unbound 89.051%. 90% 기준을 완화하지 않는다.
- T4 전체: 사용자 승인 CONDITIONAL PASS. T4-3는 후속 민감도 실험.

### T4-2 증거 상태
T24 감사 최종 판정은 **33/33 MATCH**, T4-2는 **43/43 존재, 35/43 과거 SHA 기준선, no-baseline 8, mismatch 0**, Historical **CONDITIONAL**이다. T24는 2026-12-03 생성 기준선이며, 현재 새로 생성하는 SHA는 미래 비교를 위한 current baseline이지 과거 파일과 동일하다는 증거가 아니다. T4B_SHA256_MANIFEST.txt는 현재 조사에서 미발견.

### T8 실행 안전 현황
- WSL read-only preflight: PASS=13, FAIL=0, WARN=10, STATUS=WARN.
- Phase 2 Sandbox 보고: 13/13 PASS.
- Phase 3 Sandbox 보고: **17/17 PASS** (Phase 2 13/13과 합산 **30/30**). 기존 31/31 표기는 T24 1건을 합산한 역사적 오기로 정정한다.
- T8 B1/B2 개발 브랜치: Phase 2 13/13 + Phase 3 17/17 + Safety 16/16 = **46/46 PASS**, T14 계약 **11/11 PASS**. 단일 Linux Sandbox clean clone 결과이며 WSL ext4 운영 PASS가 아니다.
- Sandbox 테스트는 Linux Sandbox에서 실행된 것으로, WSL ext4/NTFS DrvFS의 lock/atomic rename 의미론을 증명하지 않는다.
- 실제 WSL에 Phase 3 코드를 적용하거나 실제 Registry/RUNS_ROOT/Manifest를 생성하지 않았다.
- Supabase `swift-run-registry`는 ACTIVE_HEALTHY(PostgreSQL 17, public tables 0, migrations 0)지만 schema/RLS/SWIFT 연동은 아직 미구축이다.

### D: 상태
D:\SWIFT_DATA root directory는 존재한다. 우선 용도는 렌더링 작업·대용량 임시 파일·최종 MP4이며, 과학 원본은 WSL ext4에 유지한다. 실제 WSL mount, filesystem, free space, physical disk relation, performance, ACL, copy/rename/permission behavior는 아직 검증되지 않았다.

## 3. 목표 아키텍처

### 역할 분리
- **SWIFT engine:** 물리 계산과 HDF5 snapshot/Restart 생성.
- **WSL ext4 control plane:** RUN_ID 발급/예약, per-RUN lock, local Registry, run_manifest, durable outbox, wrapper, control logs.
- **D: data plane:** render scratch, large temporary files, final MP4, manifests, failed-job evidence. Scientific raw HDF5/Restart/YAML/log는 WSL ext4에 유지하며 자동 이전하지 않는다.
- **Supabase PostgreSQL:** projects, runs, attempts, artifacts, metrics, events, incidents, render jobs, backups metadata.
- **FFmpeg renderer:** HDF5-derived frame stream을 stdin pipe로 받아 final MP4 생성.

### 실행 및 보존 흐름
1. Wrapper가 WSL ext4에서 preflight를 수행한다.
2. 새 RUN_ID/attempt ID를 예약하고 local lock 및 planned manifest를 만든다. 기존 RUN_DIR 재사용은 fail closed.
3. 실행 전 binary, YAML, EOS, IC hashes와 command/profile을 기록한다.
4. T13 검증 후 대용량 파일을 D: staging/run-specific path에 쓴다. active output 위치는 IO/semantics benchmark 후 결정한다.
5. 진행/heartbeat/failure events는 local outbox에 먼저 append한다. DB가 연결되면 idempotent sync한다.
6. 종료 후 exit code, artifact inventory, SHA256SUMS, verification state를 확정한다.
7. archive copy와 restore verification이 끝나야 archive_verified 상태로 승격한다.
8. 렌더링은 원본 HDF5를 read-only로 사용하고 frame을 FFmpeg pipe로 전달한다. 임시 frame sequence의 장기 보관은 기본 금지.
9. cleanup은 검증된 temporary artifacts에 한해서만 명시적 승인을 받아 수행한다.

## 4. 데이터 보존 계층

### Tier 1 — Scientific Raw (immutable)
원본 input HDF5, 실제 SWIFT snapshots, Restart, YAML, EOS identity/SHA, binary identity/hash, original logs/statistics, run manifest. 원본 덮어쓰기와 in-place 압축 금지.

### Tier 2 — Derived/Published
요약 물리량, analysis tables, approved preview, final MP4, renderer config and manifest. 승인된 최종 결과는 보존.

### Tier 3 — Temporary
render scratch, transient frames, caches, conversion intermediates. 성공한 final output, ffprobe/visual QA, SHA 및 manifest가 검증된 뒤에만 삭제 후보가 된다.

### Failed/Partial
failed, interrupted, suspected-stall jobs의 logs, partial output, manifest, process evidence는 incident evidence로 보존한다. 자동 삭제하지 않는다.

## 5. Supabase 운영 원칙

- PostgreSQL은 장부와 구조화 이벤트 저장소이며 raw file store가 아니다.
- RUN_ID, attempt_id, event_id, artifact_id, idempotency_key에 unique constraints.
- events는 append-only. 오류 정정은 기존 행을 덮어쓰지 않고 correction event로 기록.
- RLS enabled by default, least privilege, service role key는 local secret env에만 저장.
- secrets는 Git/command logs/manifest/browser JS에 절대 포함하지 않는다.
- DB/network outage에서도 local outbox가 durable하며, reconnect 후 idempotent sync.
- 고빈도 telemetry는 sample/aggregate. 상세 raw logs는 D:에 보관하고 DB에는 URI/hash/summary.
- Supabase backup/PITR/retention features are plan-dependent; project plan 결정 후 검증한다.

## 6. Operations & Incident model

기록할 항목:
- build/run/render start, progress, heartbeat, complete, fail, interrupt
- command identity (secrets redacted), RUN_ID, attempt_id, PID/PPID, exit/signal
- CPU/RAM/disk usage, elapsed time, last progress and last log time
- suspected stall/deadlock, OOM, crash, HTTP 5xx, FFmpeg failure, SHA mismatch, copy/restore failure
- approvals, retries, recovery actions and operator identity only when explicitly supplied

process alive는 progress의 증거가 아니다. heartbeat/progress counter/CPU/IO/log freshness를 함께 보고 suspected_stall/suspected_deadlock으로 기록한다. 자동 kill/restart 금지; diagnostics를 보존하고 승인 요청.

## 7. 렌더링 기준

- 기본: 1920×1080, H.264, yuv420p, 24 또는 30 encoded FPS.
- CRF 18–20은 pilot 시작값이며 visual QA/size를 비교해 조정한다.
- encoded FPS와 unique physical snapshot states/sec를 별도 기록한다. 30fps MP4가 30개의 새 SWIFT states/sec를 의미하지 않는다.
- temporal snapshot cadence는 별도 simulation experiment/새 RUN_ID/승인으로 결정한다. 기존 T4-2는 수정하지 않는다.
- frame interpolation은 synthetic visualization으로 표시하고 physics-computed frames와 구분한다.
- 4K는 FHD pipeline 완료 후 동일 HDF5 재렌더링 옵션으로 benchmark한다.

## 8. 순차 ticket plan

| 순서 | Ticket | 작업 | Gate |
|---:|---|---|---|
| 1 | T12 | **CLOSED (2026-12-12)** — T4-1 NOT_RECOVERED / SEARCH_CLOSED_BY_USER; T4-2 43/43, 35/43 baseline, T24 33/33, no-baseline 8, CONDITIONAL | no writes to existing runs |
| 2 | T8 | local RUN_ID/Registry/manifest/lock/outbox, WSL ext4 tests, fail-closed execution guard | WSL concurrency/crash tests all PASS |
| 3 | T13 | D:\\SWIFT_DATA validation, folder layout, copy/rename/IO/restore, compression pilot | storage semantics and independent backup plan confirmed |
| 4 | T14 | Supabase schema/RLS/secrets/local outbox sync/backup | DB outage and RLS tests PASS |
| 5 | T15 | FHD offline renderer, FFmpeg pipe, output QA, render job ledger | FHD pilot PASS |

T11 portability/profile documentation runs in parallel. No production SWIFT run until T8/T13/T14 safety gates pass and the user explicitly approves it.

## 9. Explicitly not done

- D:\\SWIFT_DATA has not been validated or populated by this planning change.
- No Supabase schema/RLS has been created or connected. (2026-12-12 correction: project `swift-run-registry` exists and is ACTIVE_HEALTHY; schema/RLS/SWIFT integration remains unimplemented.)
- No WSL Phase 3 implementation has been applied.
- No existing HDF5/YAML/Restart/log has been moved, compressed, deleted or rewritten.
- No SWIFT calculation, Flask restart, FFmpeg rendering, or physical run has been performed.
- No secret/API key has been requested or committed.

## 10. Canonical tickets

- T8: https://github.com/soul047/SWIFT_0/issues/8
- T11: https://github.com/soul047/SWIFT_0/issues/11
- T12: https://github.com/soul047/SWIFT_0/issues/12
- T13: https://github.com/soul047/SWIFT_0/issues/13
- T14: https://github.com/soul047/SWIFT_0/issues/14
- T15: https://github.com/soul047/SWIFT_0/issues/15

## 11. 2026-12-12 T12 종료 후 정정

### 11.1 T12 최종 상태

T12는 사용자 승인으로 **CLOSED (2026-12-12)**다. T4-1 추가 복구 조사를 종료했고, T4-2 증거 기준선을 35/43으로 확장했다.

| 항목 | 최종 판정 |
|---|---|
| T12 | **CLOSED (2026-12-12)** |
| T4-1 | **NOT_RECOVERED / SEARCH_CLOSED_BY_USER** |
| T4-1 현재 파일 | 원본 7개 보존, 2026-12-03 재실행 덮어쓰기 34개 |
| T4-2 파일 존재 | **43/43** |
| T4-2 과거 SHA 기준선 | **35/43** |
| T24 vs T12 | **33/33 MATCH**, mismatch 0, missing 0 |
| T4-2 no-baseline | **8개** |
| T4-2 Historical integrity | **CONDITIONAL** |
| T4-2 Scientific | **CONDITIONAL PASS 유지** |

T4-1 원본 손실 조사는 WSL 내부, `D:\SOULM`, `D:\SWIFT_DATA`, VSS, File History, 사용자 확인 백업 범위에서 원본 snapshots/Restart/statistics를 발견하지 못했다. 이는 “기술적으로 모든 복구 가능성이 소멸했다”는 단정이 아니다. 법의학적 디스크 이미징, 삭제 파일 카빙, VHDX 내부 unallocated block 분석, 물리 디스크 수준 복구는 수행하지 않았다.

### 11.2 T4-2 기준선

T4-2 43개는 38 core + 5 SWIFT runtime extras다. T24 33개는 T12 현재 SHA와 전부 일치했다. 기존 7개 기준선과 T24 33개를 합치면 중복 5개를 제외하고 35개다.

남은 no-baseline 8개는 `dependency_graph_0.csv`, `swift_run.log`, `t4b_build_report.json`, `t4b_manifest.json`, `t4b_validation.json`, `t4b_yaml_manifest.json`, `task_level_0.txt`, `timesteps.txt`다. 이 8개의 T12 SHA는 current-state baseline이며, 2026-12-02 실행 시점과 동일했다는 증거가 아니다. 따라서 T4-2 historical integrity는 **CONDITIONAL**을 유지한다.

T4-2 Scientific **CONDITIONAL PASS**도 유지한다. bound loss 0.07756%, energy residual -0.0483%, final mass 99.29%, unbound fraction 89.051%로 90% 기준에 0.949%p 미달하며, 기준은 완화하지 않는다.

### 11.3 T8 상태

T8은 **OPEN**이다. T12 종료 시점 Sandbox 시험은 Phase 2 13/13 + Phase 3 17/17 = **30/30**이며 역사적 스냅샷이다. 기존 Phase 3 31/31 표기는 17/17 + 13/13 = 30/30으로 정정한다. WSL ext4 적용·재시험, 실제 Registry/RUNS_ROOT/Manifest 생성은 아직 수행되지 않았다.

T8 신규 시험·구현 변경은 이 문서에 포함하지 않는다. T12 종료 상태만 기록하며, T8 개발 기록은 별도 범위에서 다룬다.

### 11.4 플랫폼 현황

- Supabase `swift-run-registry`는 **ACTIVE_HEALTHY**, PostgreSQL 17, public tables 0, migrations 0으로 확인됐다. 프로젝트 생성·재활성화 사실은 기록하지만 schema/RLS/SWIFT 연동은 아직 구현되지 않았다.
- `D:\SWIFT_DATA`는 렌더링 작업·대용량 임시 파일·최종 MP4 우선 영역이다. 과학 원본 HDF5/Restart/YAML/log는 WSL ext4에 유지하며 자동 이전하지 않는다. T13에서 storage semantics를 검증한다.
- 실제 WSL 적용, SWIFT 계산, 운영 Registry/RUNS_ROOT 생성, Supabase schema 변경, Flask 재시작은 수행하지 않았다.

### 11.5 참조

- `GPT/docs/T12_CLOSURE.md`
- `GPT/docs/T12_CLOSURE_REPORT.md`
- `GPT/evidence/T12_2026-12-12/T24_vs_T12_comparison.csv`
- `GPT/evidence/T12_2026-12-12/T4-2_43_evidence_levels.csv`
- `GPT/evidence/T12_2026-12-12/T4-1_41_classification.csv`

## 12. 2026-12-12 T8 B1/B2 개발 브랜치

T12 종료 후 T8 개발은 `t8/phase3-safety-v2` 브랜치에서 B1과 B2로 분리한다. 기준 master는 `eaaec43ea322634c16f98406356ed1b64d8722aa`다.

B1은 T8 실행 보호 코드, Phase 2/3 시험, Safety S01–S16, clean-clone 46/46 증거, ChatGPT 독립 42/42 원본 JSON, 기존 설계·시험 증거, T8 상태 문서를 포함한다. 검증 결과는 Phase 2 **13/13**, Phase 3 **17/17**, Safety **16/16**, 전체 **46/46 PASS**다.

B2는 T14 UUIDv7 데이터 계약, Host Profile 계약, T14 Outbox schema, 동기화 인터페이스 계약과 시험을 포함한다. 검증 결과는 positive **4/4**, negative **7/7**, 합계 **11/11 PASS**다. JSONL Outbox를 유지하고 SQLite 통합은 별도 승인 전 **DEFERRED**로 기록한다.

T8은 계속 **OPEN**이다. 46/46과 11/11은 단일 Linux Sandbox의 clean clone 결과이며 WSL ext4 운영 PASS가 아니다. WSL 재시험, last-good 정책, early failure manifest WSL 확인, binary TOCTOU 잔여 창, O-01 실제 Registry/RUNS_ROOT 생성, Supabase schema/RLS는 별도 Gate다. 실제 SWIFT 계산, WSL 운영 적용, 기존 과학 데이터 변경, Supabase 실제 변경, master merge는 수행하지 않는다.
