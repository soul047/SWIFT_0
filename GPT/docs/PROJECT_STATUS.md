# 프로젝트 현황

기준일: 2026-12-13

## 2026-12-12 T12 종료 최신 상태

- T12: **CLOSED (2026-12-12)**. T4-1 추가 복구 조사는 사용자 승인으로 종료됐다.
- T4-1: **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**. 현재 41개 중 원본 7개 보존, 2026-12-03 재실행 덮어쓰기 34개. VSS/File History/외장 백업에서 사고 이전 사본은 확인되지 않았다.
- T4-2: **43/43 파일 존재**, **35/43 과거 SHA 기준선**, **T24 33/33 MATCH**, mismatch 0, **no-baseline 8**, Historical **CONDITIONAL**.
- T4-2 Scientific: **CONDITIONAL PASS 유지**. 90% 비결합 기준은 완화하지 않는다.
- T8: **OPEN**. T12 종료 시점 Sandbox 시험은 Phase 2 13/13 + Phase 3 17/17 = **30/30**이며 역사적 스냅샷이다. B1/B2 개발 브랜치에서는 Phase 2 13/13, Phase 3 17/17, Safety 16/16, 전체 **46/46 PASS**와 T14 계약 **11/11 PASS**를 재확인했다. WSL 회귀 시험 **158/158 PASS**, Manus 독립 증거 검증 **45/45 PASS**, 판정 **WSL_RUNTIME_PROTOTYPE_VALIDATED / OPERATIONAL_ADOPTION_DEFERRED**가 기록됐다.
- Supabase `swift-run-registry`: **ACTIVE_HEALTHY**, PostgreSQL 17, public tables 0, migrations 0. schema/RLS/SWIFT 연동은 아직 미구축이다.
- `D:\SWIFT_DATA`: 렌더링 작업·대용량 임시 파일·최종 MP4 우선. 과학 원본 HDF5/Restart/YAML/log는 WSL ext4에 유지하며 자동 이전하지 않는다. T13 1단계에서 C:/D: 물리 분리, `/mnt/d` 9p mount, WSL ext4 `/dev/sdd` 950G guest free를 기록했다. D: 쓰기 의미론은 아직 미검증이다.
- 다음 순서: **T8 → T13 → T14 → T15**. T11은 병행한다.

## 2026-12-13 T13 1단계 결과

- C:는 Disk 1의 TS512GSSD370S SATA SSD, NTFS, 475.347 GiB, free 73.200 GiB다. D:는 Disk 0의 WDC WD10EZEX-22MFCA0 SATA HDD, NTFS, 931.496 GiB, free 914.765 GiB다. 판정은 **`C_D_DIFFERENT_PHYSICAL_DISK`**다.
- `/mnt/d`는 FSTYPE `9p`, `rw,noatime,...`로 mount되어 있다. `D:\SWIFT_DATA`는 존재하며 파일 0개, `du` 0, `df` 932G/17G/915G/2%다.
- WSL ext4는 `/dev/sdd`, target `/`, FSTYPE `ext4`, mount options `rw,relatime,discard,errors=remount-ro,data=ordered`, `df` 1007G/6.4G/950G/1%로 확인됐다. 950G는 **guest 가상 여유 공간**이며, Windows host free C: 73.200 GiB, D: 914.765 GiB와 구분한다.
- T13 읽기 전용 1단계 판정은 **`READONLY_BASELINE_RECORDED`**이다. D:는 data plane 후보일 뿐이며 control plane으로 승격하지 않는다. D: 쓰기 의미론, SQLite backup/restore, Google Drive 검증은 아직 남아 있다.
- 파일시스템 의미론 시험 스크립트와 설계, SQLite backup/restore 계획, Google Drive 독립 백업 설계를 준비했다. 실제 사용자 PC 쓰기 시험, SQLite backup/restore, Google Drive upload/download는 아직 실행하지 않았다.
- T13은 계속 **OPEN**이다. 실제 SWIFT 계산, 운영 Registry/RUNS_ROOT, 실제 Supabase 변경, master merge는 하지 않았다.

## 2026-12-04 운영 플랫폼 재계획

- T4 전체는 CONDITIONAL PASS로 마감됐다. T4-1 Scientific FAIL, T4-2 Scientific CONDITIONAL PASS이며 90% 비결합 기준은 완화하지 않았다.
- T4-1 원본 snapshot/Restart는 현재 조사된 로컬 범위에서 미발견이다. 2026-12-12 종료: **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**. VSS/File History/외장 백업에서 사고 이전 사본은 확인되지 않았다.
- T4-2 T24 무결성 감사는 **33/33 MATCH**, **43/43 존재**, **35/43 기준선**, no-baseline 8, mismatch 0, Historical **CONDITIONAL**이다. 과거 full-SHA 기준선이 없는 8개는 현재 SHA를 새로 수집해도 과거 동일성을 소급 증명하지 못한다.
- T8 Phase 2 13/13, Phase 3 17/17 (합산 30/30) PASS는 Sandbox 역사값이다. 실제 WSL 적용과 Supabase schema/RLS, D: 연동은 아직 없다.
- D:\SWIFT_DATA는 렌더링 작업·대용량 임시 파일·최종 MP4 우선 영역이다. 과학 원본은 WSL ext4에 유지하며 자동 이전하지 않는다. /mnt/d mount, filesystem, free space, I/O, rename/lock semantics는 T13에서 검증한다.
- Supabase `swift-run-registry`는 **ACTIVE_HEALTHY**(PostgreSQL 17, public tables 0, migrations 0)로 확인됐다. schema/RLS/SWIFT 연동은 아직 미구축이다. PostgreSQL에는 metadata/events/metrics/incidents/artifact pointers만 저장하고 대용량 HDF5/Restart/영상은 저장하지 않는다.
- T12는 CLOSED다. 다음 순서는 **T8 → T13 → T14 → T15**이며, T11은 PC별 profile 문서화를 병행한다.

## 연구 목표

SWIFT로 원시지구(proto-Earth, 0.887 M⊕)와 테이아(Theia, 0.133 M⊕)의 거대 충돌을 중력 + SPH로 계산하고, HDF5 스냅샷을 3D 뷰어에서 재생한 뒤 MP4로 제작한다.

## 계산 파이프라인과 단계 구분

1. WoMa/SEAGen: 정수압 평형 프로파일 및 SPH 입자 초기조건 생성.
2. SWIFT fixed-entropy settling: 원시지구와 테이아를 별도로 동역학적 정착.
3. Impact IC 조립 및 검증: 정착된 두 천체를 목표 충돌 기하로 배치.
4. SWIFT impact: fixed-entropy가 꺼진 충돌용 바이너리로 실제 거대 충돌.
5. HDF5 snapshot → Flask/Three.js 뷰어 → MP4.

WoMa의 정수압 프로파일 생성과 SWIFT settling은 서로 다른 작업이며, 같은 완료 상태로 합치지 않는다.

## 현재 병목

### 확인된 입력 파일 누락 문제

이전 충돌 실행은 실행 폴더에서 상대경로 입력 파일을 찾지 못해 중단됐다.

Reading ICs from file 'demo_impact_n50.hdf5'
errno = 2
No such file or directory
Error while opening file 'demo_impact_n50.hdf5'.

이후 파일을 발견하고 복사했다.
- 원본: /home/soulm/SWIFT/examples/Planetary/DemoImpact/demo_impact_n50.hdf5
- 복사본: /home/soulm/SWIFT/examples/Planetary/DemoImpactRun2/demo_impact_n50.hdf5

복사본 7.7 MB. h5py 열기 성공. 그룹: Header, PartType0, RuntimePars, Units. Header 입자 수: 118,466.

### 현재 Python / WoMa 검사 결과

사용자가 실행한 읽기 전용 진단 스크립트가 기존 가상환경을 발견했다.

- venv: /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv
- Python 3.14.4
- WoMa 1.5.0
- SEAGen 1.7
- NumPy 2.5.5
- Numba 0.68.1
- h5py 3.16.0
- SciPy 1.18.1
- Matplotlib 3.11.2
- Flask 3.1.3

이전 /usr/bin/python3 검사에서 WoMa 등이 발견되지 않은 것은 시스템 Python에만 해당한다. .venv에는 필요한 패키지 메타데이터와 모듈 경로가 확인됐다. 진단 스크립트는 find_spec 및 import metadata를 확인했으며, 실제 import와 생성 스크립트 실행은 별도 검증 대상이다.

추가 검증 스크립트: GPT/scripts/verify_python_stack.py.


## 작업 상태

