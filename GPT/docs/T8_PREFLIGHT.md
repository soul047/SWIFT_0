# T8 읽기 전용 사전점검 — 재실행 방지·RUN_ID·로그·백업

작성: Manus, 2026-12-03  
상태: **WSL preflight 실행 결과 수신(PASS=13/FAIL=0/WARN=10); Phase 2/3 Sandbox 보고 PASS; T12 CLOSED (2026-12-12); T8 B1 46/46·B2 11/11 clean clone PASS; T8 OPEN; WSL 실제 적용 및 ext4 실증 대기**  
원칙: 이번 단계는 T8 구현이 아니다. WSL 프로젝트 파일·HDF5·YAML·SWIFT·viewer를 수정하지 않고 현재 상태만 읽는다.

## 1. T8 목표와 이번 단계의 경계

T8의 목표는 중단된 작업을 처음부터 반복하거나 기존 결과를 덮어쓰지 않도록 **재현 가능한 실행 장부와 백업 규칙**을 만드는 것이다. 이번 단계에서는 다음만 한다.

- 기존 RUN_ID·매니페스트·로그·Restart·백업 흔적을 읽기 전용으로 조사한다.
- Git 작업 트리와 기존 사용자 변경을 기록하되, reset/clean/checkout하지 않는다.
- HDF5·YAML·SWIFT 바이너리·viewer·서버를 수정하지 않는다.
- 패키지 설치, SWIFT 실행, 서버 재시작을 하지 않는다.
- 결과는 WSL의 `/tmp/t8_preflight_<timestamp>.json|log`에만 남긴다.

## 2. 저장소 쪽에서 이미 확인한 것 (Manus, 읽기 전용)

| 항목 | 현재 상태 | T8 관점 |
|---|---|---|
| T9 IC RUN_ID | `t9_ic_generate.sh`가 `<RUN_ID>`를 받고 `IC_run_<RUN_ID>`를 사용하며 기존 디렉터리를 거부 | 양호한 선례 |
| T10 settling RUN_ID | `t10_settling_run.sh <RUN_ID> [IC_RUN]`가 기존 `settling_run_<RUN_ID>_<body>`를 거부 | 양호한 선례 |
| T4-2 매니페스트 | `t4b_manifest.json`에 `run_id`, inputs, combined SHA, binary/EOS SHA, build/validation 기록 | 부분 구현 |
| T4-2 실행 필드 | `execution.start/end/exit_code/wall_seconds`가 모두 `null` | **미완** |
| T4-2 YAML 매니페스트 | `t4b_yaml_manifest.json`은 `run_id`, YAML SHA, combined SHA만 기록 | 최소 수준 |
| T4-2 산출물 매니페스트 | `T4B_ARTIFACT_MANIFEST.md`에 일부 SHA 기록, 로그·통계·Restart·스냅샷 다수는 "미확보" | **미완** |
| RUN_ID 표기 | `DemoImpactRun3/4`, `r99`, `r99_box4`, `T4B-r99-box4`, `20261201a`가 혼재 | **통일 필요** |
| 로그 | RUN_DIR별 `swift_run.log`/`run.log` 존재. T4B 로그에는 `SWIFT_EXIT=0` 기록 | 로그마다 형식이 다름 |
| Restart | T4-2 `restart/swift_000000.rst` 존재, T10도 restart 파일 존재 | 파일은 있으나 체크포인트 정책·재개 절차가 문서화되지 않음 |
| `.gitignore` | `*.hdf5`, `examples/*/*/snapshots`, `examples/*/*/restart/*`, `examples/*/*/*.mp4` 등이 있음 | 대용량 파일 Git 제외는 부분 구현 |
| Git 추적 대용량 파일 | 현재 Cloud 저장소에 추적된 HDF5/MP4/WebM 없음. 1 MiB 초과 추적 파일은 이론 PDF 1건(5,144 KB) | 양호 |
| 백업 | `/home/soulm/SWIFT-build-backups/20261201-172524`와 T1 백업, viewer `.bak_*`가 문서에 기록 | 중앙 인덱스·복구 절차 없음 |

## 3. T8 8개 작업 대비 현재 판정

