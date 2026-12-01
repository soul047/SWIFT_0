# 실행 환경

## 호스트 및 셸
- 호스트 OS: Windows 11
- Linux: WSL2 Ubuntu
- 사용자/호스트: soulm@minhoo
- 실제 작업 셸: Ubuntu Bash (PowerShell 아님)

## 주요 경로
| 용도 | 경로 |
|---|---|
| 원본 SWIFT | /home/soulm/SWIFT |
| settling worktree | /home/soulm/SWIFT-settling-build |
| 정착/초기조건 작업 | /home/soulm/SWIFT-settling-build/examples/Planetary/DemoImpactInitCond |
| 기존 충돌 예제 | /home/soulm/SWIFT/examples/Planetary/DemoImpact |
| 새 충돌 실행 | /home/soulm/SWIFT/examples/Planetary/DemoImpactRun2 |
| 뷰어 | /home/soulm/SWIFT/universe_simulator |
| EOS 테이블 | /home/soulm/SWIFT/examples/Planetary/EoSTables |

## 하드웨어
- CPU: Intel Core i7-8700
- GPU: NVIDIA GTX 1060
- WSL 메모리: 약 32 GB
- 충돌 계산 목표 스레드: 8
- FFmpeg: 설치됨

## Python 및 .venv

.venv는 프로젝트별 Python 가상환경 디렉터리이며 시스템 Python과 별개다. 따라서 /usr/bin/python3 검사 결과를 .venv에 적용하지 않는다.

2026-12-01 읽기 전용 진단 스크립트가 다음 venv와 interpreter를 확인했다.

- venv: /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv
- interpreter: /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python
- Python: 3.14.4
- WoMa 1.5.0
- SEAGen 1.7
- NumPy 2.5.5
- Numba 0.68.1
- h5py 3.16.0
- SciPy 1.18.1
- Matplotlib 3.11.2
- Flask 3.1.3

모듈 경로와 배포판 버전이 이 venv의 site-packages에 있는 것으로 확인됐다. 실제 import 성공 여부는 별도 검증 스크립트로 확인한다.

이전 source .venv/bin/activate 오류는 activate 스크립트의 존재 또는 호출 방식 문제일 수 있다. 그러나 venv의 Python 실행 파일 자체는 정상적으로 발견되었으므로, activate하지 않고 절대경로의 venv Python을 직접 호출하면 된다.

실행:
```bash
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python /home/soulm/SWIFT/GPT/scripts/verify_python_stack.py
```

시스템 Python(/usr/bin/python3)의 패키지 상태와 이 .venv의 패키지 상태를 혼동하지 않는다.

## SWIFT 빌드 구분
- settling: /home/soulm/SWIFT-settling-build, planetary fixed entropy 활성화.
- impact: /home/soulm/SWIFT, planetary fixed entropy 비활성화.
- planetary hydro/EOS configure 옵션과 실제 바이너리 설정은 검증 필요.

## 뷰어
- Flask + Three.js
- 기본 포트 8765
- snapshots 디렉터리는 실제 충돌 출력 위치로 지정해야 함.
- 이전 연결 거부 문제는 스냅샷 유무와 별도로 서버 프로세스 및 포트 상태를 확인한다.


## 읽기 전용 venv 진단 스크립트

저장소의 GPT/scripts/diagnose_python_envs.sh는 /home/soulm 아래 pyvenv.cfg를 찾아 각 가상환경의 bin/python 또는 bin/python3로 패키지 존재 여부와 버전을 출력한다. 환경을 활성화하거나 수정·삭제·생성하지 않는다.

실행:
```bash
cd /home/soulm/SWIFT
bash GPT/scripts/diagnose_python_envs.sh
```

이 스크립트가 검색한 가상환경 각각의 결과를 보고 기존 .venv를 재사용할지 결정한다.


## 단일 경로 정책

경로 설정의 단일 기준 문서는 [PATH_POLICY.md](PATH_POLICY.md)다. 경로 변경, 실행 위치 변경, EOS 복사, viewer DATA_DIR 전환 전에 이 문서를 먼저 확인한다.

핵심:
- 공식 원본과 개인 포크 정본을 구분한다.
- 로컬 Impact tree와 Settling tree를 별도 경로로 취급한다.
- SWIFT YAML의 상대경로는 실제 실행 CWD 기준으로 검사한다.
- EOS 복사 후 SHA256을 비교한다.
- Viewer DATA_DIR은 절대경로로 확인하며, Run2 snapshots는 생성 전까지 기존 DemoImpact snapshots와 혼합하지 않는다.
- 로컬 origin/branch/HEAD는 별도 백업·검토 없이 변경하지 않는다.

## Manus 실행 환경 식별 (2026-12-01, Manus)

작업지시서(추가 작업지시: Manus 로컬 WSL 및 Manus CLI 연동 검증)에 따라 Manus 터미널에서 읽기 전용 진단을 수행했다. 명령은 GPT/scripts에 두지 않고 임시 진단으로만 실행했으며, 결과는 아래에 요약한다.

### 식별 결과

