# T12 기술 종료 보고서 — T4-1 손실 확정과 T4-2 35/43 기준선

작성: 2026-12-12 (KST)  
정본: `soul047/SWIFT_0`, master, HEAD `e911636911ea7b929d09c730da91eb981d756821`  
원칙: 읽기 전용 증거 분석. 기존 RUN_DIR·HDF5·YAML·로그·Restart 수정·이동·삭제·압축 없음. Git commit/push 없음. Supabase 연결 없음.

## 1. 결론

T12의 핵심 성과는 T4-1 원본을 복구한 것이 아니라, **T4-1 원본 손실을 현재 조사 범위의 증거로 확정하고 T4-2의 비교 가능한 기준선을 7/43에서 35/43으로 확장한 것**이다. T24 33개는 T12 현재 SHA와 전부 일치했다. 그러나 남은 8개는 과거 기준선이 없으므로 T4-2 historical integrity는 CONDITIONAL을 유지한다.

| 항목 | 결과 |
|---|---|
| T24 33개 SHA | **33/33 MATCH**, mismatch 0, missing 0 |
| T4-2 기준선 커버리지 | **35/43**, no-baseline 8개 |
| T4-2 판정 | **CONDITIONAL** — 43/43 존재, 0 mismatch |
| T4-1 | **NOT_RECOVERED / SEARCH_CLOSED_BY_USER** — 원본 7개 보존, 34개 재실행 덮어쓰기 |
| T4-2 Scientific | **CONDITIONAL PASS 유지** — 90% 비결합 기준 미완화 |
| T8 Phase 2/3 | **13/13 + 17/17 = 30/30 PASS**; T24 별도 33/33 |
| GitHub 정본 | Phase 2/3 코드·설계·결과 미반영. 통합 후보만 준비 |

> **2026-12-12 T8 후속:** 위 30/30은 T12 종료 시점 값이며 역사값으로 보존한다. T8 후속 구현 및 검증은 T8 개발 브랜치에서 별도 관리한다.

## 2. T24와 T12 SHA 대조

### 2.1 입력 증거

| 파일 | 크기 | SHA-256 |
|---|---:|---|
| `T24_20261203_230604_SHA256SUMS.txt` | 3,347 B | `7fa3542099a8403763090d508fb9221cda70dd09f45f56dd5c81828b43e1b559` |
| `t12_inventory.json` | 358,472 B | `a6514184e6b6dd3406c33c9e4a3fb58f9e72023f31625fef13cb211846f56904` |
| `t12_inventory.csv` | 63,625 B | `899317df8a7340fb07a497bb26bd2b97181cd6721c7edf9bca0ab88ed5bd335d` |

T24 스크립트의 SHA 범위는 snapshots 25 + XMF 1 + restart 2 + YAML 3 + statistics 1 + combined 1 = **33개**다. `swift_run.log`는 T24의 `run.log` 패턴에 걸리지 않아 제외된다.

### 2.2 대조 결과

| 구분 | 개수 |
|---|---:|
| T24 항목 | 33 |
| T12와 MATCH | **33** |
| MISMATCH | **0** |
| T12에 없음 | **0** |

T24 33개의 범주별 구성은 snapshots 25, restart 2, XMF 1, statistics 1, combined 1, YAML 3이다. 전체 33행은 `T24_vs_T12_comparison.csv`에 있다.

### 2.3 기준선 커버리지

| 기준선 집합 | 개수 |
|---|---:|
| 기존 T4-2 FULL_MATCH | 7 |
| T24 33개 | 33 |
| 중복 | 5 |
| 합집합 기준선 커버리지 | **35** |
| T4-2 전체 | 43 |
| 남은 no-baseline | **8** |

기존 7개는 combined, main YAML, snapshots 0000/0013/0024, T7 MP4 2개다. T24와 중복되는 5개는 combined, main YAML, snapshots 0000/0013/0024다. T7 MP4 2개는 T24 범위 밖이지만 T7 문서의 독립 기준선이 있다.

