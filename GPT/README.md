# SWIFT 원시지구–테이아 거대 충돌 프로젝트

> 프로젝트 운영 문서는 공식 SWIFT 엔진 파일을 덮어쓰지 않도록 `GPT/` 디렉터리에서 관리한다. 이 저장소는 `SWIFTSIM/SWIFT`를 포크한 `soul047/SWIFT_0`이다.

SWIFT를 이용한 **중력 + SPH 기반 원시지구(proto-Earth)와 테이아(Theia)의 거대 충돌** 계산 및 3D 영상화를 관리한다.

## 최종 목표

- 원시지구와 테이아 내부 구조 및 SPH 초기조건을 생성·검증한다.
- 각 천체의 정착 계산을 검증한다.
- 두 천체를 충돌 조건으로 배치해 실제 거대 충돌을 계산한다.
- HDF5 스냅샷을 Three.js 뷰어에서 재생하고 MP4로 출력한다.

## 목표 충돌 설정

| 항목 | 값 |
|---|---:|
| 표적 | 원시지구(proto-Earth) |
| 충돌체 | 테이아(Theia) |
| 원시지구 질량 | 0.887 M⊕ |
| 테이아 질량 | 0.133 M⊕ |
| 충돌각 | 45° |
| 상대속도 | 상호 탈출 속도 |
| 시작 시점 | 최초 접촉 약 1시간 전 |
| 명목 입자 해상도 | n50 |

원본 배포 초기조건 HDF5에는 118,466개 입자가 기록되어 있다. T2에서 충돌 초기조건의 질량·속도·충돌각을 검증했고, T4 R99 결합 HDF5에는 118,327개 입자가 기록됐다. T4-2는 Engineering PASS / Scientific CONDITIONAL PASS이며 T4 전체는 CONDITIONAL PASS로 마감했다.

## 표준 계산 흐름

1. WoMa/SEAGen: 정수압 행성 프로파일 계산과 SPH 입자 배치, 충돌 초기 기하 설정.
2. SWIFT settling: 원시지구와 테이아를 각각 fixed-entropy 설정으로 중력·SPH 정착.
3. Impact IC 조립 및 검증: 두 정착 천체를 결합하고 개별 질량·상대속도·충돌각·MaterialID를 검증.
4. SWIFT impact: fixed-entropy 정착용 옵션이 아닌 충돌용 빌드로 실제 거대 충돌 계산.
5. Visualization: HDF5 스냅샷을 Flask + Three.js 뷰어에서 재생.
6. Video: MP4 제작 및 재생 검증.

WoMa의 정수압 평형 프로파일 생성과, SWIFT가 입자 집합에 대해 수행하는 동역학적 settling은 서로 다른 단계다. 자세한 정의와 티켓 순서는 docs/WORKFLOW.md를 따른다.

## 현재 환경

- Windows 11 + WSL2 Ubuntu, Ubuntu Bash
- 사용자/호스트: soulm@minhoo
- SWIFT 2026.04
- 원본 SWIFT: /home/soulm/SWIFT
- 정착용 worktree: /home/soulm/SWIFT-settling-build
- 뷰어: /home/soulm/SWIFT/universe_simulator
- 대용량 저장소 후보: D:\\SWIFT_DATA (WSL /mnt/d/SWIFT_DATA, T13에서 검증 예정)
- CPU: Intel Core i7-8700
- GPU: GTX 1060
- 계산 스레드 목표: 8

### 빌드 역할

- SWIFT-settling-build: --enable-planetary-fixed-entropy 활성화, 천체별 settling.
- SWIFT: fixed-entropy 비활성화, impact 계산.

실제 빌드 설정과 planetary hydro/EOS 지원 여부는 T1에서 바이너리/설정 기록으로 확인한다.

## Python / WoMa 상태

2026-12-01에 사용자가 저장소의 읽기 전용 진단 스크립트를 실행해 기존 가상환경을 찾았다.

- venv: /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv
- Python: 3.14.4
- WoMa: 1.5.0
- SEAGen: 1.7
- NumPy: 2.5.5
- Numba: 0.68.1
- h5py: 3.16.0
- SciPy: 1.18.1
- Matplotlib: 3.11.2
- Flask: 3.1.3