| 항목 | 값 |
|---|---|
| 사용자 | ubuntu (uid 1000, sudo 그룹) |
| 호스트명 | 2754a50f3150 |
| 작업 디렉터리 | /home/ubuntu |
| OS | Ubuntu 24.04.5 LTS (Noble) |
| 커널 | 6.18.38+ (Manus 커널, WSL 아님) |
| WSL 여부 | 아님. /proc/version에 Microsoft 표기 없음, WSLInterop 없음, /mnt/c 없음 |
| CPU | Intel Xeon 2.50 GHz, 6코어 |
| 메모리 | 약 11 GiB |
| 컨테이너 여부 | 예. /proc/1/cgroup이 /init.scope, 루트 /는 48 GiB |
| Git | /home/ubuntu/SWIFT_0, origin soul047/SWIFT_0, upstream SWIFTSIM/SWIFT |
| /home/soulm 접근 | 불가. 디렉터리 자체가 없음 |

판정은 작업지시서의 분류 중 **B(Manus 클라우드 가상머신/컨테이너)**다. 사용자 WSL과 파일시스템을 공유하지 않는다. 경로 이름이 비슷하다는 이유로 동일 환경으로 판단하지 않는다는 원칙에 따라, 실제 접근 가능한 파일(/home/soulm 부재)을 근거로 판정했다.

### 경로 대응 관계

두 환경의 경로는 대응 관계가 아니라 이름만 비슷한 별개다.

| 용도 | Manus 클라우드 | 사용자 WSL |
|---|---|---|
| 프로젝트 정본 | /home/ubuntu/SWIFT_0 (origin soul047/SWIFT_0) | /home/soulm/SWIFT (SWIFT 엔진, detached HEAD 5a63f44eb) |
| Settling 트리 | 없음 | /home/soulm/SWIFT-settling-build |
| 프로젝트 venv | /home/ubuntu/t2/venv (h5py·NumPy 분석 전용) | /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv |
| settling 산출물·로그·스냅샷 | 없음 | WSL에만 존재 가능 |
| 사용자 붙여넣기 파일 | /home/ubuntu/upload | — |

### 로컬 연동 기능 조사 (공식 문서 기준)

공식 문서 Manus Studio(구 Manus Desktop)와 My Computer 도움말을 확인했다.

- Manus Studio는 macOS(Apple Silicon)와 Windows 10·11만 지원한다. Linux는 지원하지 않는다.
- My Computer는 사용자 컴퓨터의 터미널에서 CLI를 실행하고, 사용자가 지정한 폴더의 파일을 읽고 쓰며, 권한 모드(Ask for approval / Approve for me / Full access)로 로컬 동작을 통제한다.
- My Computer와 Computer Use는 웹(manus.im)에서는 사용할 수 없고 데스크톱 앱에서만 동작한다.
- Windows에서는 두 승인 모드 사용 전에 "Enable safe modes" 일회 설정이 필요하다.
- WSL 전용 지원은 문서에 명시되어 있지 않다. Windows 터미널에서 wsl.exe를 호출하거나 \\wsl$ 경로로 접근하는 방식은 가능성이 있으나 공식 확인된 기능이 아니므로 **미검증**으로 둔다.

현재 이 세션은 웹 클라이언트이고, manus-device 목록에도 Manus Sandbox 한 대만 등록되어 있어 로컬 기기 연결이 구성되어 있지 않다. 따라서 이번 작업에서는 WSL 직접 접근이 불가능하다.

### 채택 방식

작업지시서 5절의 **방식 B(GitHub 기반 스크립트 전달 및 로컬 실행)**를 채택한다. Manus가 GPT/scripts에 읽기 전용 검증 스크립트를 작성·커밋·푸시하고, 사용자가 WSL에서 원시 URL로 내려받아 실행한 뒤 출력을 전달한다. 로컬 연결(방식 A)은 사용자가 Manus Studio를 설치하고 데스크톱 앱에서 작업을 시작해야 하므로, 필요해지면 별도 승인 후 진행한다. 방식 C(SSH 등)는 이번 범위에서 설치·활성화하지 않는다.

보안 제한: 토큰·비밀번호 출력 금지, SSH 서버·방화벽·포트포워딩 변경 금지, 기존 SWIFT Git origin 변경 금지, 프로젝트 경로 밖 파일 수정 금지.

## T11 연계 — 이식성과 PC별 환경 분리 (2026-12-01)

T11(Issue #11)은 T8과 함께 전 단계에 적용한다. 원칙은 다음과 같다.
- **PC별 환경 분리:** 현재 실행 환경(아이 PC, WSL soulm@minhoo)과 부모 PC는 별도 환경으로 기록한다. 부모 PC 실제 설치·재현 시험은 기존 프로젝트 완성 후 별도 승인 전까지 보류한다.
- **경로 명시:** 스크립트와 문서의 경로는 어느 PC 기준인지 밝힌다. 이식성 작업은 절대경로를 상대화하는 리팩터링이 아니라, 경로를 변수로 모으고 PC별 값을 한곳에서 교체할 수 있게 문서화하는 방향으로 진행한다.
- **기존 환경 보존:** 대규모 리팩터링, 기존 실행 환경을 훼손하는 변경은 금지한다. 검증된 산출물과 해시는 그대로 유지한다.
- **중복 금지:** T11 관련 별도 티켓을 새로 만들지 않고 GPT/TICKETS.md 색인과 본 문서들로 관리한다.
