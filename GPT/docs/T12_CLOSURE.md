# T12 종료 기록 — T4-1 복구 조사 종료 및 T4-2 증거 기준선

작성: 2026-12-12 (KST)  
정본: `soul047/SWIFT_0`, master, HEAD `e911636911ea7b929d09c730da91eb981d756821`  
상태: **T12 CLOSED — 사용자 승인에 따른 조사 종료**  
범위: 읽기 전용 증거 조사. 기존 RUN_DIR·HDF5·YAML·로그·Restart 수정·이동·삭제·압축 없음. SWIFT 재실행 없음. Supabase 연결·변경 없음. Git commit/push 없음.

## 1. 최종 판정

| 항목 | 최종 판정 | 근거 |
|---|---|---|
| T4-1 원본 복구 | **NOT_RECOVERED / SEARCH_CLOSED_BY_USER** | WSL 내부, D:\\SOULM, D:\\SWIFT_DATA, VSS, File History, 과거 WSL/VHDX/압축 백업 조사 결과 |
| T4-1 현재 상태 | 원본 7개 보존, 2026-12-03 재실행 덮어쓰기 34개 | `T4-1_41_classification.csv` |
| T4-2 파일 존재 | **43/43** | T12 current inventory |
| T4-2 과거 SHA 기준선 | **35/43** | 기존 T4B/T7 기준선 7 + T24 신규 28 |
| T24 대조 | **33/33 MATCH**, mismatch 0, missing 0 | `T24_vs_T12_comparison.csv` |
| T4-2 남은 no-baseline | **8개** | 아래 4.3 |
| T4-2 Historical integrity | **CONDITIONAL** | 8개는 과거 기준선이 없어 PASS로 승격하지 않음 |
| T4-2 Scientific verdict | **CONDITIONAL PASS 유지** | 90% 비결합 기준 미완화 |
| SHA backfill | **금지·미수행** | T24/현재 SHA를 최초 실행 시점 기준선으로 소급하지 않음 |

T12는 “T4-1 원본을 찾았다”로 끝난 작업이 아니다. **T4-1 원본 손실을 현재 조사 범위의 증거로 확정하고, T4-2의 35/43 기준선을 확보했으며, 남은 8개를 명시적으로 no-baseline으로 남긴 작업**이다.

## 2. 조사 범위와 결과

| 조사 위치 | 결과 | 판정 | 한계 |
|---|---|---|---|
| WSL 내부 `/home/soulm` | T4-1 원본 snapshots/Restart/statistics 미발견 | NOT_FOUND | 사용자 실행 결과 보고 기준 |
| `D:\SOULM` | Windows 사용자 폴더. SWIFT 프로젝트·원본 없음 | NOT_APPLICABLE | D드라이브 초기 작업 가설은 성립하지 않음 |
| `D:\SWIFT_DATA` | 빈 폴더 | NOT_FOUND | 원본 없음 |
| VSS / Shadow Copy | 2026-12-12 16:44:47 생성 C: shadow copy 1개. 사고 이전 사본 없음 | NO_PRE_INCIDENT_COPY | 사용자 보고. 생성 시각은 KST로 기록 |
| Windows File History | 비활성화, 연결된 백업 드라이브 없음 | NOT_CONFIGURED | 사용자 보고 |
| 과거 WSL/VHDX/압축 백업 | 사용자가 발견하지 못함 | NOT_FOUND_BY_USER | 전체 디스크 forensic 검색은 수행하지 않음 |
| OneDrive/외부 백업 | T4-1 원본 사본 확인되지 않음 | NOT_FOUND | WSL ext4 내부 파일은 OneDrive 동기화 대상이 아님 |
| 기타 복구 후보 | 사용자 결정으로 조사 종료 | SEARCH_CLOSED_BY_USER | 추가 조사는 이번 T12 범위 밖 |

**중요:** 위 결과는 “대한민국 모든 저장 매체에서 기술적으로 복구 가능성이 완전히 소멸했다”는 단정이 아니다. 법의학적 디스크 이미징, 삭제 파일 카빙, VHDX 내부 unallocated block 분석, 물리 디스크 수준 복구는 수행하지 않았다. T12는 **현재 확인 가능한 운영 범위의 조사를 사용자 승인으로 종료**한 것이다.