| # | T8 작업 | 현재 판정 | 사전점검에서 확인할 것 |
|---|---|---|---|
| 1 | 모든 실행에 고유 RUN_ID | **부분** | RUN_DIR 이름, manifest `run_id`, YAML `RUN_ID`, 로그의 RUN_ID 일치 여부 |
| 2 | 실행 전 사전점검 스크립트 | **부분** | T3/T4/T4B/T9/T10 preflight는 있으나 공통 T8 점검기는 없음 |
| 3 | 바이너리·YAML·HDF5 SHA256 | **부분** | T4B manifest는 핵심 SHA 기록, T10/스냅샷 전체는 미통일 |
| 4 | 시작·종료 시각·exit code | **미완** | 로그의 start/end/exit, manifest execution 필드 |
| 5 | 로그·snapshots RUN_ID별 분리 | **부분** | RUN_DIR별 분리는 되지만 로그 이름·매니페스트가 불통일 |
| 6 | Restart 체크포인트 확인 | **미확인** | YAML `Restarts` 설정, `restart/*.rst`, 로그의 restart 이벤트 |
| 7 | 대용량 HDF5 Git 제외·보관 위치 | **부분** | `.gitignore`, tracked 대용량 파일, 백업 디렉터리·보존 기간 |
| 8 | 원본·사용자 변경 백업/복구 절차 | **미완** | Git status, `.bak_*`, `SWIFT-build-backups`, 복구 명령·검증 여부 |

## 4. WSL 읽기 전용 사전점검 스크립트

스크립트: `GPT/scripts/t8_preflight_readonly.py`  
커밋: `706bbd60d33d15955cf8fc1002a5397051beb415`  
SHA-256: `483c031876ddce95af031397443076983b32b36efe87f5f477362d8f12e4e5ac`  
줄 수: 505

스크립트가 읽는 항목:

- `/home/soulm/SWIFT`, `/home/soulm/SWIFT-settling-build`, `/home/soulm/SWIFT/universe_simulator`의 Git HEAD·branch·status·remote(자격증명 마스킹).
- `examples/Planetary` 아래 `DemoImpactRun*`, `IC_run_*`, `settling_run_*` 디렉터리의 크기, 스냅샷·Restart·통계·YAML·HDF5·로그·매니페스트.
- YAML의 `Restarts` 블록(`enable`, `delta_hours`, `onexit`).
- 로그의 `SWIFT_EXIT`, `done. Bye.`, 최근 Error/FAIL 행.
- 매니페스트의 `run_id`, `execution.start/end/exit_code`, `outputs`, `verification` 누락.
- `.gitignore`의 HDF5·snapshot·restart·MP4·WebM 규칙, 1 MiB 초과 tracked 파일.
- `/home/soulm/SWIFT-build-backups`와 viewer `.bak_*` 인벤토리.
- 디스크 여유 공간.

쓰기 범위: **`/tmp/t8_preflight_<timestamp>.json`과 `.log`만.** 프로젝트 트리에는 쓰지 않는다.

## 5. WSL 실행 명령

```bash
cd /home/soulm && \
curl -fsSL -o /tmp/t8_preflight_readonly.py \
  https://raw.githubusercontent.com/soul047/SWIFT_0/706bbd60d33d15955cf8fc1002a5397051beb415/GPT/scripts/t8_preflight_readonly.py && \
echo "483c031876ddce95af031397443076983b32b36efe87f5f477362d8f12e4e5ac  /tmp/t8_preflight_readonly.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /tmp/t8_preflight_readonly.py
```

예상 출력의 마지막:

```text
==== SUMMARY ====
PASS=<n> FAIL=0 WARN=<n>
STATUS=WARN
json= /tmp/t8_preflight_<timestamp>.json
log= /tmp/t8_preflight_<timestamp>.log
end: ...
```

- `FAIL=0`이면 읽기 전용 점검 자체는 성공이다. `WARN`은 T8에서 해결해야 할 기존 격차를 뜻한다.
- `FAIL`이 나오면 스크립트를 재실행하거나 프로젝트를 수정하지 말고 출력 전체를 보낸다.
- 출력 JSON과 로그를 보내면 Manus가 RUN_ID·매니페스트·로그·Restart·백업·Git 현황을 표로 정리한다.
- 이후 T8 구현은 별도 승인 후 진행한다. 이번 단계에서는 RUN_ID 통일, 매니페스트 수정, 백업 생성, Git 정리 중 어느 것도 하지 않는다.