### 2.4 남은 8개 no-baseline

| 파일 | 유형 | 크기 | T12 SHA |
|---|---|---:|---|
| `dependency_graph_0.csv` | csv | 2,093 | `0e033623db1244ad10a7c8648b1239637e01fff8c7cc26d6de0259867ec44c06` |
| `swift_run.log` | run_log | 3,621,705 | `86cb8cab77c92dab06c3675d7bb440a5c754d4535686ad14334e5a46e7eda65a` |
| `t4b_build_report.json` | build_report_json | 5,770 | `8bf0eae9a71b320f9f7ea27bec23fad098b64fccd12899e4ccfea6b4a9f3c0f3` |
| `t4b_manifest.json` | manifest_json | 3,358 | `04b433c330eac6eb191abb1a32ebb34ea68d5a5c31a63e68abd483e1582da71a` |
| `t4b_validation.json` | validation_json | 9,988 | `ccffa340fe2c9bf82581088347b6218cbf2fcb176e8e3d0e942caff607c9e84e` |
| `t4b_yaml_manifest.json` | yaml_manifest_json | 346 | `7580195e9be318892d5cc61ef03383f53d89b588e62d9af279c0f7263f100b6c` |
| `task_level_0.txt` | text | 616 | `166cc9fac818242510fba22391142c85c1bed9ca88a684022e7616ece3a48306` |
| `timesteps.txt` | text | 3,397,275 | `f8d84d0133d28e62672491886020f4270f56821963063ebb8895a13fe2d8aa5f` |

이 SHA는 **current-state baseline**이다. 미래 변경 탐지에는 쓸 수 있지만, 2026-12-02 실행 시점과 동일했다는 증거는 아니다.

## 3. T4-2 43개 증거 수준

T4-2 43개의 실제 구성은 **38 core + 5 SWIFT runtime extras**다. 과거 가설인 “38 core + 4 conditional + 1 unknown”과 총수만 43으로 같고 구성은 다르다. conditional 4개(`t4b_final_verify.json`, `logs/build.log`, `logs/preflight.log`, `T4B_SHA256_MANIFEST.txt`)는 실제로 존재하지 않는다.

| 구분 | 파일 | 개수 |
|---|---|---:|
| core | combined HDF5 | 1 |
| core | main YAML | 1 |
| core | snapshot HDF5 | 25 |
| core | snapshot XMF | 1 |
| core | restart | 2 |
| core | `swift_run.log` | 1 |
| core | `statistics.txt` | 1 |
| core | T4B JSON 4 | 4 |
| core | T7 MP4 2 | 2 |
| runtime extra | `dependency_graph_0.csv` | 1 |
| runtime extra | `task_level_0.txt` | 1 |
| runtime extra | `timesteps.txt` | 1 |
| runtime extra | `used_parameters.yml` | 1 |
| runtime extra | `unused_parameters.yml` | 1 |
| **합계** | | **43** |

T24 33개 밖의 T4-2 10개는 T7 MP4 2, T4B JSON 4, `swift_run.log`, `dependency_graph_0.csv`, `task_level_0.txt`, `timesteps.txt`다. 이 중 T7 MP4 2개는 T7 문서 기준선이 있어 35/43 커버리지에 포함되고, 나머지 8개가 no-baseline이다.

| Tier | 의미 | 개수 | 파일 |
|---|---|---:|---|
| A | T4B 실행 완료 문서 (2026-12-03 00:15–00:30 KST) | 2 | combined, main YAML |
| B | 실행 후 초기 문서 (E-078, T7) | 5 | snapshots 0000/0013/0024, T7 MP4 2 |
| C | T24 (2026-12-03 23:06:04 KST) 신규 | 28 | 나머지 snapshots 22, restart 2, XMF, statistics, used/unused YAML |
| D | T12 current only (2026-12-04 08:48 KST) | 8 | dependency_graph, swift_run.log, T4B JSON 4, task_level, timesteps |
| **합계** | | **43** | |

