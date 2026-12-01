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