| 단계 | 상태 | 근거 |
|---|---|---|
| T1 환경·바이너리 기준선 | 완료 (대체 기준 승인, 2026-12-01) | E-024/E-025/E-027, 이슈 #1 종료 |
| T9 WoMa·초기조건 검증 | 완료 (2026-12-01, IC 생성 RUN_ID 20261201a) | T9_VALIDATION.md 13절, E-034, Issue #9 Closed |
| WoMa/SEAGen 정수압 프로파일 생성 | 과거 설치 기록 / 현재 환경 미검증 | 예전 venv 설치 메모와 최근 시스템 Python 검사 차이 |
| 원시지구 정착 | 완료로 보고됨, 파일/로그 검증 필요 | 사용자 완료 보고 |
| 테이아 정착 | 완료로 보고됨, 파일/로그 검증 필요 | 사용자 완료 보고 |
| 결합 충돌 초기조건 찾기·복사 | 완료 | 파일 원본 발견 및 DemoImpactRun2 복사 |
| HDF5 형식 열기 | 성공 | h5py가 그룹과 Header 읽음 |
| 천체별 질량·속도·충돌각 검증 | 통과 (T2) | 0.8855/0.1328 M⊕, 45.05°, 접촉까지 3601.5 s — GPT/docs/T2_VALIDATION.md |
| YAML/EOS/MaterialID 검증 | MaterialID·EOS 통과, YAML 경로는 T3 | ID 400/402, 전 입자 압력오차 ≤0.33%; YAML/EOS 경로 검증은 T3 |
| T4 결합 HDF5 생성·독립 검증 | 완료 (2026-12-02, R99/B=45°/v_c=1.0 v_esc/t=3600 s) | `DemoImpactRun3/t4_combined_r99.hdf5`, STEP 4 PASS=42 FAIL=0 WARN=2 |
| T4 YAML 생성 | 확정 (2026-12-02, E-059 판) | 2,229 B, SHA `cea49271...`; 이전판·실패 로그 보존 |
| T4-1 SWIFT 충돌 계산 | 완료: **Engineering PASS / Scientific FAIL** (2026-12-02 16:25–18:57) | `T4_FINAL_REPORT.md`, 25 snapshots, 2,045개/1.5975% 경계 제거, 결합 56.9% |
| T4 과학 검증 | T4-1 FAIL (결합 0.9091%) / T4-2 **CONDITIONAL PASS** (결합 0.07756%, 비결합 89.051%) | 90% 기준 미완화. T4-2는 90%에 0.949%p 미달 |
| T4-2 BoxSize 4배 | 완료: **Engineering PASS / Scientific CONDITIONAL PASS** (2026-12-02 19:50–22:53) | `T4B_FINAL_REPORT.md`, 25 snapshots, 제거 909개/0.7083%, bound loss 0.07756% (잠정 목표 0.2% 달성), PASS=23 FAIL=0 WARN=0 |
| **T4 전체** | **CONDITIONAL PASS로 마감 (2026-12-03 00:25, A안 승인)** | T4-2를 v1.0 기준 충돌 결과로 채택. T4-1은 FAIL로 보존 |
| T4-3 (5배 박스) | v1.0 필수 작업 제외, 후속 민감도 실험으로 이관 | 별도 승인 전 실행 금지 |
| T5 3D 시각화 v1 | **완료 (2026-12-03)** | 4색 모드, WSL 적용 PASS, `t5_verify_viewer.py` checks=203 failures=0. T4 조건부 과학 상태 승계 |
| T4-2 충돌 HDF5 스냅샷 | 25개 보존, T4-2 43/43 | T24 33/33 MATCH; 35/43 기준선, no-baseline 8, Historical CONDITIONAL |
| Flask 서버 | **완료 (T5, 2026-12-03)** | 127.0.0.1:8765 LISTEN, 6개 라우트 HTTP 200 |
| 3D 뷰어 화면 | **완료 (T5, 2026-12-03)** | `/ic` BOTH, 원시지구 101,131개·테이아 17,196개 점 구름, 단면·읽기 전용 정상 |
| T6 충돌 스냅샷 재생 | **완료 (2026-12-03)** | 25개 스냅샷, 118,205개 입자, 충돌 애니메이션 PASS. Issue #6 CLOSED |
| T7 MP4 | **완료 (2026-12-03 14:14)** | v2 H.264 1280×720 30 fps `yuv420p`, 25/25 PASS + 사용자 육안 PASS. Issue #7 CLOSED |
| T8 재현성 | **OPEN — Sandbox 46/46, T14 계약 11/11, WSL runtime prototype 158/158, operational adoption deferred** | B1 Phase 2 13/13 + Phase 3 17/17 + Safety 16/16 = 46/46; B2 T14 positive 4/4 + negative 7/7 = 11/11; T12 종료 시점 30/30은 역사값. WSL 회귀 158/158 PASS, Manus 독립 증거 검증 45/45 PASS, WSL_RUNTIME_PROTOTYPE_VALIDATED / OPERATIONAL_ADOPTION_DEFERRED; 실제 WSL Registry/Supabase schema/D: 연동 미적용 |
| T12 T4-1 복구·T4-2 baseline | **CLOSED (2026-12-12)** | T4-1 NOT_RECOVERED / SEARCH_CLOSED_BY_USER; T4-2 43/43, 35/43 기준선, T24 33/33, no-baseline 8, CONDITIONAL |
| T13 D:\\SWIFT_DATA 저장소 | **OPEN — Stage 1 READONLY_BASELINE_RECORDED** | C:/D: different physical disks; D: 9p mount and empty root; WSL ext4 /dev/sdd 950G guest free recorded; D: write semantics, SQLite backup/restore, Google Drive verification pending |
| T14 Supabase 영구 장부 | **OPEN — P3** | PostgreSQL schema/RLS/events/incidents/local outbox 구축 대기 |
| T15 FHD 렌더링 | **OPEN — P4** | 1920×1080 FFmpeg streaming, 중간 PNG 장기 보관 금지 |

## 주요 실행 경로

- 원본 SWIFT: /home/soulm/SWIFT
- 정착용 worktree: /home/soulm/SWIFT-settling-build
- 정착 계산 디렉터리: /home/soulm/SWIFT-settling-build/examples/Planetary/DemoImpactInitCond
- 기존 예제: /home/soulm/SWIFT/examples/Planetary/DemoImpact
- 새 impact run: /home/soulm/SWIFT/examples/Planetary/DemoImpactRun2
- viewer: /home/soulm/SWIFT/universe_simulator

## 우선순위

완료된 과학 파이프라인(T1 → T9 → T10 → T2 → T3 → T4 → T5 → T6 → T7)은 반복하지 않는다. T12는 CLOSED이며, 다음 운영 플랫폼 순서는 **T8 → T13 → T14 → T15 → T11**이다. T8은 전 단계 공통 안전 Gate다.


## T1 Viewer 진단 추가 결과 — 2026-12-01

- 기존 .venv에서 h5py 3.16.0, NumPy 2.5.5, Flask 3.1.3 import 성공
- universe_simulator/app.py import 성공
- Viewer 기본 DATA_DIR은 기존 DemoImpact/snapshots이며 패턴 일치 스냅샷 14개
- DemoImpact 입력과 Run2 입력에서 Coordinates (118466, 3) 확인
- DemoImpact snapshot 0000/0001에서 Coordinates 확인
- Flask test client: /, /health, /api/snapshots, /api/snapshot/0 모두 HTTP 200
- /api/snapshot/0은 118,466 particles, position 355,398 values 반환
- DemoImpactRun2/snapshots는 현재 패턴 일치 파일 0개
- Flask test client 성공은 실제 서버 프로세스 또는 TCP port 8765 LISTEN 성공을 뜻하지 않는다. 실제 서버 기동 및 포트 검사는 미완료.

자세한 경로 규칙: PATH_POLICY.md.


## Flask 서버 실제 실행 결과 — 2026-12-01

- PID 54501이 127.0.0.1:8765에서 LISTEN 확인
- /, /health, /api/snapshots, /api/snapshot/0 실제 HTTP 요청 모두 200
- 기존 DemoImpact snapshots 14개, 첫 snapshot은 118,466 particles 및 355,398 position values
- 브라우저에서 로컬 Viewer 페이지와 SWIFT 데이터 연결 상태 표시 확인
- 시간 재생, 프레임 변경, 카메라/마우스 조작의 동작 및 실제 렌더링 성능은 아직 미검증
- 외부 네트워크 공개는 미수행. 현재 로컬 전용 127.0.0.1 바인딩을 유지한다.

실행 경로 정책: PATH_POLICY.md. 상세 실행 기록: EXECUTION_LOG.md E-021.

## SWIFT 바이너리 재빌드 기록 — 2026-12-01

- 기존 Impact/Settling `swift` 및 `swift_mpi` 4개 바이너리를 `/home/soulm/SWIFT-build-backups/20261201-172524`에 백업하고 `cmp`로 검증했다.
- Impact `/home/soulm/SWIFT`에서 `make -j8` 실행: `BUILD SUCCESS`.
- 재생성된 `swift`: 1,712,160 bytes (2026-12-01 17:27:17).
- 재생성된 `swift_mpi`: 2,401,816 bytes (2026-12-01 17:27:24).
- Impact config: `EOS_PLANETARY=1`, `PLANETARY_FIXED_ENTROPY` 미정의.
- Settling 재빌드는 미실행. `make -q` 및 최종 binary feature 검증은 남아 있다.

## E-023 — Codex Impact 재빌드 및 Make 최신 상태 검증 (2026-12-01)

