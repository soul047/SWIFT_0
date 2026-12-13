# SWIFT Ticket Index

기준일: 2026-12-12  
Canonical repository: https://github.com/soul047/SWIFT_0

T1–T10은 이전 저장소에서 이관된 프로젝트 작업이다. 상세 실행 체크리스트와 판정은 각 GitHub Issue를 기준으로 관리하고, GPT/tickets/에는 이관 당시 원문 사본을 보존한다.

## 기존 과학·엔지니어링 단계

| Ticket | 주제 | 상태 | 비고 |
|---|---|---|---|
| [T1](https://github.com/soul047/SWIFT_0/issues/1) | 실행 환경·경로·바이너리 기준선 | CLOSED | 대체 기준 승인 |
| [T2](https://github.com/soul047/SWIFT_0/issues/2) | 충돌 초기조건 물리량 검증 | CLOSED | 물리량 검증 완료 |
| [T3](https://github.com/soul047/SWIFT_0/issues/3) | YAML·EOS 경로 검증 | CLOSED | 실행 전 검증 완료 |
| [T4](https://github.com/soul047/SWIFT_0/issues/4) | 실제 행성 충돌 계산 | CLOSED | CONDITIONAL PASS. T4-1 FAIL / T4-2 Scientific CONDITIONAL PASS |
| [T5](https://github.com/soul047/SWIFT_0/issues/5) | Flask·viewer 서버 | CLOSED | 서버·HTTP 및 T5 v1 검증 완료 |
| [T6](https://github.com/soul047/SWIFT_0/issues/6) | HDF5 3D 로딩·재생 | CLOSED | 25 snapshots 재생 |
| [T7](https://github.com/soul047/SWIFT_0/issues/7) | MP4 기술 검증 | CLOSED | 720p 기능 검증본. 고화질 완성본 아님 |
| [T8](https://github.com/soul047/SWIFT_0/issues/8) | 실행 안전·RUN_ID·Registry·백업 | OPEN | T12 종료 시점 Sandbox 30/30 역사값, B1 46/46, T14 계약 11/11; WSL 회귀 158/158 PASS, Manus 독립 검증 45/45 PASS, WSL_RUNTIME_PROTOTYPE_VALIDATED / OPERATIONAL_ADOPTION_DEFERRED |
| [T9](https://github.com/soul047/SWIFT_0/issues/9) | WoMa/SEAGen 초기조건 생성 | CLOSED | 생성 경로 검증 완료 |
| [T10](https://github.com/soul047/SWIFT_0/issues/10) | Fixed-entropy settling | CLOSED | 기존 완료 보고 유지 |
| [T11](https://github.com/soul047/SWIFT_0/issues/11) | 환경 이식성·PC별 프로파일 | OPEN | D: storage profile 추가 반영 |

## 신규 플랫폼·복구 단계

| Ticket | 주제 | 상태 | 선행 관계 |
|---|---|---|---|
| [T12](https://github.com/soul047/SWIFT_0/issues/12) | T4-1 사고 복구 및 T4-2 전체 증거 기준선 | **CLOSED (2026-12-12)** | T4-1 조사 종료, T4-2 35/43 기준선 |
| [T13](https://github.com/soul047/SWIFT_0/issues/13) | D:\\SWIFT_DATA 저장소·Archive·수명주기 | **OPEN — Stage 1 READONLY_BASELINE_RECORDED** | C:/D: different physical disks, D: 9p mount, WSL ext4 /dev/sdd 950G guest free recorded; D: write semantics, SQLite backup/restore, Google Drive verification pending |
| [T14](https://github.com/soul047/SWIFT_0/issues/14) | Supabase 영구 실험 장부·운영 DB | OPEN | T8·T13 설계와 연동 |
| [T15](https://github.com/soul047/SWIFT_0/issues/15) | FHD 오프라인 렌더링·FFmpeg 스트리밍 | OPEN | T13 storage 검증 및 T14 metadata contract 이후 |

## 현재 확정된 프로젝트 판정

- T4-1: Engineering PASS / Scientific FAIL. 원본 복구는 **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**로 종료됐다. 2026-12-03 비계획 Run3 재실행으로 원본 snapshots/Restart가 덮어써진 것으로 조사됐으며, 현재 Run3는 T4-1 대체물이 아니다.
- T4-2: Engineering PASS / Scientific CONDITIONAL PASS. bound loss 0.07756%, energy residual -0.0483%, final mass 99.29%. unbound fraction 89.051%로 90% 기준에 0.949%p 미달하며 기준은 완화하지 않는다.
- T4 전체: 사용자 승인에 따라 CONDITIONAL PASS. T4-3는 후속 민감도 실험으로 이관.
- T5/T6/T7: 기능·시각화·MP4 기술 검증은 완료. 기존 T7 산출물은 1280×720, 25개 고유 snapshots 기반이며 FHD/고프레임 완성본이 아니다.
- T24 WSL evidence audit: **33/33 MATCH**. T4-2는 **43/43 존재, 35/43 과거 SHA 기준선, no-baseline 8, mismatch 0**, Historical **CONDITIONAL** 유지. T24는 2026-12-03 생성 기준선이므로 2026-12-02 실행 시점과 동일했다는 증거로 소급하지 않는다.

## T8 상태 — 중요한 구분

- WSL read-only preflight: PASS=13, FAIL=0, WARN=10, STATUS=WARN.
- Phase 2 Sandbox test report: 13/13 PASS.
- Phase 3 Sandbox implementation/test report: **17/17 PASS** (Phase 2 13/13과 합산 **30/30**). 기존 31/31 표기는 T24 1건을 합산한 역사적 오기로 정정한다.
- Phase 2/3는 Manus Sandbox에서의 시험 보고이며 WSL ext4에서의 실증이나 실제 저장소 적용을 의미하지 않는다.
- T8 B1/B2 개발 브랜치에서 Phase 2 13/13, Phase 3 17/17, Safety S01–S16 16/16, 전체 **46/46 PASS**와 T14 계약 **11/11 PASS**(positive 4/4, negative 7/7)를 재확인했다. 이는 GitHub 정본 배치의 clean clone 결과이며 여전히 WSL ext4 운영 PASS가 아니다.
- 실제 WSL Registry/RUNS_ROOT/Manifest는 생성·적용되지 않았다. Supabase `swift-run-registry`는 **ACTIVE_HEALTHY**(PostgreSQL 17, public tables 0, migrations 0)이지만 schema/RLS/SWIFT 연동은 미구축이다. D: 통합은 T13 검증 전이다.
- D:\\SWIFT_DATA root는 존재한다. 렌더링 작업·대용량 임시 파일·최종 MP4 우선이며, 과학 원본 HDF5/Restart/YAML/log는 WSL ext4에 유지한다. T13 1단계에서 WSL ext4 `/dev/sdd` 950G guest free와 D: 9p mount를 기록했다. D: POSIX semantics와 I/O performance는 아직 검증 전이다.

## 순차 실행 계획

1. **T12 — 복구·증거 동결 (CLOSED 2026-12-12):** T4-1은 **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**, T4-2는 **43/43, 35/43 기준선, T24 33/33 MATCH, no-baseline 8, CONDITIONAL**. 과거 SHA가 없는 파일은 현재 SHA를 과거 기준선으로 소급하지 않는다.
2. **T8 — 로컬 실행 안전:** Sandbox 코드를 정본에 반영·리뷰하고 WSL ext4에서 lock, atomic reservation, symlink, concurrency, crash recovery, local outbox를 재검증한다. 완료 전 신규 장시간 SWIFT 계산 금지.
3. **T13 — D: storage foundation:** D:\\SWIFT_DATA와 /mnt/d 경로, 물리 디스크, 여유 공간, 파일시스템 의미론, IO 및 copy/restore를 검사한다. 제어 DB/lock은 WSL ext4에 둔다.
4. **T14 — Supabase Permanent Ledger:** PostgreSQL schema, RLS, immutable events, RUN_ID/attempt/artifact/metrics/incidents/render_jobs/backup metadata, local outbox idempotent sync를 구현한다. 대용량 HDF5/Restart/frame은 DB에 넣지 않는다.
5. **T15 — FHD renderer:** 기존 HDF5에서 오프라인 렌더링, 프레임→FFmpeg pipe, FHD 1920×1080, H.264/yuv420p, 24/30fps를 검증한다. 실제 물리 상태 수와 MP4 인코딩 FPS를 구분한다.

T11은 위 단계와 병행해 PC별 프로파일·경로 문서화를 진행한다. T13/T14/T8 완료 및 사용자 승인 전에는 기존 RUN_DIR을 이동·삭제하거나 실제 SWIFT 계산을 시작하지 않는다.

## 아키텍처 기본 원칙

- SWIFT: 물리 계산 엔진.
- WSL ext4: 소스/빌드/venv, local RUN_ID reservation, locks, local Registry/outbox.
- D:\\SWIFT_DATA: 렌더링 작업·대용량 임시 파일·최종 MP4 우선. 과학 원본 HDF5/Restart/YAML/log는 WSL ext4에 유지하며 자동 이전하지 않는다. T13에서 storage semantics를 검증한다.
- Supabase PostgreSQL: 영구 metadata/event/operations ledger. 대용량 과학 원본 저장소가 아니다.
- Archive: D:와 독립된 물리 저장 위치를 포함한 복구 체계. 같은 D: volume의 두 번째 폴더는 독립 백업이 아니다.

상세: [Platform Rebaseline](docs/PLATFORM_REBASELINE_2026-12-04.md), [Supabase Ledger Design](docs/SUPABASE_LEDGER_DESIGN.md), [Data Lifecycle Policy](docs/DATA_LIFECYCLE_POLICY.md), [Rendering Pipeline](docs/RENDERING_PIPELINE_PLAN.md).

## 2026-12-12 T12 종료 시점 플랫폼 현황

- T12는 **CLOSED (2026-12-12)**다. T4-1 추가 복구 조사는 사용자 승인으로 종료했고, T4-1은 **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**다.
- T4-2는 **43/43 파일 존재**, **35/43 과거 SHA 기준선**, **T24 33/33 MATCH**, mismatch 0, no-baseline 8, Historical **CONDITIONAL**이다. Scientific **CONDITIONAL PASS**와 90% 비결합 기준 미완화를 유지한다.
- T8은 **OPEN**이다. T12 종료 시점 Sandbox 시험은 Phase 2 13/13 + Phase 3 17/17 = **30/30**이며, 이는 역사적 스냅샷이다. 이후 WSL 회귀 시험 **158/158 PASS**, Manus 독립 증거 검증 **45/45 PASS**, 판정 **WSL_RUNTIME_PROTOTYPE_VALIDATED / OPERATIONAL_ADOPTION_DEFERRED**가 기록됐다.
- Supabase `swift-run-registry`는 **ACTIVE_HEALTHY**(PostgreSQL 17, public tables 0, migrations 0)로 확인됐다. schema/RLS/SWIFT 연동은 아직 구현되지 않았다.
- `D:\SWIFT_DATA`는 렌더링 작업·대용량 임시 파일·최종 MP4 우선 영역이다. 과학 원본은 WSL ext4에 유지하며 자동 이전하지 않는다. 실제 filesystem/I/O 검증은 T13 범위다.
- 다음 순서는 **T8 → T13 → T14 → T15**이며 T11은 병행한다. 실제 WSL 운영 적용, SWIFT 계산, 운영 Registry/RUNS_ROOT 생성, Supabase schema 변경은 별도 승인 전 금지한다.

## 2026-12-12 T8 B1/B2 개발 브랜치 통합

- 기준 master는 T12 PR #22 merge commit `eaaec43ea322634c16f98406356ed1b64d8722aa`다. T8 작업은 `t8/phase3-safety-v2` 개발 브랜치에서 B1(T8 실행 보호 코드·시험·증거)과 B2(T14 UUIDv7/Outbox/Host Profile 계약)로 분리한다.
- B1 검증: Phase 2 **13/13**, Phase 3 **17/17**, Safety S01–S16 **16/16**, 전체 **46/46 PASS**. ChatGPT 독립 42/42 JSON은 역사적 독립 검증 증거로 별도 보존하며 46/46과 혼용하지 않는다.
- B2 검증: T14 event schema positive **4/4**, negative **7/7**, 합계 **11/11 PASS**. JSONL Outbox 유지, SQLite 통합은 별도 승인 전 **DEFERRED**다. 실제 append/fsync/replay/Supabase sync는 T14-P2 이후다.
- T8은 계속 **OPEN**이다. WSL ext4 재시험, last-good 정책, early failure manifest WSL 확인, binary TOCTOU 잔여 창, O-01 실제 Registry/RUNS_ROOT 생성, Supabase schema/RLS는 별도 Gate다.
- 실제 SWIFT 계산, WSL 운영 적용, 기존 HDF5/YAML/log/Restart 변경, Supabase 실제 변경, master merge는 수행하지 않는다. T12 evidence tree와 T4 판정은 변경하지 않는다.
