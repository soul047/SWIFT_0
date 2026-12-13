# T8 Phase 3 구현·시험 패키지 (GitHub 배치)

이 디렉터리는 Manus Cloud Sandbox에서 만든 T8 Phase 3 구현과 격리 시험 결과를 GitHub 저장소 구조로 옮긴 것이다. 실제 WSL `/home/soulm`에는 적용되지 않았다. 실제 Registry, 실제 RUNS_ROOT, 실제 SWIFT 실행은 별도 승인 전까지 금지한다.

## 구성

| 경로 | 내용 |
|---|---|
| `phase3/` | Phase 3 모듈, CLI, fake_swift, 시험 러너, 증거 수집기, path guard |
| `phase2/` | Phase 2 원본 4파일과 T01–T13 회귀 하네스 |
| `safety/` | S01–S16 경로·timeout·early failure·binary identity·path guard 역할 분리 시험 |
| `schemas/` | Manifest, Registry, Host Profile JSON Schema |
| `run_tests.py` | Phase 2 → Phase 3 → safety를 한 번에 실행하는 clean-clone orchestrator |
| `T24_WSL_CHECK.sh` | WSL T4-2 읽기 전용 무변경 확인 스크립트 |

## GitHub 저장소에서 다시 실행하기

Python 3.10 이상 표준 라이브러리만 필요하다. `fake_swift.py`만 실행하며 실제 SWIFT는 실행하지 않는다.

```bash
cd <repository-root>
python3 GPT/scripts/t8/run_tests.py \
  --scratch /tmp/t8-clean-clone-run \
  --report-dir /tmp/t8-report
```

`run_tests.py`는 다음 순서로 실행한다.

1. `phase2/run_phase2_tests.py` — required 11 + optional 2 = 13/13
2. Phase 2 결과를 Phase 3가 읽는 adapter JSON으로 변환
3. `phase3/run_phase3_tests.py` — 17/17, phase2_regression 13/13
4. `safety/run_safety_tests.py` — 16/16 (S01–S16)
5. `T8_CLEAN_CLONE_REPORT.json`에 명령, exit code, 소요 시간, source SHA-256 기록

각 시험은 `T8_PHASE2_SCRATCH` 또는 `T8_PHASE3_SCRATCH` 아래에만 fixture를 만든다. `--scratch`를 생략하면 시스템 temp 디렉터리에 고유 디렉터리를 만든다. `/home/soulm`, `/home/ubuntu/SWIFT_0`, WSL 마운트, 운영 RUNS_ROOT는 필요하지 않다.

## 직접 실행

```bash
T8_PHASE2_SCRATCH=/tmp/t8-p2 python3 GPT/scripts/t8/phase2/run_phase2_tests.py
T8_PHASE3_SCRATCH=/tmp/t8-p3 python3 GPT/scripts/t8/phase3/run_phase3_tests.py
T8_PHASE3_SCRATCH=/tmp/t8-safety python3 GPT/scripts/t8/safety/run_safety_tests.py
```

Phase 3를 단독 실행할 때는 `T8_PHASE2_RESULTS`에 Phase 2 adapter JSON 경로를 지정해야 한다. `run_tests.py`를 사용하면 이 연결이 자동이다.

## 2026-12-12 결과

| Suite | 결과 |
|---|---:|
| Phase 2 | 13/13 PASS (required 11/11 + optional 2/2) |
| Phase 3 | 17/17 PASS, phase2_regression 13/13 |
| Safety | 16/16 PASS |
| Overall | 46/46 PASS |

원본 증거는 `GPT/evidence/T8_2026-12-12/`에 있고, 2026-12-03의 30/30 증거는 `GPT/evidence/T8_2026-12-03/`에 그대로 보존되어 있다.

## 적용 금지

이 패키지를 WSL 프로젝트에 복사하거나 `bootstrap`을 실행하지 않는다. 적용은 T24 WSL 읽기 전용 확인과 별도 승인 뒤에 진행한다. `AGENTS.md`와 `README_HEAD.md`는 이 패키지의 코드와 함께 자동 적용되지 않는다.