사용자가 전달한 Codex 실행 보고서 기준:
- `/home/soulm/SWIFT`, detached HEAD `5a63f44eb`, 공식 origin 유지.
- `make -j1 V=1` 종료 코드 0, `make -q` 전 1 → 후 0. config.h의 앞선 touch에 따른 정상 재컴파일 요구 해소. 소스 수정 불필요.
- swift 1,712,160 bytes (17:54:20 KST), swift_mpi 2,401,816 bytes (17:54:59 KST), 실행 권한 755. EOS_PLANETARY=1, PLANETARY_FIXED_ENTROPY 비활성화 설정 재확인.
- 빌드 산출물 850개 갱신; LTO 직렬 처리 경고 2건, 빌드 성공. 기존 추적 파일 diff, 미추적 파일 크기·시각 및 설정 파일 체크섬 전후 일치 보고. Settling 바이너리 2개는 기존 백업과 일치.
- 원래 4개 백업 보존. 직전 Impact 바이너리 추가 백업 및 cmp 검증 위치: `/tmp/SWIFT-impact-codex.yeVuG9Ho/` (임시 경로). build.log, build.exit, changed-files.txt, make-query.exit도 이 위치에 있다고 보고됨.
- 판정: Impact 컴파일·링크·Make 최신 상태 통과. 원본 WSL 로그는 ChatGPT에서 직접 열지 못했으므로 사용자 전달 보고서에 근거한다. 실행 바이너리의 실제 기능 출력 및 Settling 최종 빌드 검증은 남아 있다. 물리 계산은 아직 승인하지 않는다. 임시 로그/백업은 지속 보관 위치에 복사·검증할 필요가 있다.


## E-024 — Settling 및 양쪽 바이너리 기능 검증 (2026-12-01)

사용자 전달 Codex 보고서 기준: 양쪽 detached HEAD 5a63f44eb, 공식 origin 유지. PLANETARY_SPH=1, EOS_PLANETARY=1, HDF5/GSL/METIS 활성. Settling만 PLANETARY_FIXED_ENTROPY=1. 네 바이너리 --help 종료 0, SWIFT 2026.04, GCC 15.2.0, HDF5 1.14.6, GSL 2.8; MPI Open MPI 5.0.10 및 METIS 5.1.0. Settling 배너 fixed-entropy 옵션 및 전처리 s_fixed/필수 Entropies 확인. 실제 settling 물리 동작은 미검증.

Settling make -j1 V=1 종료 0, 컴파일/링크 0건. 일반 make -q 전후 1. stamp-h1이 config.h보다 약 2.2ms 최신; 헤더 존재 확인 규칙이 실제 파일을 갱신하지 않음. src 최신 검사와 config.h를 오래된 것으로 간주한 개별 진단 쿼리는 0. 일반 make -q 1은 실제 컴파일 실패 증거가 아님. 기존 파일 변경 0개 보고. T1 최신 상태 기준 부분 충족, open 유지. 생성 헤더 규칙 변경이나 재빌드는 별도 승인 후 판단.

바이너리 SHA256 접두부: Impact swift 0b6c02127ae3, swift_mpi c69873fb3d11; Settling swift d1b6e353e361, swift_mpi d3c3dbd557b1. 모두 755. 영구 보관 및 SHA256 검증 보고: /home/soulm/SWIFT-build-backups/T1-impact-codex.OS54oAjU 및 /home/soulm/SWIFT-build-backups/T1-settling-codex.doB0iwve. 원본 로컬 로그는 ChatGPT가 직접 열지 못했으며 사용자 전달 보고서에 근거한다.


## E-025 — Automake 생성 헤더 의존성 감사 (2026-12-01)

사용자 전달 Codex 보고서 기준: Automake 1.18.1 기본 AC_CONFIG_HEADERS([config.h]) 생성 규칙에서 config.h: stamp-h1 의존성이 발생한다. config.status는 동일 내용 헤더를 보존하고 stamp를 기록한다. Settling stamp가 약 2.2ms 최신이어서 일반 make -q=1이지만 실제 make -j1 V=1은 두 차례 모두 0, 컴파일·링크 각각 0건. Impact와 Settling 규칙 동일. 임시 환경의 order-only 의존성 실험은 실제 헤더 변경 시 동일 실행에서 오브젝트 갱신 누락을 보여 적용하지 않았다. 생성 파일 및 소스 수정 없음. 양쪽 Git 상태, 설정, 바이너리 체크섬 전후 일치. Settling swift/swift_mpi --help=0, SWIFT 2026.04 및 fixed-entropy 옵션 재확인. 감사 증거: /home/soulm/SWIFT-build-backups/T1-settling-header-audit.Iu6x6WjF (SHA256 검증 보고). 원본 로컬 로그는 ChatGPT 직접 확인 불가.

권장 완료 기준 보완: 일반 make -q=0 또는 원인이 확인된 헤더 존재 확인 규칙에 한하여 실제 반복 make=0, 컴파일·링크 0건, 설정 및 바이너리 체크섬 일치, 실행 정보 검증을 함께 만족하면 증분 빌드 검증 통과로 인정. make -q=1 일반화 금지. 기존 엄격 기준 변경은 사용자 승인 대기; T1 open 유지. 실제 물리 계산은 T10/T4에서 별도 검증.

## T2 충돌 초기조건 물리 검증 결과 — 2026-12-01

- 판정: 통과. 상세 수치와 계산식은 [T2_VALIDATION.md](T2_VALIDATION.md).
- 표적 0.8855 M⊕, 충돌체 0.1328 M⊕ (목표 0.887/0.133 대비 −0.17%).
- 충돌각 45.05°, 상대속도/탈출속도 1.0008, 접촉까지 3601.5 s (목표 3600 s).
- MaterialID 400(forsterite)/402(Fe85Si15), 층 질량비 70/30. 전 입자 ANEOS 압력 대조 최대오차 0.33%.
- Entropies 데이터셋 없음(Flag_Entropy_ICs=0). 충돌 빌드는 fixed entropy가 꺼져 있어 문제 없음. T10 settling 입력으로는 사용 불가.
- SHA-256: 사용자 WSL 사본 일치 확인(2026-12-01). 미확인: T10 settling 산출물과의 provenance 연결.

## T1 종료 판정 — 2026-12-01

- 판정: 완료. 사용자가 대체 기준을 승인했다(근거 E-024, E-025, E-027).
- 엄격 기준(Settling 일반 `make -q=0`)은 Automake의 `config.h: stamp-h1` 규칙 때문에 config.status 실행마다 재발하여 재현 가능한 통과가 불가능하다.
- 대체 기준 충족: 실제 `make -j1 V=1` 종료 0(2회), 컴파일·링크 0건, 전후 바이너리 SHA-256 일치, `--help` 0 및 SWIFT 2026.04·fixed-entropy 배너.
- `make -q=1`은 일반화하지 않는다. 면제는 원인이 확인된 config.h/stamp-h1 규칙에만 적용한다.
- 이슈 #1 종료. 다음 단계는 T3(YAML·EOS 경로 검증)다.

## T9 진행 상황 — 2026-12-01 (Manus)

- 작업 순서 확정: T1 → T9 → T10 → T2 → T3 → T4 → T5 → T6 → T7, T8은 전 단계 적용. T3은 T10 이후로 보류.
- Manus 실행 환경 식별: 클라우드 컨테이너(분류 B). 사용자 WSL과 파일시스템 공유 없음. 상세는 ENVIRONMENT.md.
- 로컬 연동 조사: Manus Studio(My Computer)는 Windows 10·11과 macOS Apple Silicon만 지원하고 웹에서는 사용 불가. 현재 세션은 웹 클라이언트이며 등록된 로컬 기기가 없어 WSL 직접 접근 불가. 방식 B(GitHub 스크립트 전달) 채택.
- 정적 검증: 포크의 초기조건 스크립트 7개가 업스트림 `aeb96379e1`과 바이트 일치. 사용자 수정 없음.
- 물리 파라미터 표, 생성 흐름, 불일치 4건(WoMa 1.5.0 대 <1.5 요구, 입자 수 118,466 대 명목 102,000, run.sh의 python3, 스레드 28) 기록.
- WSL 증거 수집 스크립트 `GPT/scripts/t9_wsl_evidence.sh` 추가(읽기 전용).
- 판정: T9 부분 검증, Open 유지. WSL 결과 후 4·5·6번 확정.

## T9 WSL 증거 결과 — 2026-12-01 20:29

- 두 엔진 트리 모두 2026.04 릴리스(5a63f44eb), origin은 업스트림 SWIFTSIM/SWIFT. settling 트리의 make_init_cond.py는 사용자 수정본(adb40a8a), 나머지 5개 스크립트는 릴리스판과 일치.
- 천체별 IC, 프로파일, snapshots 디렉터리, 스냅샷 0005가 모두 없다. settling 로그 두 개는 11-30에 EOS 열기 실패로 시작 단계에서 종료됐다.
- 충돌 IC는 공식 배포본(02bf3451, N=118,466, 400:82,979/402:35,487)이며 T2와 일치.
- 결론: 로컬 WoMa 생성·settling은 성공 이력이 없다. T10의 정착 완료 전제는 성립하지 않는다. 다음은 make_init_cond.py 수정본 diff 확인 → IC 생성 승인 → settling.

## T9 후속 검증 결과 — 2026-12-01 20:37

| # | 항목 | 상태 | 요약 |
|---|---|---|---|
| 1 | YAML EOS 접근 | PASS | EoSTables 2종 읽기 가능, mtime 12-01 16:53 |
| 2 | E-017 대조 | PASS | 해시 2건 일치 |
| 3 | make_init_cond.py diff | INFO | 실질 변경은 `N = 10**6 → 10**5` 1줄, 줄바꿈은 LF 정규화(릴리스가 CRLF) |
| 4 | .bak 비교 | INFO | .bak은 `10**6` 원본 |
| 5 | 릴리스 대조 | INFO | 6개 일치, make_init_cond.py만 수정 |
| 6 | HDF5 검색 | INFO | target/impactor IC 없음, 충돌 스냅샷 14개 존재 |
| 7 | venv import | PASS | 6종 OK |
| 8 | WoMa API | PASS | 함수·시그니처 일치, MISSING 0 |
| 9 | run.sh | INFO | 시스템 python3(venv 아님), threads 28 |
| 10 | T10 입력 | INFO | 4종 미생성 |

