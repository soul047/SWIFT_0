# ChatGPT 독립 검증 기록 — T8 2026-12-12

이 파일은 사용자가 제공한 ChatGPT 독립 검증 결과 중 T8 관련 항목을 T8 증거에 추가한 것이다. Manus가 ChatGPT를 직접 실행해 재검증한 것이 아니며, 기존 2026-12-03 30/30 증거와 2026-12-12 rerun 증거를 덮어쓰지 않는다.

## 1. 검증 대상

| 항목 | 값 |
|---|---|
| 검증 대상 패키지 | 이전 제출 `T12_T8_CANDIDATES.zip` |
| 이전 ZIP SHA-256 | `ddc87bc5fc07c18fbdc67a93ac3100dd9b741cc59d4dc0cc6aaa5e557325a2b1` |
| 기준 GitHub HEAD | `e911636911ea7b929d09c730da91eb981d756821` |
| 검증 주체 | ChatGPT (사용자 제공 기록) |

## 2. T8 관련 보고 결과

| 검사 | 보고 결과 | 범위 |
|---|---:|---|
| T8 evidence | **8/8 PASS** | 이 디렉터리의 8개 파일 |
| T8 Python source SHA | **12/12 일치** | 기존 원본 소스 12개 |
| Python syntax | **12/12 PASS** | 기존 원본 소스 12개 |
| 기존 GitHub 변경 대상 blob SHA | **8/8 일치** | 공통 상태 문서·ticket 포함 |
| 내부 `SHA256SUMS` | **20/20 PASS** | 19개 해시 대상 + `SHA256SUMS` 파일 자체 |
| T24–T12 CSV | **33/33 일치** | T12/T24 별도 검사 |
| T4-2 인벤토리·증거 분류 | **43/43 일치** | T12/T4-2 별도 검사 |

## 3. 해석

ChatGPT 검증은 이전 T8 후보 패키지의 증거 파일, 기존 원본 소스 12개, 기존 GitHub blob 8개가 제출 시점과 일치함을 확인했다. 이는 T8의 **Sandbox 후보 무결성**을 뒷받침하지만, WSL ext4나 다중 PC 운영 안전성을 검증한 것은 아니다.

특히 다음은 이번 검증 범위 밖이다.

- 신규 `t8_pathguard.py`
- 신규 `GPT/scripts/t8/run_tests.py`
- 신규 `GPT/scripts/t8/safety/run_safety_tests.py`
- WSL ext4에서의 Phase 2/3/safety 재실행
- 다중 PC `run_uid`/`attempt_uid` 충돌 시험
- Durable Local Outbox 재시작 복구
- Supabase 중단·재동기화
- 실제 SWIFT 장시간 실행의 heartbeat/stall 판정

따라서 T8은 **OPEN**을 유지한다. PASS 4, PARTIAL 2, OPEN 4 판정도 바뀌지 않는다.

## 4. 현재 T8 상태

| 항목 | 상태 |
|---|---|
| Phase 2 | 13/13 PASS |
| Phase 3 | 17/17 PASS |
| Safety | 12/12 PASS |
| T8 전체 | **OPEN** |
| WSL 운영 적용 | 미적용 |
| 실제 Registry/RUNS_ROOT | 미생성 |
| 실제 SWIFT 실행 | 미실행 |
| master commit/push | 미수행 |