## 6. 이번 단계에서 하지 않는 것

- SWIFT 실행, settling/impact 재계산, HDF5 재생성
- YAML·HDF5·SWIFT 바이너리·viewer 소스 수정
- Flask 서버 재시작
- Git reset/clean/checkout/rebase
- 기존 백업·로그·Restart 삭제 또는 이동
- T4-2 Scientific CONDITIONAL PASS 상태 변경

## 7. 다음 판정 기준

WSL 출력이 오면 다음 순서로 판정한다.

1. 세 Git 트리와 사용자 변경 목록이 기록됐는가?
2. RUN_ID가 디렉터리·manifest·YAML·로그에서 일치하는가?
3. 매니페스트에 start/end/exit_code가 실제로 채워져 있는가?
4. Restart 설정과 실제 `.rst` 파일이 연결되는가?
5. 대용량 HDF5가 Git에서 제외되고 백업 위치가 명시됐는가?
6. 원본 복구 절차가 검증 가능한가?

이 6개 중 미충족 항목만 T8 구현 범위로 제안한다. T4-2의 과학적 조건부 상태는 그대로 유지한다.


## 8. 2026-12-04 재기준선 및 T8 후속 증거

### WSL read-only preflight 결과
사용자가 2026-12-03 실행 결과를 제공했다.
- PASS=13, FAIL=0, WARN=10, STATUS=WARN.
- JSON: /tmp/t8_preflight_20261203_142608.json.
- 주요 WARN: Impact/Settling/viewer worktree modified/untracked, .gitignore에 *.h5 및 *.webm 규칙 누락, T4B manifests 일부 필드 누락, manifest RUN_ID와 디렉터리 이름 불일치.
- 이 결과는 read-only preflight의 실행 성공을 뜻하며 T8 구현 완료를 뜻하지 않는다.

### Sandbox test reports (사용자 전달 결과)
- Phase 2: 필수 11/11 + 추가 2/2 = 13/13 PASS. fixture는 Sandbox /tmp에만 생성.
- Phase 3: 전체 31/31 자동 PASS (Phase 2 회귀 13, 신규 10, 추가 방어 8). (2026-12-12 정정: 정확한 표기는 Phase 3 17/17 + Phase 2 13/13 = **30/30**이다. 31/31은 T24 1건을 합산한 역사적 표현이며, T24는 별도 **33/33 MATCH**다.)
- Sandbox는 Linux Sandbox 파일시스템에서 실행됐다. WSL ext4 및 Windows D:/DrvFS 동작을 검증한 것이 아니다.
- Phase 3 code, Registry, RUNS_ROOT, Manifest를 실제 WSL에 적용하지 않았다. Sandbox artifact package는 현재 remote master에 포함되어 있지 않다.

### T24 WSL audit 최종 판정
- 결론: CONDITIONAL. T4-2 결합 HDF5/YAML은 full SHA 기준선과 일치한다고 사용자 보고됐으나, snapshot 0000/0013/0024는 8자리 prefix match only.
- 나머지 22 snapshots, Restart 2개, XMF, statistics.txt, swift_run.log는 historical full-SHA baseline unavailable.
- T4B_SHA256_MANIFEST.txt는 현재 조사 기록에서 발견되지 않았다.
- 새로 생성하는 SHA 목록은 current-state baseline일 뿐 과거 시점의 무결성을 소급 증명하지 않는다.

### 저장소 아키텍처 결정
- WSL ext4: RUN_ID reservation, locks, local Registry, durable outbox.
- D:\\SWIFT_DATA (사용자 생성 보고): 렌더링 작업·대용량 임시 파일·최종 MP4 우선 영역. 과학 원본 HDF5/Restart/YAML/log는 WSL ext4에 유지하며 자동 이전하지 않는다. /mnt/d, filesystem, capacity, physical disk, IO/rename/copy behavior는 T13에서 검사한다.
- Supabase: metadata, run attempts, artifacts, metrics, events, incidents, render jobs, backup records. Raw HDF5/Restart/frame sequences는 기본 업로드하지 않는다.
- FHD 1920×1080 기본. Renderer는 frame stream을 FFmpeg pipe로 전달하며 중간 PNG sequence의 장기 보관을 기본 금지한다.

