# T8/T14 B7 Launch-Ambiguity Evidence

작성: 2026-12-13 (KST)

## 1. 범위

B7은 `GPT/scripts/t8/t14/runner.py`, `sqlite_store.py`, `sync.py`의 launch ambiguity hardening과 `tests/run_t14_b7_tests.py` 12개 시험을 다룬다. 모든 시험은 격리 Sandbox의 임시 디렉터리에서 수행했고, 실제 SWIFT 계산·운영 Registry/RUNS_ROOT·실제 Supabase는 사용하지 않았다.

| 항목 | 결과 |
|---|---|
| B7 신규 시험 | **12/12 PASS** |
| B5 역사 회귀 | **20/20 PASS** |
| B6 역사 회귀 | **12/12 PASS** |
| B3/B4/Fault 회귀 | **52/52 PASS** |
| T8 clean-clone 회귀 | **46/46 PASS** (Phase 2 13 + Phase 3 17 + Safety 16) |
| T14 schema 회귀 | **11/11 PASS** (positive 4 + negative 7) |
| WSL temp-only dry-run | **PASS**, run/attempt=`completed` |

## 2. B7 시험 matrix

| ID | 시나리오 | 기대 결과 | 결과 |
|---|---|---|---|
| B7-01 | launch intent 전 crash | `failed_before_start` | PASS |
| B7-02 | intent 후 process 생성 전 crash | attempt=`unknown`, run=`quarantined` | PASS |
| B7-03 | process 생성 후 evidence 전 crash, live unregistered child | attempt=`unknown`, run=`quarantined`, no kill | PASS |
| B7-04 | child registration 후 parent evidence 전 crash | live process adoption, run=`running` | PASS |
| B7-05 | `PROCESS_STARTING.json` 후 SQLite commit 전 crash | live process adoption, `attempt_started` 1회 | PASS |
| B7-06 | registration file 없음, live child | `/proc` scan adoption | PASS |
| B7-07 | PID/boot/ticks 검증 불가 | attempt=`unknown`, run=`quarantined` | PASS |
| B7-08 | recovery 중 동시 attempt/재예약 | `ACTIVE_ATTEMPT_EXISTS` 또는 `INVALID_TRANSITION`, `RUN_NOT_RESERVABLE` | PASS |
| B7-09 | 반복 recovery | idempotent, 추가 seal 없음 | PASS |
| B7-10 | remote projection | run=`quarantined`, attempt=`unknown`, incident 1 | PASS |
| B7-11 | runner process real SIGKILL | live process adoption, `failed_before_start` 아님 | PASS |
| B7-12 | child normal exit | attempt/run=`interrupted`, `RUN_INTERRUPTED` | PASS |

B7-11은 `os.kill(os.getpid(), SIGKILL)`로 runner 자체를 실제 종료했다. B7-12는 child가 정상 exit code 0으로 끝난 뒤 recovery를 수행했다. B7-01~B7-10은 주입된 Python exception(`RunnerFault`)을 사용했다. 세 메커니즘을 같은 결과로 뭉뚱그리지 않는다.

## 3. B5-09 역사 기준과 B7 새 기준

| 구분 | fixture | 기대 결과 | 처리 |
|---|---|---|---|
| B5-09 역사 | launch intent 없이 직접 store에 prepared attempt와 live child를 만든다 | `failed_before_start` | 기존 코드·결과 보존 |
| B7-02 | durable launch intent 후 process 생성 전 crash | attempt=`unknown`, run=`quarantined` | 신규 시험으로 검증 |
| B7-03 | durable launch intent 후 live child, evidence 없음 | attempt=`unknown`, run=`quarantined` | 신규 시험으로 검증 |

기준 변경 이유는 “process evidence가 없다”와 “process가 시작하지 않았다”가 동치가 아니기 때문이다. B5-09의 기존 결과는 “launch 결정도 durable하지 않은 상태에서는 `failed_before_start`로 seal한다”는 역사적 의미로 남기고, launch 결정이 durable한 B7 경로에서는 `unknown`/`quarantined`를 사용한다. 기존 B5-09 코드와 결과 JSON은 수정하지 않았다.

## 4. WSL evidence

사용자 제공 WSL archive의 독립 검증 결과는 `WSL_EVIDENCE_VERIFICATION.md`에 있다. 원본 archive, raw SQLite, 절대경로, PID, boot ID, reservation token은 공개 저장소에 포함하지 않았다. 원본 archive SHA와 sanitized summary만 분리해 기록했다.

## 5. 남은 위험

B7은 launch intent 전/후의 분류를 분리했지만, process 생성과 child registration 사이의 아주 짧은 구간은 여전히 남는다. registration이 없을 때 `/proc` scan으로 보완하지만, Linux/WSL 전용이며 같은 사용자 권한의 cmdline 위조 가능성이 있다. 실제 WSL ext4 전원 손실·fsync 순서, 실제 SWIFT process group, 실제 Supabase RPC/RLS는 아직 시험하지 않았다.

T8과 T14는 계속 **OPEN**이다.