핵심 판단: 사용자 수정은 의도된 해상도 하향(릴리스 10**6 → 10**5)이다. EOS 접근성은 해결됐다. 남은 블로커는 run.sh가 venv가 아닌 시스템 python3를 호출하는 것과 IC 미생성이다. WoMa는 패키지 내 자체 EOS 테이블을 쓰므로 SWIFT EoSTables 복사는 불필요하다. 다음은 IC 생성 준비 보고 후 승인 대기다. T9는 Open 유지.

## T9 종료 — 2026-12-01 20:57

- 자체 IC 생성 성공: 원시지구 101,131 입자/5.2855, 테이아 17,196 입자/0.7915, 합계 118,327. 생성·검증 exit 0, FAIL 0.
- 공식 배포본 대비 입자 −139(0.117%), 질량 오차 1% 이내. MaterialID 400/402, Entropies 존재.
- T9 완료 기준 7항목 충족, Issue #9 Closed. T10은 IC_run_20261201a를 입력으로 사용한다(계획: T10_PLAN.md).

## T10 준비 — 2026-12-01 21:03

- 입력 IC: IC_run_20261201a (원시지구 101,131/테이아 17,196 입자).
- 실행 설계·검증 기준·중단/재개 절차는 T10_PLAN.md에 정리. 스크립트 2종 배포(E-035).
- 뷰어: 기존 universe_simulator에 /ic 페이지를 추가하는 패치 스크립트 배포. 기존 충돌 뷰어 유지.
- 상태: 사전 검증 대기, 실제 계산은 별도 승인 후.

- 2026-12-01(E-039): IC 뷰어 검은 화면 원인 규명(WoMa 박스 중심 좌표) 및 v2 렌더링 수정 스크립트 배포. WSL 화면 검증 대기.
- 2026-12-01(E-040): T10 실행 스크립트 v2(블록 단위 YAML 편집, RUN_ID 디렉터리, 추세 INFO). IC 뷰어 실제 렌더링 확인 완료. 실제 계산은 승인 대기.
- 2026-12-01(E-041): T10 실제 결과(양쪽 exit 0, 6스냅샷) 확인. 검증 v3: restart 재귀 탐색, KE=0 N/A 처리, statistics 에너지 출력, 읽기 전용 verify 스크립트 추가.

## T10 완료 — 2026-12-02
- 사용자 승인 기준 적용: KE 10% 기준 유지, IC KE=0이면 N/A, `|ΔE_tot|/|E_tot0| < 1%` 대체 합격 기준, `KE/|E_tot|`는 보조 진단. 예외는 T10 한정.
- target 101,131입자: E_tot 변화 0.2619%, KE/|E_tot| 1.209e-05, 마지막 R90 -0.091%, 기본 7항목 PASS, restart 33,135,839 B.
- impactor 17,196입자: E_tot 변화 0.8800%, KE/|E_tot| 4.853e-05, 마지막 R90 -0.131%, 기본 7항목 PASS, restart 6,276,639 B.
- IC KE=0과 첫 출력 KE 차이는 내부 속도 발생에 의한 것이며 균일 병진이 아니다. 첫 출력은 SWIFT 첫 출력 이벤트다.
- `t10_energy_diag.sh` statistics 대응을 시간 기준으로 수정하고 11행 가짜 통계로 회귀 테스트 통과.
- Issue #10 종료 코멘트·Close 완료(soul047/SWIFT_0#10, 코멘트 7315530806). 다음 티켓은 T3(충돌 YAML·EOS 경로 검증).

## T3 완료 — 2026-12-02
- 실제 WSL 사전검증: PASS=34, FAIL=0, WARN=1(보존 중인 기존 변경 6개), INFO=23, exit 0.
- YAML 33키, time_end 54000, 스냅샷 28개 예상, Restarts 비활성. 입력 HDF5 118,466입자, MaterialID 400/402 = 82,979/35,487.
- EOS 두 파일 SHA-256 `81ca291e…`/`db28af22…`, version_date 20220714, 토큰 구조 충족. 빌드 `EOS_PLANETARY=1`, `PLANETARY_FIXED_ENTROPY` 비활성.
- 판정: T3 완료·Issue #3 Closed. T4 실제 충돌은 별도 승인 전까지 금지. T4 전 새 출력 디렉터리 사용 권장(기존 snapshots 내용 미확인).
## T4 사전검증·변환 설계 — 2026-12-02
- 실제 WSL T4 사전검증(사용자 보고): PASS=30, FAIL=0, WARN=9, INFO=55, **CONDITIONAL PASS**. T4 완료 아님.
- 변환 초안 `t4_build_combined_ic.py`: dry-run 기본, 필드명 변환, target ID 보존·impactor 재부여, COM 재정렬·WoMa 충돌 배치, Header/Units/BoxSize 통합.
- 가짜 HDF5 회귀 `t4_conversion_regress.sh`: PASS=18, FAIL=0(속도 단위 회귀 포함). 실제 T10 HDF5에는 미적용.
- YAML 초안 `T4_YAML_DRAFT.yml.txt`: 86400 s·3600 s 스냅샷·600 s 통계·restart 1은 제안이며 미승인.
- 미확정: B=45°, v_c=1 v_esc, t=3600 s, R99.
- 실제 WSL T10 DRY-RUN(1차): PASS=34, FAIL=1, WARN=2. FAIL은 충돌 기하(`b=1.242591`, `B=None`, `t=8033.494 s`). 실제 결합 HDF5 미생성, T10 원본 SHA 불변.
- 원인: WoMa SI m/s → SWIFT 코드 속도 변환에서 `100 cm/m` 누락(정확히 100배 작음). 접촉 시간 8033 s는 그 결과이고, 초기 `b/rc=1.2426`은 접촉 기준 `b≈0.7071`을 초기값으로 오판한 것이다. 에너지 1.2314e37 J는 before/after 배치가 달라 생긴 설계 차이이지 보존 실패가 아니다.
- 수정: `si_velocity_to_code()` 추가, 래퍼를 접촉 b/B·`rp<=rc` 판정으로 변경, RK4 폴백·에너지 항목 분리·설계값 비교 추가. 코드 커밋 `5ec26b64…`, E-048. 가짜 래퍼 시험 PASS=37, FAIL=0, WARN=2.
- 수정본 실제 WSL 재실행(2026-12-02 11:33): **PASS=38, FAIL=0, WARN=3, exit 0**. 결합 HDF5 미생성, T10 원본 SHA 불변. 접촉 b/rc=0.7070989, 접촉 B=44.99936°, t=3599.969 s, v_rel=5228.17 m/s(포물선 초기속도와 0.0016% 일치). target/impactor 벌크 속도는 예상값과 정확히 일치. 내부 KE before=after.
- WARN 3건: 입력 총 운동량(상대 5.15e-7), 결합 후 총 운동량(상대 9.4e-12), 미승인 기하. 물리적 실패 아님. 상대 운동량 기준은 제안만 하고 미적용.
- 판정: **DRY-RUN 기술 검증 통과, T4 전체는 CONDITIONAL PASS 유지.** 다음은 물리조건(B=45°, v_c=1 v_esc, t=3600 s, R99) 승인과 결합 HDF5 생성 승인. 그 전에는 결합 HDF5 생성·SWIFT 실행 금지.

## T4 반경 민감도 분석 준비 — 2026-12-02 (Manus)
- 사용자가 WSL에서 R50/R90/R99/Rmax DRY-RUN을 실행해 `/tmp/T4_RADIUS_COMPARE.sc1gw5`에 JSON 4개를 생성했다. 원본 SHA-256 사전·사후 동일, 결합 HDF5 미생성.
- 읽기 전용 도구 `GPT/scripts/t4_radius_report.py`, 절차 문서 `GPT/docs/T4_RADIUS_SENSITIVITY.md` 추가. 도구 커밋 `3eeeafca…`, SHA-256 `ab9f9a1f…`.
- 실제 JSON 수치는 아직 미확보. 추정으로 표를 채우지 않으며, 사용자 실행 출력을 받은 뒤 Rmax/R99 차이·외곽 입자 민감도·R99 타당성·반대 의견을 분석한다.
- T4는 **CONDITIONAL PASS 유지**. 결합 HDF5 생성·YAML 확정·SWIFT 충돌 계산·T4 완료·T5 이후 착수는 별도 승인 전까지 금지.

