# 저장소 구조와 정본·동기화 규칙

## 정본 관계
- 공식 원본(upstream): https://github.com/SWIFTSIM/SWIFT
- 개인 포크 및 실험 작업 정본(origin): https://github.com/soul047/SWIFT_0
- 기본 브랜치: `master`

이 저장소는 GitHub에서 공식 `SWIFTSIM/SWIFT`를 포크한 저장소다. SWIFT 엔진의 원본 변경은 upstream을 기준으로 확인한다. 원시지구–테이아 충돌 실험의 프로젝트 문서, 사용자 정의 스크립트, TICKET은 `GPT/` 아래에서 관리한다.

## 디렉터리 원칙
- `GPT/README.md`: 프로젝트 작업 포털
- `GPT/docs/`: 환경, 의존성, 워크플로, 시뮬레이션 설정, 상태, 실행 기록
- `GPT/scripts/`: 환경 진단 및 Python import 검증
- `GPT/tickets/`: T1~T10 원문과 이관 상태
- `GPT/TICKETS.md`: 전체 티켓 색인

공식 SWIFT 루트의 README, src, examples, tools 등은 프로젝트 관리 문서 이관 과정에서 변경하지 않는다.

## Git 원격 구성 권장
- `origin` → `https://github.com/soul047/SWIFT_0.git` (개인 포크로 push)
- `upstream` → `https://github.com/SWIFTSIM/SWIFT.git` (공식 변경사항 fetch)

공식 변경사항을 가져오는 작업과 실험 코드의 커밋·push를 분리한다. 공식 기본 브랜치 동기화는 실험 작업이 있는 브랜치에서 직접 무리하게 병합하지 말고, 검토용 브랜치에서 먼저 수행한다.

## 기존 로컬 작업 보존
기록된 로컬 경로:
- `/home/soulm/SWIFT`
- `/home/soulm/SWIFT-settling-build`
- `/home/soulm/SWIFT/universe_simulator`

기존 미커밋 변경, 백업 스크립트, HDF5, .venv, settling worktree를 덮어쓰거나 삭제하지 않는다. 로컬 원격 URL/브랜치를 바꾸기 전에 `git status`, `git branch --show-current`, `git log -1 --oneline`을 확인한다.


## 단일 경로 정책

경로, 정본, YAML 상대경로, EOS/HDF5, Viewer 설정의 기준은 `GPT/docs/PATH_POLICY.md`다. 문서가 중복 규칙을 만들지 않도록 경로 변경 전 해당 정책을 갱신하고 이 문서와 일치시킨다.
