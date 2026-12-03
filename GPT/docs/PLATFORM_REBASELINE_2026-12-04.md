# SWIFT Platform Rebaseline & Sequential Roadmap

기준일: 2026-12-04  
저장소 기준: soul047/SWIFT_0, master base commit c825736a7a112675a09cbbc54d42a25427cec8e1  
상태: 설계 및 ticket 재정렬 승인 / 실제 환경 적용 전

## 1. 결정 요약

이번 개편은 SWIFT의 계산·저장·실험 이력·장애 감시·렌더링을 분리하는 플랫폼 재설계다.

1. WSL ext4는 코드/빌드/가상환경 및 실행 제어 계층(RUN_ID reservation, lock, local Registry, outbox)을 담당한다.
2. Windows D:\\SWIFT_DATA는 사용자가 root directory를 만들었다고 보고한 대용량 데이터 영역이다. WSL /mnt/d 접근, filesystem, free space, physical disk identity, IO 및 rename/copy 동작은 T13에서 검증한다.
3. Supabase PostgreSQL은 영구 실험 장부와 운영 이벤트 DB다. 대용량 HDF5, Restart, frame sequence를 PostgreSQL에 저장하지 않는다.
4. 원본 과학 데이터는 보존하고, 파생/임시 렌더링 파일은 재생성 가능성과 검증 여부에 따라 관리한다.
5. FHD 1920×1080을 기본 렌더링 목표로 한다. 4K는 같은 pipeline의 향후 profile이며 현재 기본 범위가 아니다.
6. T4-1 손실 사건과 T4-2 CONDITIONAL PASS는 역사적 판정 그대로 유지한다.

## 2. 현재 기준선과 사실

### 과학 결과
- T4-1: Engineering PASS / Scientific FAIL. 원본은 최종 116,282 particles, removed 2,045로 보고됐다.
- 2026-12-03 Run3 비계획 재실행: 최종 116,382 particles, removed 1,945로 보고됐다. 현재 Run3는 원본 T4-1을 대체하지 않으며 별도 run으로 격리한다.
- T4-1의 원본 snapshots/Restart는 현재 조사된 로컬 범위에서 발견되지 않았다. 원본 swift_run.log, YAML, combined HDF5는 보존된 것으로 보고됐다. Shadow Copy, OneDrive version history, external/compressed backups는 아직 미확인이다.
- T4-2: Engineering PASS / Scientific CONDITIONAL PASS. bound loss 0.07756%, energy residual -0.0483%, final mass 99.29%, unbound 89.051%. 90% 기준을 완화하지 않는다.
- T4 전체: 사용자 승인 CONDITIONAL PASS. T4-3는 후속 민감도 실험.

### T4-2 증거 상태
T24 감사 최종 판정은 CONDITIONAL이다. 25 snapshots 중 0000/0013/0024는 8자리 SHA prefix match only. 나머지 22 snapshots, Restart 2개, XMF, statistics.txt, swift_run.log에는 비교 가능한 historical full-SHA baseline이 없다. T4B_SHA256_MANIFEST.txt는 현재 조사에서 미발견. 현재 새로 생성하는 SHA는 미래 비교를 위한 current baseline이지 과거 파일과 동일하다는 증거가 아니다.

### T8 실행 안전 현황
- WSL read-only preflight: PASS=13, FAIL=0, WARN=10, STATUS=WARN.
- Phase 2 Sandbox 보고: 13/13 PASS.
- Phase 3 Sandbox 보고: 31/31 PASS.
- Sandbox 테스트는 Linux Sandbox에서 실행된 것으로, WSL ext4/NTFS DrvFS의 lock/atomic rename 의미론을 증명하지 않는다.
- 실제 WSL에 Phase 3 코드를 적용하거나 실제 Registry/RUNS_ROOT/Manifest를 생성하지 않았다.
- Supabase project/schema는 아직 생성하지 않았다.

### D: 상태
사용자는 D:\\SWIFT_DATA root directory를 만들었다고 보고했다. 실제 WSL mount, filesystem, free space, physical disk relation, performance, ACL, copy/rename/permission behavior는 아직 검증되지 않았다.

## 3. 목표 아키텍처

### 역할 분리
- **SWIFT engine:** 물리 계산과 HDF5 snapshot/Restart 생성.
- **WSL ext4 control plane:** RUN_ID 발급/예약, per-RUN lock, local Registry, run_manifest, durable outbox, wrapper, control logs.
- **D: data plane:** large input/output artifacts, snapshots, Restart, raw archive, render scratch, final MP4, manifests, failed-job evidence.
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
| 1 | T12 | T4-1 external recovery search, T4-2 full artifact inventory/current SHA baseline, comparability report | no writes to existing runs |
| 2 | T8 | local RUN_ID/Registry/manifest/lock/outbox, WSL ext4 tests, fail-closed execution guard | WSL concurrency/crash tests all PASS |
| 3 | T13 | D:\\SWIFT_DATA validation, folder layout, copy/rename/IO/restore, compression pilot | storage semantics and independent backup plan confirmed |
| 4 | T14 | Supabase schema/RLS/secrets/local outbox sync/backup | DB outage and RLS tests PASS |
| 5 | T15 | FHD offline renderer, FFmpeg pipe, output QA, render job ledger | FHD pilot PASS |

T11 portability/profile documentation runs in parallel. No production SWIFT run until T8/T13/T14 safety gates pass and the user explicitly approves it.

## 9. Explicitly not done

- D:\\SWIFT_DATA has not been validated or populated by this planning change.
- No Supabase project/schema has been created or connected.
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