## T4 반경 민감도 감사 결과 — 2026-12-02 (Manus)
- 실제 JSON 요약 기준 target/impactor 반경: R50 4,433.31/2,608.42 km, R90 5,949.90/3,425.26 km, R99 6,178.42/3,431.73 km, Rmax 6,187.98/3,444.81 km. 접촉거리는 7,041.73/9,375.16/9,610.15/9,632.79 km.
- 독립 이체 적분(WoMa 재구성 + DOP853, G=6.67430): 네 모드 모두 접촉각 44.9993–44.9994°, v_c/v_esc 0.999995, 접촉시간 3,599.969–3,599.971초, `r_p/r_c=0.499986`(포물선·45° 해석값 0.5와 일치). R99는 E-049와 접촉시간 0.002초, 접촉각 0.0000004°, 근점 0.001 km 이내로 일치.
- Rmax/R99 차이는 접촉거리 +22.64 km(+0.236%), 초기 분리거리 +9.04 km(+0.030%), 초기 상대속도 −0.796 m/s(−0.015%), 접촉시간·각도·속도비는 사실상 0. 충돌 결과 영향 가능성 낮음.
- Rmax 합 기준 외곽 중첩 상한: R50 2,591 km(36.8%), R90 258 km(2.75%), R99 22.64 km(0.236%), Rmax 0. R50/R90은 최초 접촉 초기조건으로 부적합.
- T2 45.05°/1.0008 v_esc/3,601.5 s와 T4 R99 44.99936°/0.999995 v_esc/3,599.97 s는 0.05°/0.08%/1.5초 차이로 일관. 차이 원인은 이번 감사에서 추적하지 않았다.
- 판정: **R99 권고 확정 가능(조건부).** 외곽 1% 입자의 boundness와 22.64 km 중첩 대 SmoothingLength 비교가 남은 조건. T4는 CONDITIONAL PASS 유지. 실제 결합 HDF5 생성·SWIFT 실행·T4 완료·T5 이후 착수는 승인 전 금지.

## T4 R99 외곽 1%·SmoothingLength 감사 준비 — 2026-12-02 (Manus)
- R99 확정 전 마지막 읽기 전용 감사 스크립트 `GPT/scripts/t4_r99_boundary_audit.py` 작성. 커밋 `35a119073`, SHA-256 `517b8d234a9fb3dab19e3513da627b0f02a7b1ee18a754ff03470afb2654fc62`.
- T10 target/impactor 최종 스냅샷의 `r>R99` 외곽 1% 입자 수·질량·밀도·MaterialID·ParticleID·속도·Potentials boundness(보조: 구형 M_enc 근사), `ProgenitorParticleIDs`/`SplitCounts`/`SplitTrees` proxy, low-density heuristic, radial profile, SmoothingLengths 통계, 22.64 km 및 천체별 9.56/13.08 km 중첩 대 h 비율, cKDTree h/nn, E-049 접촉 방향 분석.
- 문서 `GPT/docs/T4_R99_BOUNDARY_AUDIT.md`에 방법·실제 값 표·제안 판정 기준(A/B/C)·과학적 불확실성 기록. 이후 E-053에서 실제 WSL 출력 값으로 완성했다.
- 다음: 사용자가 고정 URL로 WSL 실행 → stdout + `/tmp/t4_r99_boundary_audit.json` 제출 → Manus가 실제 값으로 A/B/C 판정(E-053).
- 현재 T4는 CONDITIONAL PASS 유지. 실제 결합 HDF5 생성·SWIFT 실행·T4 완료·T5 이후 착수는 승인 전 금지.

## T4 R99 외곽 1%·SmoothingLength 최종 감사 — 2026-12-02 (Manus)
- WSL 읽기 전용 감사 완료. 스크립트 `2026-12-02.3`, 커밋 `35a119073ec66779fed3146ed7e001dd0b93be70`, SHA-256 `517b8d234a9fb3dab19e3513da627b0f02a7b1ee18a754ff03470afb2654fc62`. 입력 SHA-256 전후 동일.
- Target: R99 6,178.419 km, Rmax 6,187.977 km, 외곽 1,011입자(0.9997%), 질량 5.284058e22 kg(0.9997%), 외곽/전체 밀도 비 0.710, bound 1.000, h_outer median 314.992 km, 22.64/h_outer 0.0719, h/nn 2.174.
- Impactor: R99 3,431.733 km, Rmax 3,444.813 km, 외곽 171입자(0.9944%), 질량 7.872094e21 kg(0.9945%), 외곽/전체 밀도 비 0.902, bound 1.000, h_outer median 303.835 km, 22.64/h_outer 0.0745, h/nn 1.362.
- Low-density candidate 0, SplitCounts nonzero 0. 외곽 1%는 bound·고밀도 외곽 껍질이며 fluff/collar 증거 없음.
- 22.64 km 겹침 lens 질량 상한은 target 1.1–1.6e19 kg, impactor 1.1–1.2e19 kg으로 총질량의 10^-6–10^-5 수준. SPH h의 7.2–7.5%.
- R99 vs Rmax: 접촉거리 +22.638 km(+0.2356%), 접촉시간 +0.0019 s, 접촉각 ≈0, 접촉속도비 +1.3e−6.
- 판정: **A. R99 공식 기준 채택 권고.** T4는 CONDITIONAL PASS 유지. 실제 결합 HDF5 생성·T4 YAML 확정·SWIFT 충돌 계산·T4 완료·T5 이후 착수는 사용자 별도 승인 전 금지.

## T4 R99 실제 결합 HDF5 생성·독립 검증 — 2026-12-02 (Manus)
- 사용자가 R99를 T4 공식 반경으로 채택하고 실제 결합 HDF5 생성·독립 검증까지 승인했다. 적용 조건은 R99, B=45°, v_c=1.0 v_esc, t=3600 s, T10 final settling 입력이다.
- STEP 1 사전점검 **PASS=19 FAIL=0 WARN=4**, `DemoImpactRun3` 새로 선택. STEP 2 실제 DRY-RUN **PASS=38 FAIL=0 WARN=3**, 결합 HDF5 미생성, 입력 SHA 불변. 접촉 b/rc=0.707098901, B=44.999361497°, t=3599.969436 s.
- STEP 3 실제 생성: `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_combined_r99.hdf5`, **5,586,659 B**, SHA-256 `af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28`. N=118,327, 총질량 6.07707027991637 code, MaterialID 400:82,843/402:35,484, ParticleID target 0..101130 보존·impactor 101131..118326 재부여·전역 중복 0, BoxSize 63.71. 입력 SHA-256 전후 동일.
- STEP 4 독립 검증 **PASS=42 FAIL=0 WARN=2 INFO=4, status=PASS**. 10개 항목 전부 PASS. 내부 KE 출력 2.374816875e-09 vs 입력 2.374816860e-09 (rel 6.329e-09). COM-box centre 3.468e-13, momentum norm 1.570e-12 code.
- WARN 2건: `RuntimePars/PeriodicBoundariesOn` 없음, `ProgenitorParticleIDs` 전역 중복 17,196개(원본 ID 보존 설계). T4 YAML에서 `periodic: 0`을 명시하고 SWIFT Planetary IC 리더의 `Flag_Entropy_ICs=0`/Entropies 우선순위와 Progenitor ID 취급을 실행 전 확인해야 한다.
- 상세: `GPT/docs/T4_COMBINED_IC_BUILD.md`. **T4는 CONDITIONAL PASS 유지.** T4 YAML 최종 확정·SWIFT 충돌 계산·T4 완료·T5 이후 착수는 별도 승인 전 금지. 결합 HDF5는 Git에 추가하지 않았다.

## T4 YAML 확정 전 읽기 전용 사전점검 — 2026-12-02 (Manus)
- 스크립트 `GPT/scripts/t4_yaml_preflight.py` 커밋 `9371d21144c3b6dbe412dfb7b1e3aae318f69a6c`, SHA-256 `5f520c6e82f7f13b908af9ea6c88864fbe4844a390b344477f15cac3079b6f73`. YAML 초안을 메모리에서만 `r99`로 치환하고, YAML 파일을 쓰지 않으며 `swift`를 실행하지 않는다.
- 검사: `file_name`↔`t4_combined_r99.hdf5`, `periodic: 0`, Units 5종과 `U_t=U_L/UnitVelocity`, HDF5 크기·SHA-256·N·총질량·Header·필수 필드·ID, EOS 두 파일 SHA-256, `swift`/`config.h`, SWIFT 소스의 periodic·entropy·Progenitor 처리, 출력 경로 충돌.
- 소스 확인: `swift.c` 1106–1107행이 YAML `InitialConditions:periodic`을 직접 읽음. impact 빌드는 `PLANETARY_FIXED_ENTROPY` 미정의라 `Entropies`를 읽지 않고 `InternalEnergy`를 사용하며, `Flag_Entropy_ICs=0`이면 `space_convert_quantities()`로 entropy를 계산. `ProgenitorParticleIDs`는 출력 전용이라 입력 전역 중복을 요구하지 않음.
- 가짜 합성 HDF5 회귀(실제 T4 결과 아님): **PASS=62 FAIL=0 WARN=5 INFO=6, status=PASS, exit 0**. 부정 회귀(잘못된 파일명·기존 snapshots/statistics/YAML): **FAIL=4, status=FAIL, exit 1**. YAML 파일은 생성되지 않았다.
- 실제 WSL 실행은 아직 하지 않았다. 다음 명령은 `T4_YAML_PREFLIGHT.md` 7절의 고정 커밋 URL·SHA-256 검증 명령이다.
- **T4는 CONDITIONAL PASS 유지.** YAML 최종 확정, SWIFT 충돌 계산, T4 완료, T5 이후 착수는 별도 승인 전 금지.