**중요:** snapshots/restart에 대해 “최초 실행 당시 전체 SHA”는 존재하지 않는다. T24는 실행 종료 후 약 24시간 뒤의 기준선이며, 최초 실행 시점 증거로 소급 해석하지 않는다. A는 실행 완료 문서, B는 실행 후 초기 문서, C는 T24, D는 T12 현재값이다.

43개 전체 행은 `T4-2_43_evidence_levels.csv`에 있다.

### 3.1 판정

**CONDITIONAL.** 43/43 파일 존재, 35/43 기준선 커버, 8/43 기준선 없음, 0 mismatch. T4-2 Scientific CONDITIONAL PASS와 90% 비결합 기준 미완화는 그대로 유지한다.

## 4. T4-1 손실 분류와 조사 종료

### 4.1 현재 41개 분류

| 분류 | 개수 | 내용 |
|---|---:|---|
| 원본 보존 | 7 | combined, main YAML, YAML backup 2, failed log 2, `swift_run.log` |
| 2026-12-03 재실행 덮어쓰기 | 34 | snapshots 25, XMF 1, restart 2, statistics, dependency_graph, task_level, timesteps, used/unused YAML |
| **합계** | **41** | |

4개 FULL_MATCH는 combined, main YAML, YAML backup 2개다. 나머지 37개는 NO_BASELINE이며 mismatch는 0이다. 현재 snapshots 25개와 Restart 2개는 mtime 2026-12-03 06:00–08:41 UTC로, 원본이 아니라 비계획 재실행 결과다.

41개 전체 분류는 `T4-1_41_classification.csv`에 있다.

### 4.2 복구 조사 결과

| 후보 | 결과 | 판정 |
|---|---|---|
| WSL 내부 검색 | 원본 snapshots/Restart/statistics 미발견 | NOT_FOUND |
| `D:\SOULM` | Windows 사용자 폴더. SWIFT 없음 | NOT_APPLICABLE |
| `D:\SWIFT_DATA` | 빈 폴더 | NOT_FOUND |
| VSS / Shadow Copy | 2026-12-12 16:44:47 생성 C: shadow copy 1개. 사고 이전 사본 없음 | NO_PRE_INCIDENT_COPY |
| Windows File History | 비활성화, 연결된 백업 드라이브 없음 | NOT_CONFIGURED |
| 과거 WSL/VHDX/압축 백업 | 사용자 미발견 | NOT_FOUND_BY_USER |
| OneDrive/외부 백업 | T4-1 원본 사본 확인되지 않음 | NOT_FOUND |
| 기타 후보 | 사용자 결정으로 조사 종료 | SEARCH_CLOSED_BY_USER |

**비단정 원칙:** “기술적으로 모든 복구 가능성이 소멸했다”고 기록하지 않는다. 법의학적 디스크 이미징, 삭제 파일 카빙, VHDX 내부 unallocated block 분석, 물리 디스크 수준 복구는 수행하지 않았다. T12는 현재 확인 가능한 운영 범위의 조사를 사용자 승인으로 종료한 것이다.

## 5. T8 Phase 2/3 회수 상태

### 5.1 로컬 산출물

| 항목 | 경로 | SHA/상태 |
|---|---|---|
| Phase 2 source 4개 | `/home/ubuntu/T8_work/ref/` | 4개 SHA가 `PHASE2_REPORT.md`와 일치 |
| Phase 2 regression | `phase3/phase2_regression/results/phase2_regression.json` | **13/13 PASS**, source_hashes_match_report=true |
| Phase 3 source 8개 | `/home/ubuntu/T8_work/deliverables/phase3/src/` | ZIP과 로컬 디렉터리 SHA 전부 SAME |
| Phase 3 ZIP | `/home/ubuntu/T8_work/deliverables/T8_PHASE3_IMPLEMENTATION.zip` | `ec4ea236100c12d2ed4d6835919d9b853a21a80a59ada4ffad6db2fc983f9b7e` |
| ZIP 무결성 | `unzip -t` | no errors |
| ZIP 내부 SHA256SUMS | `sha256sum -c` | rc=0 |
| Phase 3 results | `phase3_results.json` | Phase 3 17/17 PASS, Phase 2 회귀 13/13 PASS, 실행 합계 30/30 |
| T24 | `T24_WSL_CHECK.sh` | Phase 3 보고서에서는 `PENDING_USER_EVIDENCE`였으나, T24 33개 SHA 파일로 33/33 MATCH 확인 |

