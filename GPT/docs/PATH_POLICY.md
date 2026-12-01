# 경로·정본·실행 설정 정책

기준일: 2026-12-01

이 문서는 원시지구–테이아 SWIFT 프로젝트의 Git 저장소, 로컬 소스 트리, 정착용 빌드, 실행 폴더, EOS, HDF5, Python, Flask 뷰어 경로를 혼동하지 않기 위한 단일 기준이다.

## 1. 정본 저장소와 로컬 트리의 역할

| 역할 | 정본/경로 | 사용 원칙 |
|---|---|---|
| 공식 SWIFT 엔진 원본 | https://github.com/SWIFTSIM/SWIFT | 코드의 upstream 기준. 직접 Push 대상으로 취급하지 않는다. |
| 개인 작업 정본 | https://github.com/soul047/SWIFT_0 | 프로젝트 문서·티켓·사용자 정의 코드의 Push 대상 |
| 로컬 Impact 소스/빌드 트리 | /home/soulm/SWIFT | 현재 존재하는 SWIFT 엔진 및 impact 빌드. 미커밋 변경 보존 |
| 로컬 Settling 소스/빌드 트리 | /home/soulm/SWIFT-settling-build | fixed-entropy settling 빌드. Impact 트리와 별도 관리 |
| 프로젝트 관리 문서 | 저장소의 GPT/ | GitHub SWIFT_0/GPT가 정본. 로컬에 자동 복제됐다고 가정하지 않는다. |

권장 Git 원격 구조:
- origin = https://github.com/soul047/SWIFT_0.git
- upstream = https://github.com/SWIFTSIM/SWIFT.git

주의: 2026-12-01 확인 당시 로컬 /home/soulm/SWIFT는 origin이 공식 SWIFT였고 HEAD (no branch) 상태였으며 수정·미추적 파일도 있었다. 이 정책 문서를 올렸다는 이유만으로 로컬 remote, branch, HEAD를 자동 변경하지 않는다. 변경 전 현재 브랜치, commit, status, diff, untracked 목록과 백업을 확인한다. remote 변경·branch 생성·rebase·merge는 별도 단계로 수행한다.

## 2. 기준 절대 경로

| 이름 | 현재 확인된 절대 경로 |
|---|---|
| Impact tree | /home/soulm/SWIFT |
| Settling tree | /home/soulm/SWIFT-settling-build |
| Settling run directory | /home/soulm/SWIFT-settling-build/examples/Planetary/DemoImpactInitCond |
| 기존 DemoImpact | /home/soulm/SWIFT/examples/Planetary/DemoImpact |
| 새 Impact Run2 | /home/soulm/SWIFT/examples/Planetary/DemoImpactRun2 |
| Impact EOS | /home/soulm/SWIFT/examples/Planetary/EoSTables |
| Settling EOS | /home/soulm/SWIFT-settling-build/examples/Planetary/EoSTables |
| Viewer | /home/soulm/SWIFT/universe_simulator |
| Project Python | /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python |

이 경로들은 현재 WSL2 환경에서 확인된 값이지 모든 컴퓨터에 통용되는 하드코딩 값이 아니다. 다른 사용자나 호스트에서는 환경변수 또는 별도 설정으로 바꾼다.

## 3. 경로 설정의 불변 원칙

1. 실행 위치(CWD)에 의존하지 않는다. Shell 명령은 가능한 한 절대경로를 사용한다. Python 프로그램은 Path(__file__).resolve()를 기준으로 경로를 계산하거나 필수 경로를 환경변수로 받는다.
2. 기존 SWIFT YAML의 상대경로는 실행 전에 실제 해석 결과를 확인한다. 프로젝트 표준은 해당 YAML을 실행할 run directory로 명시적으로 이동한 뒤 SWIFT를 실행하는 것이다. 상대경로는 실제 SWIFT 실행 CWD를 기준으로 검사한다. YAML 파일이 있는 폴더 기준이라고 추측하지 않는다.
3. 모든 입력 경로는 실행 전에 읽기 가능 여부를 검사한다. 출력 디렉터리는 실제 절대경로와 쓰기 권한을 확인한다.
4. realpath로 경로를 정규화해 실행 기록에 남긴다. 존재하지 않는 경로는 예상 위치와 실제 존재 여부를 구분한다.
5. 경로가 다르다는 이유만으로 파일을 이동·복사·삭제·symlink 연결하지 않는다. 원본을 보존하고, 복사가 필요하면 대상 부재 확인 후 복사하고 SHA256을 비교한다.
6. 같은 파일명(basename)의 HDF5라도 서로 다른 run directory의 파일을 같은 실행 결과로 취급하지 않는다. RUN_ID, 전체 경로, 크기, SHA256을 함께 기록한다.
7. Shell 변수는 공백·특수문자 대응을 위해 항상 큰따옴표로 감싼다.

