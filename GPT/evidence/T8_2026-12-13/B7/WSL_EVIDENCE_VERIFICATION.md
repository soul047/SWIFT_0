# T14 WSL Evidence Independent Verification (Sanitized)

작성: 2026-12-13 (KST)

## 1. 검증 대상

사용자가 제공한 T14 WSL evidence archive를 Manus Sandbox에서 독립 검증했다. 원본 archive는 공개 저장소에 commit하지 않았고, raw SQLite DB·절대경로·사용자명·boot ID·PID·reservation token도 이 문서에 기록하지 않았다.

| 항목 | 값 |
|---|---|
| 원본 archive SHA-256 | `126bb93888c1e47755007e4a5c0441634fa2ace0baf9d1bf31e5108cf99befec` |
| 원본 archive 공개 commit | 없음 |
| 검증 방식 | SHA-256, tar 안전 추출, 내부 report SHA 대조, SQLite PRAGMA, manifest/SHA256SUMS, event chain |
| 검증 환경 | Manus Cloud Sandbox, Python 3.12.3, aarch64 |

## 2. 내부 report SHA-256 대조

사용자가 제시한 값과 네 내부 report의 SHA-256이 모두 일치했다.

| Report | SHA-256 | 일치 |
|---|---|---|
| WSL dry-run result | `7d30b660dc36c620a702beb75ba29283f95b357bc1cb673560daf52e1ab069a9` | YES |
| WSL fault result | `416f0c44cc160300c91e87d71a4426368bf1a7ea2e7ef9262045041ce077b1d9` | YES |
| WSL B6 result | `f172ccdeb1b4e6645a9a41b0e417a9471f0c1071fe05c09040f867f1bbe60489` | YES |
| WSL B5 result | `4801cc05deb08dca7ef34998853966cd3e1535ba08d0e25147f41cee2a4406ff` | YES |

## 3. WSL report 요약

| 항목 | 결과 |
|---|---|
| WSL dry-run | PASS, run/attempt=`completed`, 7/7 events synced, 4 artifacts |
| B5 | 20/20 PASS |
| B6 | 12/12 PASS |
| Fault | 15/15 PASS |
| WSL 회귀 합계 | 47/47 PASS |
| Python / SQLite / jsonschema | 3.14.4 / 3.46.1 / 4.19.2 |
| 파일시스템 | ext4, WSL2 kernel 6.18.58.1 |

## 4. SQLite와 event chain

| 검사 | 결과 |
|---|---|
| `PRAGMA integrity_check` | `ok` |
| `PRAGMA foreign_key_check` | 0 violations |
| 테이블 수 | 15 |
| hosts / runs / run_attempts / reservations | 1 / 1 / 1 / 1 |
| outbox_events / sync_state | 7 / 7 |
| incidents / quarantine_events / sync_state_orphans | 0 / 0 / 0 |
| event `prev_record_sha256` chain | 7/7 OK |
| `sync_state` synced | 7/7 |

Event type 순서는 `run_reserved` → `attempt_started` → `artifact_recorded` 4건 → `attempt_completed`였다.

## 5. Manifest와 RUN_DIR

| 검사 | 결과 |
|---|---|
| `RUN_MANIFEST.json` SHA-256 | `2316b436d17ff7ff343e0c45d42dd3e420416478b340e7fedc533aff98e59536` |
| `SHA256SUMS` SHA-256 | `950731c4b0242b0c1ba430ef79ae429ef4ddbd8927a235009ed16931fed640a1` |
| `sha256sum -c SHA256SUMS` | 3/3 OK |

## 6. B5-09 결함 확인

WSL B5-09 결과는 다음이었다.

| 필드 | 값 |
|---|---|
| child_alive | `true` |
| action | `sealed_before_start` |
| code | `PROCESS_NOT_STARTED` |

이는 실제 child가 살아 있는데도 attempt가 `failed_before_start`로 seal된 것을 의미한다. 기존 B5-09의 PASS는 “자동 kill이 없었다”는 조건만 검증했고, launch 상태 분류가 정확했다는 증거는 아니었다. B7은 이 결함을 별도 기준으로 다룬다.

## 7. 판정

| 판정 | 결과 |
|---|---|
| 원본 archive SHA | MATCH |
| 내부 report SHA | 4/4 MATCH |
| SQLite 무결성 | PASS |
| event chain | PASS |
| Manifest/SHA256SUMS | PASS |
| WSL 시험 회귀 | 47/47 PASS |
| B5-09 launch 분류 | **DEFECT CONFIRMED** |
| T8/T14 완료 여부 | **OPEN 유지** |

이 검증은 실제 WSL evidence의 독립 확인이지만, 운영 Registry/RUNS_ROOT 전환이나 실제 Supabase 연동을 승인하는 것은 아니다.