## T4 YAML 사전점검 실제 WSL 1차 결과 — 2026-12-02 (Manus)
- 실제 WSL 결과: **PASS=61 FAIL=1 WARN=5 INFO=6, status=FAIL, exit 1**. 유일한 FAIL은 `YAML missing keys | SPH.delta_neighbours`.
- 실제 PASS 확인: 결합 HDF5 5,586,659 B·SHA-256 `af570fdf...`·N=118,327·총질량 6.07707027991637·`Flag_Entropy_ICs=0`·MaterialID 400:82,843/402:35,484·EOS 두 파일 SHA-256·`swift` 1,712,160 B·`config.h` impact 설정·제안 YAML 부재.
- 원인: WSL 공식 YAML 33키와 저장소 사본 32키의 차이인 `SPH.delta_neighbours`는 SWIFT가 `SPH:resolution_eta`·`SPH:h_tolerance`에서 파생 계산한다. T4 초안에 없는 것은 결함이 아니다.
- 수정: 검사기 버전 `2026-12-02.2`, 커밋 `6e021c6f...`, SHA-256 `0debee1a...`. 파생 키 누락을 `YAML derived keys` INFO로 분리. 수정 후 합성 회귀 **PASS=62 FAIL=0 WARN=5 INFO=7, status=PASS**.
- 1차 수정 직후에는 실제 WSL 재실행 전이었고, 이후 2차 실행에서 PASS=62 FAIL=0을 확인했다. YAML 파일은 생성되지 않았고 `swift`는 실행되지 않았다. **T4는 CONDITIONAL PASS 유지.**
- 2026-12-02 15:42 실제 WSL 2차 실행: **PASS=62 FAIL=0 WARN=5 INFO=7, status=PASS, exit 0**. `YAML missing keys` PASS, `YAML derived keys` INFO, `IC file_name`·`combined SHA-256`·`proposed YAML absent` PASS. YAML 파일 미생성, `swift` 미실행.
- 판정: **T4 YAML 확정 전 읽기 전용 사전점검 PASS.** 다음은 T4 YAML 실제 생성 승인, 그다음 SWIFT 충돌 계산 별도 승인. **T4는 CONDITIONAL PASS 유지.**
## T4 YAML 실제 생성 — 2026-12-02 (Manus, E-056)
- 사용자 승인(15:45) 후 생성 스크립트 `GPT/scripts/t4_write_yaml.sh`(커밋 `7c177118...`, SHA `c9685cba...`)로 실제 WSL에서 생성했다.
- 결과: **PASS=41 FAIL=0, STATUS=PASS, exit 0**. `yaml_written=True`, `swift_not_run=True`.
- 출력: `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_impact_r99.yml`, 2,202 B, SHA-256 `5f8a8d4edd2a2d9d51ddccf0d0878c4029cefcff1fd2b918bc151424b74b9581`. 리프 키 34개, `<RUN_ID>`·PROPOSAL 잔존 0.
- 결합 HDF5 SHA-256 실행 전후 `af570fdf...` 동일. EOS 두 파일 경로 확인.
- 승인 값: `time_end=86400`, snapshot 3600 s, statistics 600 s, restart 1 h/onexit.
- 다음 단계: YAML 머리말 수정판 재생성 후 `swift -t 8 t4_impact_r99.yml` 실행. 그 전까지 **T4는 CONDITIONAL PASS 유지.**
## T4 SWIFT 첫 실행 CLI 오류와 수정 — 2026-12-02 (Manus, E-057)
- 15:56 첫 실행: **SWIFT_EXIT=1**, `Error: no parameter file was supplied.`로 즉시 종료. snapshots·restart·statistics 없음, 입력 SHA 불변.
- 원인: SWIFT 2026.04에서 `-f`는 `--cpu-frequency`이고 파라미터 파일은 위치 인자다. YAML 머리말의 명령이 잘못이었다.
- 수정: 생성·실행 스크립트를 `swift -t 8 t4_impact_r99.yml`로 고치고, YAML 머리말 수정판 기대 SHA를 `ea9efff1...`로 갱신.
- 보존: 기존 YAML `5f8a8d4e...`와 실패 로그 `swift_run.log`는 이름을 바꿔 남긴다. 삭제하지 않는다.
## T4 YAML 머리말 수정판 재생성 — 2026-12-02 16:02 (Manus, E-058)
- 결과: **PASS=41 FAIL=0, STATUS=PASS, exit 0**. 새 YAML 2,199 B, SHA-256 `ea9efff1...`, 결합 HDF5 SHA `af570fdf...` 불변.
- 기존 YAML(2,202 B, `5f8a8d4e...`)과 실패 로그(8,007 B)는 이름을 바꿔 보존. 삭제 없음.
- 다음: `swift -t 8 t4_impact_r99.yml` 포그라운드 재실행.
## T4 SWIFT 두 번째 실행 실패(모드 플래그)와 수정 — 2026-12-02 16:03 (Manus, E-059)
- 두 번째 실행: **SWIFT_EXIT=1**, `Error: At least one of --hydro, --external-gravity or --self-gravity must be chosen.`
- 원인: SWIFT 2026.04는 실행 모드 플래그가 필요하다. T10 성공 명령은 `--hydro --self-gravity --threads=8`이었다.
- 수정: 생성·실행 스크립트에 같은 플래그를 넣고, YAML 머리말 수정판 기대 SHA를 `cea49271...`로 갱신. 기존 YAML·실패 로그는 보존.
- 2026-12-02 16:25–18:57 T4 실제 충돌 계산: **SWIFT_EXIT=0**, t=86,400 s, 스냅샷 25개, restart 1개. **Engineering PASS** (질량 잔차 -1.94e-10, 에너지 잔차 -0.106%, 원본 SHA 불변), **Scientific FAIL** (제거 1.5975% 중 결합 56.9% = 전체 0.9091% 인공 손실). 최종 잔존 98.40%. T4-2(BoxSize 4배, 254,840 km) 권고. 상세: `T4_FINAL_REPORT.md` (E-060).
- 2026-12-02 19:35 T4-2 준비 완료(실행 전): 빌더에 `--box-size-code` 추가(기본 동작 불변, SHA `6c059cac...`), 합성 회귀 **PASS=23 FAIL=0**, 독립 감사 `t4b_audit.py` 합성 24/24 PASS, 읽기 전용 사전검증 `t4b_preflight.sh` 합성 **PASS=21 FAIL=0**. 실제 결합 HDF5·SWIFT 실행 없음. BoxSize 254.84 code(254,840 km), 나머지 조건 유지. 계획: `T4B_PLAN.md` (E-061).
- 2026-12-02 19:41 T4-2 실행 도구 준비: `t4b_build_combined.sh`(합성 15/15), `t4b_write_yaml.sh`(39/39), `t4b_run_swift.sh`(16/16), `t4_final_verify.py`에 `--tag` 추가. 실제 결합 HDF5·SWIFT 실행 없음. 다음은 빌드 명령 (E-062).
- 2026-12-02 19:48 T4-2 결합 HDF5 생성 PASS: `DemoImpactRun4/t4_combined_r99_box4.hdf5`, SHA-256 `a2b87984...`, 빌드 검증 PASS=15 FAIL=0, STEP 4 FAIL=0, T4-1/T10 불변. `swift` 미실행. 다음은 YAML 생성 (E-063).
- 2026-12-02 19:49 T4-2 YAML 생성 PASS: `t4_impact_r99_box4.yml`, SHA-256 `11553465...`, 39/39 PASS, 34키·EOS·결합 SHA 검증. `swift` 미실행. 다음은 실제 충돌 계산 (E-064).
- 2026-12-02 22:53 T4-2 SWIFT 완료: SWIFT_EXIT=0, t=86,400 s, step 18,161, 벽시계 약 3시간 03분. 최종 입자 117,418개, 제거 909개(T4-1 2,045개 대비 55.6% 감소). 입력 SHA 불변. 다음은 최종 검증 (E-065).
- 2026-12-03 00:05 T4-2 최종 검증: Engineering PASS / Scientific CONDITIONAL, PASS=23 FAIL=0 WARN=0. T4-1 Scientific FAIL에서 개선. 정확한 bound loss·질량·에너지 수치는 JSON 추출 후 보고서에 기록 (E-066).

## T4-2 최종 결과 — 2026-12-03 (Manus)

- 최종 검증: **Engineering PASS / Scientific CONDITIONAL**, PASS=23 FAIL=0 WARN=0. JSON `/tmp/t4b_final_verify.json`.
- 제거 909개, 질량 0.043046350 code(전체의 0.7083%). MaterialID 400: 902 / 402: 7. 비결합 89.051%, 결합 10.949%, 외향 100%.
- 전체 대비 결합 손실 **0.07756%** → 잠정 목표 0.2% 이하 달성(2.58배 여유). 단, 공식 승인 기준은 아니다.
- 최종 117,418개, 질량 6.034023886 code(99.29%). T4-1은 98.40%.
- 에너지: E_tot -1.79873896e-4 → -1.80280869e-4(-0.2263%), 제거 에너지 4.939143e-7, 잔차 -8.69413e-8(**-0.0483%**). 질량 잔차 상대 1.85e-11.
- Scientific CONDITIONAL 원인: 비결합 89.051%가 90% 문턱에 0.9489%p 미달. 제거 질량 0.7083%는 1% 이하이므로 질량 조건은 해당 없음.
- T4-1 대비: 제거 2,045→909개(-55.6%), 결합 손실 0.9090%→0.07756%(11.7배 감소), 최종 질량 98.40%→99.29%, 에너지 잔차 -0.106%→-0.0483%.
- T4-1 결합 손실 보정 최종 질량 99.31%와 T4-2 실제 99.29%는 0.02%p 이내로 일치. 4배 박스가 손실을 거의 포화시켰음을 시사.
- 상세 보고서: `GPT/docs/T4B_FINAL_REPORT.md`. **T4 완료 처리 없음** — 사용자 승인 대기.