Phase 2 source SHA:

| 파일 | SHA-256 |
|---|---|
| `t8_common.py` | `5647bbf95aa1c29b10d0c633cdb5ee4a273507d1ab6b5c2ed0750744d26722cc` |
| `preflight_validator.py` | `311278581c6b40d9d5c159d3f7e7cc1288a997148e354eeac592fb284cb2b6fb` |
| `manifest_validator.py` | `4356581826faf41b1ee622a8aa8f21eed7c00ac9e191ccedd8d2076e44af4f46` |
| `run_phase2_tests.py` | `f52fdd597e6f90b604811451cbf28a72743ed8ed9b009293320693bd16aecb40` |

Phase 3 source SHA:

| 파일 | SHA-256 |
|---|---|
| `t8_common3.py` | `72532bede88ff26052865102f35d99e758f885b4e6ba657e60b8a9a49025341e` |
| `t8_registry.py` | `763427f0ec69b2c4952e3bc79045fd010b56082c2e2be482b40b8e8d35c6cc8d` |
| `t8_lock.py` | `d0f7c5b0d7c829b530e4c1323d469a1a1f65d63f60f711fff612423530aa220e` |
| `t8_manifest.py` | `465c90da2eb1c569a3391a1101fcee6b6b0f9a60b3960535885ada21a7012474` |
| `t8_run_guard.py` | `44f8ca3a11ba2b9dff90b0c93002e1a4e931c76976ed3403cac64318ab30bad3` |
| `fake_swift.py` | `368b3ec7238644c87755a70dae3f0362687ea43828508298fd616eb1a566dd5a` |
| `run_phase3_tests.py` | `1c8eb38bed8b43b0ed224bf27b9e256ace3e2ef4a187efe5dca773ee6b76b119` |
| `build_evidence.py` | `bd9c133803d8e1a758cd64556381eb255a547a34e54c4c1a0f404eb37e79f2ad` |

### 5.2 GitHub master에 없는 것

| 범주 | GitHub master 상태 |
|---|---|
| Phase 2 source 4개 | 없음 |
| Phase 3 source 8개 | 없음 |
| `T8_PHASE3_DESIGN.md` | 없음 |
| `T8_PHASE3_TEST_PLAN.md` | 없음 |
| `T8_OPEN_DECISIONS.md` | 없음 (v2 통합 patch에서 추가) |
| `T8_MANIFEST_SCHEMA.json` | 없음 |
| `T8_REGISTRY_SCHEMA.json` | 없음 |
| Phase 2/3 results·evidence | 없음 |
| 현재 있는 T8 파일 | `GPT/scripts/t8_preflight_readonly.py`, `GPT/docs/T8_PREFLIGHT.md`뿐 |

> **역사 표기 각주 (2026-12-12):** 이 표의 원 보고서에는 `OPEN_DECISIONS.md`로 적혀 있었으나, 실제 T8 문서 파일명은 `T8_OPEN_DECISIONS.md`다. 표는 당시 GitHub master 상태를 기록한 것이며, 원 표기는 이 각주로 보존한다. v2 통합 patch 적용 후의 정본 상태는 별도 통합 보고서를 따른다.

즉 “Phase 2 13/13, Phase 3 17/17 PASS”는 **로컬 ZIP과 보고서에만 존재**하고, GitHub 정본에는 구현 본체가 없다. T8 전환 전에 이 파일들을 정본에 반영할 후보 목록과 SHA를 확정해야 한다.

### 5.3 시험 수 표기 정정