## 3. T4-1 현재 파일 구성

| 분류 | 개수 | 내용 |
|---|---:|---|
| 원본 보존 | 7 | combined HDF5, main YAML, YAML backup 2, failed log 2, `swift_run.log` |
| 2026-12-03 재실행 덮어쓰기 | 34 | snapshots 25, XMF 1, restart 2, statistics, dependency graph, task level, timesteps, used/unused YAML |
| **합계** | **41** | |

- FULL_MATCH 4개: combined, main YAML, YAML backup 2.
- NO_BASELINE 37개, MISMATCH 0개.
- 현재 snapshots 25개와 Restart 2개는 2026-12-03 06:00–08:41 UTC mtime이며, 원본 T4-1 결과가 아니라 비계획 재실행 결과다.
- 현재 Run3는 T4-1 원본을 대체하지 않는다.

파일별 분류는 `GPT/evidence/T12_2026-12-12/T4-1_41_classification.csv`에 있다.

## 4. T4-2 증거 기준선

### 4.1 43개 구성

T4-2 43개는 **38 core + 5 SWIFT runtime extras**다. 과거 가설인 “38 core + 4 conditional + 1 unknown”은 총수만 같고 구성이 다르다. conditional 4개(`t4b_final_verify.json`, `logs/build.log`, `logs/preflight.log`, `T4B_SHA256_MANIFEST.txt`)는 실제로 존재하지 않는다.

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

### 4.2 T24 33개 대조

T24 파일은 2026-12-03 23:06:04 KST에 생성된 SHA 목록이며, 최초 T4-2 실행 시점의 기준선이 아니다. T24의 SHA 범위는 snapshots 25 + XMF 1 + restart 2 + YAML 3 + statistics 1 + combined 1 = 33개다. `swift_run.log`는 T24의 `run.log` 패턴에 걸리지 않아 제외된다.

| 구분 | 개수 |
|---|---:|
| T24 항목 | 33 |
| T12 현재 SHA와 MATCH | **33** |
| MISMATCH | **0** |
| T12에 없음 | **0** |

### 4.3 기준선 커버리지와 남은 8개

| 기준선 집합 | 개수 |
|---|---:|
| 기존 T4-2 FULL_MATCH | 7 |
| T24 33개 | 33 |
| 중복 | 5 |
| 합집합 기준선 커버리지 | **35** |
| T4-2 전체 | 43 |
| 남은 no-baseline | **8** |

남은 8개는 다음과 같다.

| 파일 | 유형 | T12 SHA-256 |
|---|---|---|
| `dependency_graph_0.csv` | csv | `0e033623db1244ad10a7c8648b1239637e01fff8c7cc26d6de0259867ec44c06` |
| `swift_run.log` | run_log | `86cb8cab77c92dab06c3675d7bb440a5c754d4535686ad14334e5a46e7eda65a` |
| `t4b_build_report.json` | build_report_json | `8bf0eae9a71b320f9f7ea27bec23fad098b64fccd12899e4ccfea6b4a9f3c0f3` |
| `t4b_manifest.json` | manifest_json | `04b433c330eac6eb191abb1a32ebb34ea68d5a5c31a63e68abd483e1582da71a` |
| `t4b_validation.json` | validation_json | `ccffa340fe2c9bf82581088347b6218cbf2fcb176e8e3d0e942caff607c9e84e` |
| `t4b_yaml_manifest.json` | yaml_manifest_json | `7580195e9be318892d5cc61ef03383f53d89b588e62d9af279c0f7263f100b6c` |
| `task_level_0.txt` | text | `166cc9fac818242510fba22391142c85c1bed9ca88a684022e7616ece3a48306` |
| `timesteps.txt` | text | `f8d84d0133d28e62672491886020f4270f56821963063ebb8895a13fe2d8aa5f` |

이 8개 SHA는 **T12 current-state baseline**이다. 미래 변경 탐지에는 사용할 수 있지만, 2026-12-02 실행 시점과 동일했다는 증거로 사용할 수 없다.

### 4.4 증거 tier

| Tier | 의미 | 개수 |
|---|---|---:|
| A | T4B 실행 완료 문서 (2026-12-03 00:15–00:30 KST) | 2 |
| B | 실행 후 초기 문서 (E-078, T7) | 5 |
| C | T24 (2026-12-03 23:06:04 KST) 신규 | 28 |
| D | T12 current only (2026-12-04 08:48 KST) | 8 |
| **합계** | | **43** |