## T4 마감 및 T5 준비 — 2026-12-03 (Manus)

- 사용자 A안 승인(00:25): T4-2를 SWIFT_0 v1.0 기준 충돌 결과로 채택하고 T4를 **CONDITIONAL PASS**로 마감.
- 공식 기록: T4-1 Engineering PASS / Scientific FAIL, T4-2 Engineering PASS / Scientific CONDITIONAL PASS, T4 전체 CONDITIONAL PASS.
- 90% 비결합 기준은 완화하지 않음. T4-2 비결합 89.051%로 0.949%p 미달, 엄격 Scientific은 CONDITIONAL 유지.
- 핵심 결과: bound loss 0.07756%, 에너지 잔차 -0.0483%, 최종 질량 99.29%. T4-1 결합 보정 99.31%와 0.02%p 이내 수렴.
- T4-3(5배 박스)은 v1.0 필수 제외, 후속 민감도 실험으로 이관. 별도 승인 전 실행 금지.
- T4-2 산출물 보존 매니페스트 `GPT/docs/T4B_ARTIFACT_MANIFEST.md`, T5 준비 계획 `GPT/docs/T5_PLAN.md` 작성.
- T5는 준비 단계다. 읽기 전용 사전검증 전에는 서버 기동·HDF5 수정·SWIFT 계산을 하지 않는다. T5 이후도 T4의 조건부 과학 상태를 승계한다.

## T5 완료 — 2026-12-03 (Manus)

- Flask 서버: `127.0.0.1:8765` LISTEN, 6개 라우트(`/`, `/health`, `/ic`, `/api/ic/list`, `/api/ic/particles/target`, `/api/ic/particles/impactor`) 모두 HTTP 200.
- `/ic` 3D 뷰어: BOTH 화면에서 원시지구 101,131개·0.8850 M⊕, 테이아 17,196개·0.1325 M⊕ 점 구름 표시. 단면 슬라이더·읽기 전용 라벨 정상.
- 원본 HDF5 mtime: target 2026-12-01 23:26:39, impactor 23:27:56. 브라우저 확인(2026-12-03 00:41) 이전이므로 T5 중 쓰기 없음.
- HDF5 SHA-256 기준선: target `594d18919ea0cae8e5809b5ea18517a693f4377b479c5901b16ec3e5a29306ae`, impactor `cc6c255ecdedc26827d4e15fe2a264ed06891822f19ad0713894e1e6f7062080`.
- T5 완료. 다음은 T6 충돌 스냅샷 재생 준비. T5/T6 산출물은 T4의 CONDITIONAL PASS 상태를 승계한다.

## T6 충돌 재생 — 2026-12-03 (Manus)

- 서버 데이터 디렉터리를 `DemoImpactRun4/snapshots`로 전환하고 `SWIFT_SNAPSHOT_PATTERN='t4_impact_r99_box4_*.hdf5'`로 재기동.
- viewer 단위 조회 버그 수정: `/Header`에 없으면 `/Units`의 `Unit length in cgs (U_L)`을 읽도록 패치. 백업 `app.py.bak_T6UNIT_20261203_010333`.
- `/api/snapshots` 25개, `/api/snapshot/0·12·24` 입자 수 118,327/118,220/117,418, 좌표 범위 -20.2~19.4 Earth radii 확인.
- 브라우저 `/`에서 14/25 프레임, 118,205개 입자, 파란색·하얀색 충돌 애니메이션 정상. 시각 품질은 T7에서 개선 여지.
- T6 기능 PASS. 마지막 스냅샷 mtime/SHA 기준선 기록 후 완료 처리.

## T6 완료 — 2026-12-03 (Manus)

- `/` 충돌 뷰어에서 T4-2 25개 스냅샷 로드, 14/25 프레임 118,205개 입자, 파란색·하얀색 애니메이션 정상.
- viewer 단위 버그 수정(`/Header`→`/Units`), 백업 `app.py.bak_T6UNIT_20261203_010333`.
- 스냅샷 mtime 0000 2026-12-02 19:50:30 / 0013 21:25:05 / 0024 22:53:49, 브라우저 확인 01:06 이전이므로 쓰기 없음.
- SHA 기준선: 0000 `e26ce6f8...`, 0013 `8e4ac0e9...`, 0024 `255feafc...`.
- T6 완료. T7 MP4 제작 준비. T4 CONDITIONAL PASS 상태 승계.

## T7 준비 — 2026-12-03 (Manus)

- T6 완료에 따라 T7 MP4 제작 준비 착수. 계획: `GPT/docs/T7_PLAN.md`.
- 우선 기존 viewer 녹화(WebM) → FFmpeg H.264 MP4 경로를 검토. 제안 1280×720, 30 fps, 1×, 출력 `DemoImpactRun4/T7_collision.mp4`.
- 다음: ffmpeg/ffprobe 설치, viewer 녹화 코드, 서버 health 읽기 전용 확인. 패키지 설치는 별도 승인.
- T4 CONDITIONAL PASS 라벨 유지.
## T5 3D Scientific Visualization v1 — 2026-12-03 (Manus)
- 상태: **코드·클라우드 검증 완료 / WSL 적용 대기**.
- 기존 2중 AdditiveBlending(파란 glow + 흰 core)을 단일 Points + 정점 색상 + depthWrite=true로 교체. 118,327개 모의 데이터에서 중앙 흰색 과노출 제거.
- 색상 모드 4종: MaterialID(400 forsterite/402 Fe85Si15), Density(g/cm³, log), Specific Internal Energy(erg/g, 온도 아님), Origin(ParticleID target 0..101130/impactor 101131..118326).
- 기존 `/api/snapshot/<index>`, 재생·일시정지·시간 이동·녹화·OrbitControls 유지. 새 `/api/snapshot/<index>/full`, `/api/snapshot/meta` 추가.
- HDF5·YAML·SWIFT 계산 변경 없음. WSL 서버 재시작은 아직 하지 않음. 적용·검증 명령은 `GPT/docs/T5_VISUALIZATION_V1.md`.
- 실제 T4-2 25개 스냅샷 검증은 재시작 후 `GPT/scripts/t5_verify_viewer.py`로 수행. T4 CONDITIONAL PASS 승계.
## T5 v1 WSL 적용 — 2026-12-03 01:44 (Manus)
- 적용 스크립트 **PASS**: checks=13 failures=0, backup `.bak_T5VIS_20261203_014424`.
- app.py T5 블록 삽입, static 3파일 교체, style 추가, import OK. HDF5/YAML SHA 5개 unchanged.
- 기존 서버는 아직 old app.py. 재시작 전 새로고침은 레거시 모드. 재시작 승인 대기.
## T5 v1 실제 데이터 검증 — 2026-12-03 01:51 (Manus)
- 서버 재시작 PID 12259, `/api/snapshot/meta` count=25, density 0.0192–12.322 g/cm³, ie 1.101e10–8.590e11 erg/g, origin 101,131/17,196.
- `t5_verify_viewer.py` **PASS**: checks=203, failures=0, warnings=0. 25개 로딩·좌표 불변·MaterialID/Origin·SHA 5개 확인.
- 다음: 브라우저 4색 모드·재생·카메라·녹화 실제 확인 및 스크린샷.

## T6 Issue #6 종료 — 2026-12-03 13:17 (Manus)
- 체크리스트 7개를 E-073–E-078, E-087 증거와 대조. 6개 직접 PASS, 7번째(브라우저 콘솔)는 서버 200·콘솔 별도 캡처 없음으로 `PASS*`.
- 상세 표: `GPT/docs/T6_CLOSURE.md`. `soul047/SWIFT_0#6`에 증거 코멘트 후 **CLOSED**.
- T6 작업은 반복하지 않는다. T4-2 Engineering PASS / Scientific CONDITIONAL PASS 유지.

## T7 읽기 전용 사전검증 — 2026-12-03 13:19 (Manus)
- `GPT/scripts/t7_preflight_readonly.py` 작성 (SHA-256 `e4882248740a6fceb667f19d81d3f3db513c1e5a389625d5d0ad9f3431e5afac`).
- 확인: FFmpeg/FFprobe·libx264·MP4 muxer, MediaRecorder(`captureStream(30)`, VP9 WebM, 16 Mbps), 서버·`/meta`, 25개 스냅샷, SHA 5개, 기존 WebM/MP4 후보, 디스크·로그.
- 아직 녹화·변환·패키지 설치·서버 재시작 없음. 사용자 실행 출력 대기.