- Phase 3 `phase3_results.json`: tests 17, pass 17, fail 0, phase2_regression `13/13`.
- Phase 2 regression: 13/13.
- 실행 시험 합계: **17 + 13 = 30/30**.
- 기존 “31/31”은 17+13+T24 1을 합산한 표현이다. T24는 당시 `PENDING_USER_EVIDENCE`였고, 현재는 **33/33 MATCH**로 별도 확정됐다.
- 올바른 표기: **Phase 3 17/17, Phase 2 13/13, 실행 30/30; T24 33/33**.

### 5.4 잔여 위험

| 위험 | 내용 | 필요한 조치 |
|---|---|---|
| Registry schema 불일치 | 2026-12-03 원본에는 `quarantined` 없음 | T8 개발 브랜치에서 schema 결정·검증 |
| last-good 한 revision 손실 | last-good이 교체 전 revision | “교체 전” 유지 vs “교체 후 최신 검증본” 결정 |
| binary symlink TOCTOU | 검증과 exec 사이 창 | RUN_DIR 복사 실행 또는 fd 기반 exec |
| WSL ext4 미검증 | Sandbox 일반 FS만 시험 | WSL ext4에서 T14/T20/T25/T30 재실행 |
| 단일 호스트 flock | NFS/다중 호스트 보장 없음 | 단일 WSL 호스트 전제 명시 |
| 조기 실패 manifest | validator-PASS 보장 없음 | 조기 실패 정책 결정 |
| 실제 SWIFT/HDF5 미시험 | fake_swift 고정 바이트 | 실제 HDF5 partial/restart 시험은 별도 Gate |
| O-01 | 실제 Registry/RUNS_ROOT 생성 미승인 | 사용자 승인 후 bootstrap |

## 6. GitHub 문서와 실제 진행 상태의 차이

| 문서 | 현재 문구 | 실제 | 조치 |
|---|---|---|---|
| `GPT/TICKETS.md:39` | T24 prefix-only | T24 33개 full SHA 전부 일치, 35/43 기준선 | 정정 블록 추가 |
| `GPT/docs/PROJECT_STATUS.md:9,87,92,465` | T24 CONDITIONAL, prefix-only | T24 33/33 MATCH, T4-2 35/43 | 정정 블록 추가 |
| `GPT/docs/T8_PREFLIGHT.md:133` | snapshot 3개 prefix-only | T24 33개 full SHA | 정정 블록 추가 |
| `GPT/docs/PLATFORM_REBASELINE_2026-12-04.md:28` | prefix-only, full baseline 없음 | T24 33개 full SHA | 정정 블록 추가 |
| `GPT/docs/T4B_ARTIFACT_MANIFEST.md` | log/statistics/restart/snapshots “미확보” | T24가 33개 SHA 확보 | 정정 블록 추가 |
| `GPT/tickets/T8.md:39` | T24 prefix-only | T24 33/33 MATCH | 정정 블록 추가 |
| GitHub master | Phase 2/3 코드·설계·결과 없음 | 로컬 ZIP에만 존재 | T8 통합 후보 검토 |

이 보고서는 master를 직접 수정하지 않는다. 위 표의 정정은 **`T12_CLOSURE_COMMIT_CANDIDATE.diff`**로 제출하며, commit/push는 사용자 검토·승인 후 수행한다.

## 7. T12 마감 및 T8 전환 조건

### 7.1 T12 마감 조건

| 조건 | 최종 상태 |
|---|---|
| T4-1 외부 복구 후보 조사 | **완료 — SEARCH_CLOSED_BY_USER** |
| T4-2 43개 inventory | **43/43 확정** |
| T4-2 기준선 | **35/43, 8 no-baseline 명시** |
| T24 vs T12 | **33/33 MATCH** |
| 원본 무변경 | **확인** |
| SHA backfill 금지 | **준수** |
| 사용자 승인 | **승인 완료** |