## 4. EOS 테이블 경로 규칙

Settling YAML 두 개는 다음 상대경로를 사용한다.
- ../EoSTables/ANEOS_forsterite_S19.txt
- ../EoSTables/ANEOS_Fe85Si15_S20.txt

Settling run directory에서 이 경로는 /home/soulm/SWIFT-settling-build/examples/Planetary/EoSTables/ 아래로 해석된다.

2026-12-01 해당 경로에서 두 파일이 없어 Impact EOS 디렉터리에서 복사했다. 복사본 SHA256은 원본과 일치했다.
- Forsterite: 81ca291e96262aea8f1006233a01764f96bac703d37533c65b27d7ed4013f1c7
- Fe85Si15: db28af227d7f9f8be58dac5f55581122966a8a05ee7caee035a2a02c91cf44a4

복사 뒤 두 상대경로 모두 READABLE: YES 및 EOS YAML PATH VERIFICATION PASSED로 확인했다.

운영 규칙:
- EOS 파일은 각 SWIFT tree의 examples/Planetary/EoSTables에서 관리한다.
- 한 트리에 파일이 있다고 다른 트리에도 있다고 가정하지 않는다.
- EOS 파일을 복사한 뒤 source와 destination SHA256이 같아야 한다.
- get_eos_tables.sh는 실행 전에 내용을 검토한다. 현재 확인된 스크립트에는 체크섬 검증과 fail-fast 처리가 없으므로 스크립트 실행 성공만으로 파일 무결성을 승인하지 않는다.

## 5. 초기조건·스냅샷·실행 폴더 분리

| 데이터 종류 | 경로 | 현재 확인 상태 |
|---|---|---|
| DemoImpact 입력 | /home/soulm/SWIFT/examples/Planetary/DemoImpact/demo_impact_n50.hdf5 | HDF5 open, Coordinates (118466, 3) |
| Run2 입력 복사본 | /home/soulm/SWIFT/examples/Planetary/DemoImpactRun2/demo_impact_n50.hdf5 | HDF5 open, Coordinates (118466, 3) |
| DemoImpact snapshots | /home/soulm/SWIFT/examples/Planetary/DemoImpact/snapshots | 패턴 일치 파일 14개 |
| Run2 snapshots | /home/soulm/SWIFT/examples/Planetary/DemoImpactRun2/snapshots | 해당 패턴 파일 0개 |

현재 Viewer 기본 DATA_DIR은 기존 DemoImpact snapshots 14개를 가리킨다. 이를 Run2 결과라고 부르면 안 된다. Run2의 새 스냅샷이 실제 생성되고 검증되기 전까지 기존 14개를 Run2 경로로 바꾸거나 서로 혼합하지 않는다.

새 충돌 실행은 고유 RUN_ID와 별도 출력 폴더를 사용한다. 기존 snapshots 또는 HDF5를 덮어쓰지 않는다.

## 6. Flask Viewer 경로 및 HTTP 정책

현재 app.py에서 확인된 설정:
- 앱 디렉터리: /home/soulm/SWIFT/universe_simulator
- 기본 DATA_DIR: /home/soulm/SWIFT/examples/Planetary/DemoImpact/snapshots
- PATTERN: demo_impact_n50_*.hdf5
- host: 127.0.0.1
- port: 8765

DATA_DIR 설정 우선순위:
1. SWIFT_SNAPSHOT_DIR 환경변수에 지정한 절대경로
2. 환경변수가 없을 때 app.py의 기본 DATA_DIR

Run2로 Viewer를 전환할 때는 SWIFT_SNAPSHOT_DIR=/home/soulm/SWIFT/examples/Planetary/DemoImpactRun2/snapshots를 명시한다. 단, 현재 Run2 snapshots는 0개이므로 새 스냅샷 생성 및 확인 전에는 이 값을 적용하지 않는다. SWIFT_SNAPSHOT_PATTERN도 실제 파일명과 일치시킨다.

서버 시작 전 확인:
- 설정된 DATA_DIR의 절대경로
- 디렉터리 존재 및 읽기 권한
- PATTERN 매칭 개수
- 적어도 한 snapshot의 PartType0/Coordinates 데이터셋

HTTP 정책:
- 유효한 페이지, health, 목록, 존재하는 snapshot 요청은 HTTP 200이어야 한다.
- 존재하지 않는 snapshot 인덱스의 404는 정당한 not-found 응답이다. 이를 200으로 위장하지 않는다. 프런트엔드는 snapshot count를 확인해 없는 인덱스를 요청하지 않는다.
- 500은 HDF5 또는 애플리케이션 오류이므로 응답 코드만 바꾸지 말고 근본 원인을 해결한다.