### 미실행 및 금지 사항
실제 WSL 코드 적용, Registry/Manifest 생성, D: 폴더 생성/이동, Supabase schema 생성, SWIFT run, Flask restart, 기존 HDF5/YAML/Restart/log 이동·삭제·압축은 수행되지 않았다. (2026-12-12 정정: Supabase 프로젝트 `swift-run-registry`는 존재하지만 schema/RLS/SWIFT 연동은 미구축이다.) 이 단계의 결과는 설계 및 ticket 재정렬이며, 각 후속 ticket의 별도 Gate를 유지한다.

## 9. 2026-12-12 T12 종료 후 정정

### T12 최종 상태
- T12: **CLOSED (2026-12-12)**. 사용자 승인으로 T4-1 추가 복구 조사를 종료했다.
- T4-1: **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**. 현재 41개 중 원본 7개 보존, 2026-12-03 재실행 덮어쓰기 34개. 원본 snapshots/Restart/statistics는 미복구다.
- T4-2: **43/43 파일 존재**, **35/43 과거 SHA 기준선**, **T24 33/33 MATCH**, mismatch 0, missing 0, **no-baseline 8**. Historical integrity는 **CONDITIONAL** 유지다.
- T4-2 Scientific: **CONDITIONAL PASS 유지**. 90% 비결합 기준은 완화하지 않는다.

### T8 상태
- T8은 **OPEN**이다. T12 종료 시점 Sandbox 시험은 Phase 2 13/13 + Phase 3 17/17 = **30/30**이며 역사적 스냅샷이다.
- WSL ext4에서의 실제 적용·재시험, Registry/RUNS_ROOT/Manifest 생성은 아직 수행되지 않았다. T8 신규 시험과 구현 변경은 이 문서 범위 밖이며 별도 개발 기록에서 다룬다.

### 플랫폼 현황
- Supabase `swift-run-registry`는 **ACTIVE_HEALTHY**, PostgreSQL 17, public tables 0, migrations 0으로 확인됐다. schema/RLS/SWIFT 연동은 아직 미구축이다.
- `D:\SWIFT_DATA`는 렌더링 작업·대용량 임시 파일·최종 MP4 우선 영역이다. 과학 원본은 WSL ext4에 유지하며 자동 이전하지 않는다. T13에서 filesystem/I/O/capacity를 검증한다.

아래 2026-12-04 기록은 역사값으로 보존하며, 최신 T12/T8/Supabase/D 판정은 이 9절을 따른다.

## 10. 2026-12-12 T8 B1/B2 개발 브랜치 통합

- 기준 master는 `eaaec43ea322634c16f98406356ed1b64d8722aa`다. T8 작업 브랜치는 `t8/phase3-safety-v2`이며 B1과 B2 commit을 분리한다.
- B1 검증: Phase 2 **13/13**, Phase 3 **17/17**, Safety S01–S16 **16/16**, 전체 **46/46 PASS**. ChatGPT 독립 42/42 JSON은 역사적 독립 검증 증거로 별도 보존한다.
- B2 검증: T14 positive **4/4**, negative **7/7**, 합계 **11/11 PASS**. JSONL Outbox를 유지하고 SQLite 통합은 별도 승인 전 DEFERRED다.
- `t8_pathguard.py`의 output/input 역할 분리와 command YAML binding 수정, S13–S16, fd 기반 binary exec, early failure manifest 보완이 B1에 포함된다. Host Profile/전역 ID/Outbox 계약은 B2에 포함된다.
- T8은 계속 **OPEN**이다. WSL ext4 재시험, last-good 정책, early failure manifest WSL 확인, binary TOCTOU 잔여 창, O-01 실제 Registry/RUNS_ROOT 생성, Supabase schema/RLS는 별도 Gate다. 실제 SWIFT 계산, WSL 운영 적용, 기존 과학 데이터 변경, Supabase 실제 변경, master merge는 수행하지 않는다.