T12는 “T4-1 원본을 찾았다”가 아니라 **“원본 손실을 증거로 확정하고, T4-2 35/43 기준선을 확보했으며, 남은 8개를 명시적으로 no-baseline으로 남긴다”**로 마감한다.

### 7.2 T8 전환 조건

| Gate | 조건 | 현재 |
|---|---|---|
| G1 | Phase 2/3 source·design·test plan·results를 GitHub에 반영할 후보 확정 | 로컬 ZIP에만 존재 |
| G2 | `T8_REGISTRY_SCHEMA.json` `data_status=quarantined` 결정 | 미결 |
| G3 | last-good 시점 결정 | 미결 |
| G4 | early failure manifest 정책 결정 | 미결 |
| G5 | WSL ext4에서 T14/T20/T25/T30 재실행 | 미실행 |
| G6 | O-01 실제 Registry/RUNS_ROOT bootstrap 승인 | 미승인 |
| G7 | T24 WSL 33 SHA 확인 | **완료 (33/33 MATCH)** |
| G8 | 실제 SWIFT 실행 전 사용자 승인 | 미승인 |

G1–G6이 끝나기 전에는 실제 Registry/RUNS_ROOT를 만들거나 실제 SWIFT 장시간 계산을 시작하지 않는다.

## 8. 산출물

| 파일 | 내용 |
|---|---|
| `T24_vs_T12_comparison.csv` | T24 33개와 T12 SHA 파일별 대조 |
| `T4-2_43_evidence_levels.csv` | T4-2 43개 증거 tier와 기준선 |
| `T4-1_41_classification.csv` | T4-1 41개 원본/재실행 분류 |
| `T8_recovery_inventory.csv` | T8 Phase 2/3 로컬 파일 SHA 목록 |
| `T12_CLOSURE.md` | T12 공식 종료 기록 |
| `T12_CLOSURE_REPORT.md` | 이 기술 보고서 |
| `T12_T8_RESUME_SHA256SUMS.txt` | 산출물 SHA |

## 9. 2026-12-12 최신 상태 정정

- Supabase `swift-run-registry`는 **ACTIVE_HEALTHY**, PostgreSQL 17, public 테이블 0개, migrations 0개다. 서비스는 살아 있지만 DB schema와 SWIFT 연동은 아직 없다.
- `D:\SWIFT_DATA`는 렌더링 작업·대용량 임시 파일·최종 MP4 우선이며, 과학 원본은 WSL ext4에 유지한다.
- 기존 WSL ext4/VHDX는 이전하지 않는다. 독립 Archive/백업은 T13에서 검증한다.
- T8은 OPEN이다. T12 종료 시점의 Sandbox 30/30은 역사값으로 유지하며, T8 후속 구현 및 검증은 T8 개발 브랜치에서 별도 관리한다.
- T12 판정과 T8 후속 변경 단위는 분리한다.

## 10. ChatGPT 독립 검증 — 2026-12-12

사용자 제공 ChatGPT 검증에서 이전 후보 ZIP의 무결성과 증거 수가 확인됐다. 이는 T12 종료의 외부 검증 기록이며, T4-2의 CONDITIONAL 판정을 PASS로 승격하지 않는다.

| 검사 | 결과 |
|---|---:|
| ZIP SHA | 일치 |
| 내부 SHA256SUMS | 20/20 PASS |
| T12 evidence | 11/11 PASS |
| T8 evidence | 8/8 PASS |
| T8 원본 source SHA / syntax | 12/12 / 12/12 |
| 기존 GitHub blob | 8/8 일치 |
| T24–T12 CSV | 33/33 일치 |
| T4-2 분류 | 43/43 일치 |

T24는 실행 종료 후 약 24시간 뒤에 생성된 기준선이므로 historical integrity의 소급 증거가 아니다. T4-2는 43/43 존재, 35/43 기준선, 8 no-baseline, mismatch 0, **CONDITIONAL**을 유지한다.

상세: `GPT/evidence/T12_2026-12-12/CHATGPT_INDEPENDENT_VERIFICATION.md`.