2026-12-01 Flask test client 결과:
- /, /health, /api/snapshots, /api/snapshot/0 모두 HTTP 200
- 활성 DATA_DIR은 기존 DemoImpact snapshots, 매칭 파일 14개
- 첫 snapshot은 118,466 particles 및 position value 355,398개 반환
- 이 검사는 Flask test client 검사다. 실제 TCP 서버가 port 8765에서 LISTEN하는지는 별도 검사 대상이다.

## 7. Python 실행 정책

프로젝트 Python 절대경로:
    /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python

- system Python과 프로젝트 .venv를 혼동하지 않는다.
- activate 셸 상태에 의존하지 말고 필요하면 위 interpreter를 직접 호출한다.
- Flask, h5py, NumPy를 사용하는 Viewer 검사도 같은 interpreter로 수행한다.
- 패키지 재설치 전 실제 import 오류와 interpreter 경로를 확인한다.
- 설치·업데이트·삭제 전 현재 버전, 실행 경로, 변경 이유를 기록한다.

## 8. 실행 전 필수 경로 점검

모든 settling, impact, viewer 실행 전에 다음을 기록한다.
- Git commit 및 작업 트리 상태
- 현재 working directory (pwd -P)
- YAML 절대경로
- 입력 HDF5 절대경로 및 SHA256
- EOS 테이블 절대경로 및 SHA256
- SWIFT binary 절대경로
- Python interpreter 절대경로(Python 실행 작업인 경우)
- snapshot/log 출력 절대경로와 쓰기 가능 여부
- RUN_ID

필수 입력 경로 중 하나라도 읽기 불가하거나 서로 다른 run의 데이터가 섞이면 실행하지 않는다.

## 9. 변경 및 검증 이력

- 2026-12-01: Settling EOS 상대경로 누락 발견. 두 ANEOS 파일 복사, SHA256 및 YAML 상대경로 읽기 검사 통과.
- 2026-12-01: 기존 .venv에서 h5py 3.16.0, NumPy 2.5.5, Flask 3.1.3 및 app import 성공.
- 2026-12-01: Flask test client의 네 유효 경로 모두 HTTP 200. 기존 DemoImpact snapshots 14개를 사용했고 Run2 snapshots는 0개.
- 이 정책은 기준 문서다. 실제 local remotes/branches 변경, Viewer DATA_DIR 변경, Run2 재실행은 별도 검토 후 진행한다.

## Manus 환경과 WSL 경로의 관계 (2026-12-01)

Manus 클라우드 환경(/home/ubuntu/SWIFT_0)과 사용자 WSL(/home/soulm/SWIFT, /home/soulm/SWIFT-settling-build)은 파일시스템을 공유하지 않는다. 경로 이름이 비슷해도 같은 파일이 아니다.

- /home/soulm 경로를 참조하는 스크립트는 WSL에서만 실행한다. Manus에서 실행하면 해당 경로가 존재하지 않으므로 실패한다.
- Manus에서 새로 설치하거나 생성한 결과를 사용자 WSL의 검증 결과로 대체하지 않는다.
- 파일 전달은 두 경로만 사용한다. 하나는 GitHub 커밋 후 raw URL로 내려받는 방식이고, 다른 하나는 사용자가 붙여넣은 파일이 놓이는 /home/ubuntu/upload다.
- WSL 검증 스크립트는 읽기 전용이어야 하며, 출력은 /tmp에 저장하고 프로젝트 트리는 수정하지 않는다.

## T11 연계 — 이식성과 PC별 환경 분리 (2026-12-01)

T11(Issue #11)은 T8과 함께 전 단계에 적용한다. 원칙은 다음과 같다.
- **PC별 환경 분리:** 현재 실행 환경(아이 PC, WSL soulm@minhoo)과 부모 PC는 별도 환경으로 기록한다. 부모 PC 실제 설치·재현 시험은 기존 프로젝트 완성 후 별도 승인 전까지 보류한다.
- **경로 명시:** 스크립트와 문서의 경로는 어느 PC 기준인지 밝힌다. 이식성 작업은 절대경로를 상대화하는 리팩터링이 아니라, 경로를 변수로 모으고 PC별 값을 한곳에서 교체할 수 있게 문서화하는 방향으로 진행한다.
- **기존 환경 보존:** 대규모 리팩터링, 기존 실행 환경을 훼손하는 변경은 금지한다. 검증된 산출물과 해시는 그대로 유지한다.
- **중복 금지:** T11 관련 별도 티켓을 새로 만들지 않고 GPT/TICKETS.md 색인과 본 문서들로 관리한다.