파일별 tier는 `GPT/evidence/T12_2026-12-12/T4-2_43_evidence_levels.csv`에 있다.

## 5. T4-2 최종 판정

**Historical integrity: CONDITIONAL.** 43/43 파일 존재, 35/43 과거 SHA 기준선, 8/43 no-baseline, mismatch 0. 기준선이 없는 8개를 PASS로 승격하지 않는다.

**Scientific verdict: CONDITIONAL PASS 유지.** bound loss 0.07756%, energy residual -0.0483%, final mass 99.29%, unbound fraction 89.051%로 90% 기준에 0.949%p 미달한다. 90% 기준은 완화하지 않는다. T4 전체 CONDITIONAL PASS 판정도 변경하지 않는다.

## 6. 무결성·재현성 확인

- T4-1/T4-2 원본 HDF5·YAML·로그·Restart는 이번 작업에서 수정·이동·삭제·압축하지 않았다.
- T4-2 43개 파일은 읽기 전용으로 inventory·SHA 계산만 수행했다.
- T24 파일 SHA-256: `7fa3542099a8403763090d508fb9221cda70dd09f45f56dd5c81828b43e1b559` (3,347 B).
- T12 inventory JSON SHA-256: `a6514184e6b6dd3406c33c9e4a3fb58f9e72023f31625fef13cb211846f56904` (358,472 B).
- T12 inventory CSV SHA-256: `899317df8a7340fb07a497bb26bd2b97181cd6721c7edf9bca0ab88ed5bd335d` (63,625 B).
- T12 분석 산출물의 SHA 목록은 `GPT/evidence/T12_2026-12-12/T12_T8_RESUME_SHA256SUMS.txt`에 있다.
- T24 SHA를 과거 기준선으로 backfill하지 않았다.

## 7. T8 전환에 미치는 영향

T12 종료로 T8의 증거 Gate 중 T24 항목은 **33/33 MATCH**로 확정됐다. 그러나 T8은 다음 이유로 **OPEN**을 유지한다.

| Gate | 상태 | 남은 일 |
|---|---|---|
| T12 종료 | **CLOSED** | 없음 |
| T24 33/33 | **PASS** | 없음 |
| T4-2 35/43 | **CONDITIONAL** | 8개 no-baseline 명시 유지. backfill 금지 |
| T8 Phase 2/3 Sandbox | 13/13 + 17/17 = **30/30 PASS** | GitHub 정본 통합 후보 검토 |
| T8 schema `quarantined` | **불일치** | `T8_REGISTRY_SCHEMA.json` 수정 또는 T31 요구 재조정 |
| T8 last-good | **한 revision 손실 위험** | 복구 시점·revision 정책 결정 |
| T8 early failure manifest | **validator-PASS 보장 없음** | 조기 실패 정책 결정 |
| T8 binary TOCTOU | **잔여 창** | RUN_DIR 복사 실행 또는 fd 기반 exec |
| T8 WSL ext4 | **미검증** | WSL에서 T14/T20/T25/T30 재실행 |
| O-01 실제 Registry/RUNS_ROOT | **미승인** | 사용자 승인 후 bootstrap |

T8 Phase 3 보고서의 “31/31”은 17 + 13 + T24 1을 합산한 표현이다. T24는 당시 `PENDING_USER_EVIDENCE`였고, 현재는 **17/17 + 13/13 = 30/30, T24 별도 33/33**으로 표기한다.

> **2026-12-12 T8 후속:** 위 표는 T12 종료 시점 스냅샷이다. T12 종료 시점의 Sandbox 시험값 30/30은 역사값으로 유지한다. T8 후속 구현 및 검증은 T8 개발 브랜치에서 별도 관리한다.

## 8. 산출물과 검증