위 결과는 모듈 경로 검색과 배포판 버전 메타데이터 확인이다. 실제 import와 프로젝트의 초기조건 생성 스크립트 실행은 별도로 검증해야 한다. 시스템 Python(/usr/bin/python3) 결과와 .venv 결과를 혼동하지 않는다.

상세: docs/DEPENDENCIES.md, docs/ENVIRONMENT.md. 경로 기준: docs/PATH_POLICY.md. Import 검사 도구: `scripts/verify_python_stack.py`.

## 프로젝트 문서

- docs/WORKFLOW.md — 표준 계산 단계
- docs/PROJECT_STATUS.md — 현재 진행 상황
- docs/SIMULATION_CONFIG.md — 물리 설정
- docs/DEPENDENCIES.md — WoMa 및 의존성
- docs/ENVIRONMENT.md — 실행 환경
- docs/PATH_POLICY.md — 정본·로컬 경로·YAML·EOS·HDF5·Viewer 경로 규칙
- docs/EXECUTION_LOG.md — 실행/재실행 기록

## 운영 아키텍처

- SWIFT: 물리 계산 엔진.
- WSL ext4: 실행 제어, RUN_ID lock, local registry/outbox.
- D:\SWIFT_DATA: 대용량 HDF5/Restart/archive/render workspace/final MP4 후보 저장소. 실제 사용 전 T13 검증.
- Supabase PostgreSQL: 영구 실험 장부 및 운영/장애 이벤트 DB. 대용량 파일 payload는 저장하지 않는다.
- Offline Renderer → FFmpeg pipe: FHD 1920×1080 기본. 중간 PNG sequence 장기 보관은 기본 금지.

상세 문서:
- [Platform Rebaseline](docs/PLATFORM_REBASELINE_2026-12-04.md)
- [Supabase Ledger Design](docs/SUPABASE_LEDGER_DESIGN.md)
- [Data Lifecycle Policy](docs/DATA_LIFECYCLE_POLICY.md)
- [Rendering Pipeline](docs/RENDERING_PIPELINE_PLAN.md)
- [Ticket Index](TICKETS.md)

## 프로젝트 TICKET

GitHub Issues는 활성화되어 있으며 각 Issue가 작업 체크리스트와 완료 기준의 기준이다.

- [T8 실행 안전 Epic](https://github.com/soul047/SWIFT_0/issues/8)
- [T11 PC 이식성](https://github.com/soul047/SWIFT_0/issues/11)
- [T12 T4-1 복구 및 T4-2 baseline](https://github.com/soul047/SWIFT_0/issues/12)
- [T13 D:\SWIFT_DATA 저장소](https://github.com/soul047/SWIFT_0/issues/13)
- [T14 Supabase 영구 장부](https://github.com/soul047/SWIFT_0/issues/14)
- [T15 FHD FFmpeg streaming](https://github.com/soul047/SWIFT_0/issues/15)

## 안전 규칙

- 기존 SWIFT 소스 트리, worktree, 미커밋 수정, 백업, 뷰어 파일을 보존한다.
- 대용량 HDF5를 무조건 Git에 커밋하지 않는다.
- 모든 장시간 계산은 고유 RUN_ID, 전용 로그, 별도 출력 폴더로 구분한다.
- 검증되지 않은 작업은 완료 표시하지 않는다.
- 비밀번호, 토큰, 개인 인증정보는 Git에 올리지 않는다.

## 기록 주체와 정본

`GPT/`는 특정 도구의 개인 폴더가 아니라 프로젝트 공용 기록 폴더다. 폴더 이름은 최초 작업 도구에서 왔지만, 내용은 티켓·실행기록·현황·정책·스크립트를 담는 단일 정본이다.

- 모든 도구(Codex/GPT, Manus, 기타)는 별도 폴더를 만들지 않고 이 폴더에 이어서 기록한다. 티켓과 상태가 두 벌로 갈라지면 재현성(T8)이 깨진다.
- 각 실행 기록(E-xxx)은 작성 주체를 남긴다. 기존 E-001~E-025는 Codex/GPT 보고서 기반, E-026~E-027은 Manus가 작성했다.
- 공식 SWIFT 엔진 파일은 건드리지 않는다. 프로젝트 문서·스크립트·증거만 이 폴더에 둔다.
- 충돌 방지: 같은 시간대에 두 도구가 같은 파일을 수정하지 않는다. 한쪽이 커밋·푸시한 뒤 다른 쪽이 pull 후 이어 쓴다.