## T7 MP4 v1/v2 — 2026-12-03 13:46 (Manus)
- 소스 `(3).webm`: VP9 1132×635, 31.30283 s, 2,883,244 B, SHA-256 `33d148de1d5886e170ce354555cc695be95f4020e07cc451868fad70bfcd57f8`, color_range=pc.
- v1 `T7_collision.mp4`: H.264 1280×720 30 fps, 31.333333 s, 1,706,162 B, SHA-256 `418821b2ecf458a7853d03ce8ebafe84724e3693fe35731a80fb5d532e17f8db`, `yuvj420p`. 25 checks / 1 FAIL(픽셀 포맷).
- v2 `T7_collision_v2.mp4`: H.264 1280×720 30 fps, 31.333333 s, 1,652,121 B, SHA-256 `fbd3be57f9f590b888219eb2915ae627ba8c39558670469866953f80248dfd0d`, **`yuv420p`**. 25 checks / **0 FAIL**. v1 보존.
- v1 썸네일 6장: 초기 두 천체 분리 → 중간 병합·잔해 → 후기 잔해. 소스와 MP4 장면 일치, 세 프레임 SHA 모두 다름. v2도 첫/중간/끝 프레임 SHA 모두 다름.
- v2 보정: full-range(pc) → TV range, `format=yuv420p`, `-color_range tv`. 스크립트 `--tv-range` SHA-256 `25c892c46774a13ce0407e7cf37d568a8b6a661f452ed694ae0d7fa43fa04458`, 커밋 `807241e42`.
- T7 체크리스트 7개 기술 검증 PASS. 상세: `GPT/docs/T7_CONVERSION_FINAL.md`.
- 이 영상은 기능 검증용이다. 1132×635→1280×720 업스케일, 25개 스냅샷 약 1초 간격, 프레임 보간 없음. 고화질 완성본 아님.
- **T4-2 Engineering PASS / Scientific CONDITIONAL PASS 유지.** Issue #7은 CLOSED.

## T7 완료 — 2026-12-03 14:14 (Manus)
- 사용자가 **v2 최종 육안 검토 PASS**를 명시했다. 기술 검증 25/25 PASS와 육안 검토 PASS를 함께 완료 근거로 기록한다.
- v2 `T7_collision_v2.mp4`: H.264 1280×720 30 fps 31.333333 s, `yuv420p`, 1,652,121 B, SHA-256 `fbd3be57f9f590b888219eb2915ae627ba8c39558670469866953f80248dfd0d`.
- v1 `T7_collision.mp4`는 `yuvj420p` 중간 산출물로 보존. 원본 WebM SHA-256 `33d148de...fcd57f8` 불변.
- T7 체크리스트 7/7 PASS. `soul047/SWIFT_0#7` **CLOSED (completed)**. 상세: `GPT/docs/T7_CLOSURE.md`.
- T7은 완료 처리하며 반복하지 않는다. T4-2 **Engineering PASS / Scientific CONDITIONAL PASS** 유지.

## T8 준비 — 읽기 전용 사전점검 (2026-12-03, Manus)
- T8 구현 전 현재 RUN_ID·매니페스트·로그·Restart·백업·Git 상태를 읽는 사전점검을 시작했다. RUN_ID 통일·매니페스트 수정·백업 생성·Git 정리는 아직 하지 않는다.
- 스크립트 `GPT/scripts/t8_preflight_readonly.py` (505줄, SHA-256 `483c031876ddce95af031397443076983b32b36efe87f5f477362d8f12e4e5ac`, 커밋 `706bbd60d`).
- 쓰기 범위는 `/tmp/t8_preflight_<timestamp>.json|log`뿐이다. HDF5·YAML·SWIFT·viewer·서버는 수정하지 않는다.
- 저장소 쪽 확인: T9/T10은 RUN_ID와 기존 디렉터리 거부 선례가 있으나, T4B `run_id=T4B-r99-box4`와 디렉터리 `DemoImpactRun4`, YAML `r99_box4`가 혼재한다. T4B manifest의 `execution.start/end/exit_code`는 모두 null이다. `.gitignore`는 HDF5/snapshots/restart를 제외하지만 대용량 보관·복구 정책은 미문서화다.
- 상태: **WSL 읽기 전용 실행 결과 대기**. 상세: `GPT/docs/T8_PREFLIGHT.md`. T4-2 조건부 상태 유지.


## 플랫폼 재기준선 — 2026-12-04

### 저장소 및 데이터 계층 결정
- WSL ext4: SWIFT source/build/venv, RUN_ID reservation, lock, local Registry 및 durable outbox.
- D:\\SWIFT_DATA: 사용자가 root directory 생성 완료를 보고. WSL /mnt/d, filesystem, free space, 물리 디스크 관계, IO 및 rename/copy 의미론은 T13에서 검증 후 사용한다.
- Supabase PostgreSQL: runs, attempts, artifacts metadata, metrics summaries, append-only events, incidents, render_jobs, backups metadata를 관리한다. HDF5/Restart/대용량 frame은 기본 업로드하지 않는다.
- 원본 HDF5/Restart/YAML/log는 불변 보존. 임시 렌더링 파일은 최종 영상 검증 이후에만 정리 후보가 된다.
- 기본 영상은 FHD 1920×1080, H.264/yuv420p, 24/30 encoded FPS. 4K는 후속 profile.

### T8 증거 상태
> **2026-12-12 정정:** 아래 2026-12-04 기록은 역사값이다. 최신 상태는 문서 상단의 2026-12-12 절을 따른다. T8 Phase 3 31/31은 Phase 2 13/13 + Phase 3 17/17 = **30/30**으로 정정한다. Supabase는 프로젝트가 존재하지만 schema/RLS는 미구축이다.

- WSL read-only preflight: PASS=13, FAIL=0, WARN=10, STATUS=WARN.
- Phase 2 Sandbox report: 13/13 PASS. Phase 3 Sandbox report: 31/31 PASS.
- Sandbox PASS는 WSL ext4 실증이나 실제 WSL 적용이 아니다.
- T24 audit는 CONDITIONAL: 0000/0013/0024 prefix-only, 나머지 22 snapshots, Restart 2개, XMF, statistics.txt, swift_run.log의 historical full SHA baseline unavailable.
- 실제 WSL Registry/RUNS_ROOT/Manifest, Supabase schema, D: storage integration은 아직 생성/적용되지 않았다. (2026-12-12 정정: Supabase 프로젝트 `swift-run-registry`는 ACTIVE_HEALTHY이며 schema/RLS/SWIFT 연동은 미구축이다.)

### 다음 ticket 순서
1. T12 — T4-1 external recovery search 및 T4-2 전체 evidence baseline. **CLOSED (2026-12-12)**.
2. T8 — WSL ext4 local Registry, no-overwrite guard, lock, manifest, outbox 실증.
3. T13 — D:\\SWIFT_DATA WSL storage 검증 및 artifact lifecycle.
4. T14 — Supabase Permanent Ledger, RLS, local outbox sync, operations/incident events.
5. T15 — FHD offline renderer와 FFmpeg pipe.
6. T11은 PC별 profile/이식성 문서화를 병행한다.

T4-1/T4-2/T4 전체의 기존 scientific verdict는 변경하지 않는다. 신규 SWIFT 실행은 T8/T13/T14 안전 gate와 별도 사용자 승인 전 금지한다.

상세 계획: GPT/docs/PLATFORM_REBASELINE_2026-12-04.md.

## 2026-12-12 T12 종료 상세

| 항목 | 최종 상태 |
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
| T8 | **OPEN**, T12 종료 시점 Sandbox 30/30 역사값 |

T12는 T4-1 원본을 복구한 작업이 아니다. 현재 조사 가능한 범위에서 원본 손실을 확정하고, T4-2의 비교 가능한 기준선을 7/43에서 35/43으로 확장한 뒤, 남은 8개를 명시적 no-baseline으로 남긴 작업이다. 법의학적 디스크 이미징·삭제 파일 카빙·VHDX unallocated block 분석은 수행하지 않았으므로 “기술적으로 모든 복구 가능성이 소멸했다”고 단정하지 않는다.

T24는 2026-12-03 23:06:04 KST에 생성된 기준선이며, 2026-12-02 실행 종료 시점의 SHA를 소급 증명하지 않는다. T24 33/33 MATCH와 T4-2 35/43 기준선은 현재 비교 가능한 증거 범위의 판정이다.

상세 증거: `GPT/docs/T12_CLOSURE.md`, `GPT/docs/T12_CLOSURE_REPORT.md`, `GPT/evidence/T12_2026-12-12/`.

## 2026-12-12 T8 B1/B2 개발 브랜치 통합

T8은 `t8/phase3-safety-v2` 개발 브랜치에서 B1과 B2로 분리한다. 기준 master는 T12 PR #22 merge commit `eaaec43ea322634c16f98406356ed1b64d8722aa`이며, T12 변경을 다시 적용하거나 덮어쓰지 않는다.

| 구분 | 범위 | 검증 |
|---|---|---|
| B1 | T8 실행 보호 코드, Phase 2/3 시험, Safety S01–S16, 46/46 clean-clone 증거, ChatGPT 독립 42/42 JSON, 기존 설계·시험 증거, T8 상태 문서 | Phase 2 13/13, Phase 3 17/17, Safety 16/16, 전체 **46/46 PASS** |
| B2 | T14 UUIDv7 데이터 계약, Host Profile 계약, T14 schema, Outbox·동기화 인터페이스 계약, positive/negative 시험 | T14 positive **4/4**, negative **7/7**, 합계 **11/11 PASS** |

T8은 계속 **OPEN**이다. 46/46은 단일 Linux Sandbox의 clean clone 결과이며 WSL ext4 운영 PASS가 아니다. WSL 재시험, last-good 정책, early failure manifest WSL 확인, binary TOCTOU 잔여 창, O-01 실제 Registry/RUNS_ROOT 생성, Supabase schema/RLS는 별도 Gate다. 실제 SWIFT 계산, WSL 운영 적용, 기존 HDF5/YAML/log/Restart 변경, Supabase 실제 변경, master merge는 수행하지 않는다.