| 파일 | 내용 |
|---|---|
| `GPT/docs/T12_CLOSURE.md` | 이 종료 기록 |
| `GPT/docs/T12_CLOSURE_REPORT.md` | 기술 상세 보고서 |
| `GPT/evidence/T12_2026-12-12/README.md` | 증거 파일 provenance와 검증 방법 |
| `GPT/evidence/T12_2026-12-12/T24_20261203_230604_SHA256SUMS.txt` | T24 원본 SHA 목록 |
| `GPT/evidence/T12_2026-12-12/T24_vs_T12_comparison.csv` | T24 33행 대조표 |
| `GPT/evidence/T12_2026-12-12/T4-2_43_evidence_levels.csv` | T4-2 43행 증거 tier |
| `GPT/evidence/T12_2026-12-12/T4-1_41_classification.csv` | T4-1 41행 분류 |
| `GPT/evidence/T12_2026-12-12/T8_recovery_inventory.csv` | T8 Phase 2/3 로컬 SHA 인벤토리 |
| `GPT/evidence/T12_2026-12-12/T12_T8_RESUME_SHA256SUMS.txt` | T12 산출물 SHA |

검증 명령:

```bash
cd GPT/evidence/T12_2026-12-12
sha256sum -c T12_T8_RESUME_SHA256SUMS.txt
```

## 9. 종료 서명

- T12 상태: **CLOSED**
- T4-1: **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**
- T4-2: **43/43 존재, 35/43 기준선, 8 no-baseline, 0 mismatch, Historical CONDITIONAL**
- T4-2 Scientific: **CONDITIONAL PASS 유지**
- T8: **OPEN — GitHub 통합 후보 검토 단계**
- 실제 WSL 적용·Registry/RUNS_ROOT 생성·SWIFT 실행·Supabase 변경·Git commit/push: **미수행**

## 10. 2026-12-12 최신 상태 정정 — 종료 판정은 유지, 플랫폼 상태 추가

T12의 CLOSED 판정과 T4-1/T4-2 판정은 변하지 않는다. 다음은 종료 이후 확인된 플랫폼 상태다.

- Supabase `swift-run-registry`: 생성·재활성화 완료, **ACTIVE_HEALTHY**, PostgreSQL 17, public 테이블 0개, migrations 0개. DB schema/RLS/SWIFT 연동은 미구축이며 T14 범위다.
- `D:\SWIFT_DATA`: 렌더링 작업·대용량 임시 파일·최종 MP4 우선. 과학 원본은 WSL ext4에 유지하고 자동 이전하지 않는다.
- 기존 WSL ext4/VHDX 이전 없음. 독립 Archive/백업은 T13에서 검증한다.
- T8은 OPEN 유지. T12 종료 시점의 Sandbox 30/30은 역사값으로 유지하며, T8 후속 구현 및 검증은 T8 개발 브랜치에서 별도 관리한다.
- 다중 PC 계약과 Host Profile은 T8 개발 브랜치에서 별도 관리한다.

이 섹션은 기존 종료 서명을 삭제하지 않고 최신 상태만 추가한다.

## 11. ChatGPT 독립 검증 기록 — 2026-12-12

사용자가 제공한 ChatGPT 독립 검증 결과를 T12 종료 기록에 추가한다. 이는 Manus가 ChatGPT를 실행한 것이 아니라, 이전 후보 ZIP에 대한 외부 검증 기록이다.

| 항목 | 결과 |
|---|---|
| 이전 ZIP SHA-256 | `ddc87bc5fc07c18fbdc67a93ac3100dd9b741cc59d4dc0cc6aaa5e557325a2b1` |
| ZIP SHA | 일치 |
| 내부 SHA256SUMS | 20/20 PASS (19개 해시 대상 + SHA 파일 자체) |
| T12 evidence | 11/11 PASS |
| T8 evidence | 8/8 PASS |
| T8 원본 Python source SHA | 12/12 일치 |
| Python syntax | 12/12 PASS |
| 기존 GitHub 변경 대상 blob SHA | 8/8 일치 |
| T24–T12 CSV | 33/33 실제 대조 일치 |
| T4-2 인벤토리·증거 분류 | 43/43 일치 |

이 검증은 T12의 CLOSED 판정과 T4-2의 CONDITIONAL 판정을 바꾸지 않는다. T24 33/33은 2026-12-02 실행 시점의 SHA를 소급 증명하지 않으며, T4-2의 8개 no-baseline 파일은 current-state baseline으로 남는다.

상세 기록: `GPT/evidence/T12_2026-12-12/CHATGPT_INDEPENDENT_VERIFICATION.md`.
