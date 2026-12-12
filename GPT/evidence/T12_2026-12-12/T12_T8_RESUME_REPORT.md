# SWIFT_0 T12 증거 보강 및 T8 전환 준비 보고서

작성일: 2026-12-12 (KST)  
정본: `soul047/SWIFT_0`, master, HEAD `e911636911ea7b929d09c730da91eb981d756821`  
원칙: 읽기 전용 증거 분석. 기존 RUN_DIR·HDF5·YAML·로그·Restart 수정·이동·삭제·압축 없음. Git commit/push 없음. Supabase 연결 없음.

## 1. 결론 요약

| 항목 | 결과 |
|---|---|
| T24 33개 SHA | **33/33 MATCH**, mismatch 0, missing 0 |
| T4-2 기준선 커버리지 | **35/43**, 남은 no-baseline 8개 |
| T4-2 판정 | **CONDITIONAL** — 43/43 존재, 35개 기준선, 8개 기준선 없음, 0 mismatch |
| T4-1 | **원본 미복구** — 원본 7개 보존, 34개는 2026-12-03 재실행 결과 |
| T10 | **SHA 정상, count MISMATCH** — final 0005 full match |
| T8 Phase 2/3 | **실행 30/30 PASS** — Phase 3 17/17 + Phase 2 13/13. T24는 별도로 **33/33 MATCH** |
| GitHub 반영 | **미반영** — Phase 2/3 코드·설계·결과가 master에 없음 |

가장 중요한 변화는 T4-2다. T24가 33개 전체 SHA를 제공하면서 기존 7개와 합쳐 **35/43 파일에 비교 기준선**이 생겼다. 이전 7/43보다 크게 강화됐지만, 8개는 여전히 과거 기준선이 없어 PASS가 아니라 CONDITIONAL이다.

## 2. T24와 T12 SHA 대조

### 2.1 입력 증거

| 파일 | 크기 | SHA-256 |
|---|---:|---|
| `T24_20261203_230604_SHA256SUMS.txt` | 3,347 B | `7fa3542099a8403763090d508fb9221cda70dd09f45f56dd5c81828b43e1b559` |
| `t12_inventory.json` | 358,472 B | `a6514184e6b6dd3406c33c9e4a3fb58f9e72023f31625fef13cb211846f56904` |
| `t12_inventory.csv` | 63,625 B | `899317df8a7340fb07a497bb26bd2b97181cd6721c7edf9bca0ab88ed5bd335d` |

T24 스크립트의 SHA 범위는 snapshots 25 + XMF 1 + restart 2 + YAML 3 + statistics 1 + combined 1 = **33개**다. `swift_run.log`는 `run.log` 패턴에 걸리지 않아 T24 SHA 범위에서 제외된다.

### 2.2 대조 결과

| 구분 | 개수 |
|---|---:|
| T24 항목 | 33 |
| T12와 MATCH | **33** |
| MISMATCH | **0** |
| T12에 없음 | **0** |

33개 전부 현재 T12 SHA와 일치한다. 전체 33행은 `T24_vs_T12_comparison.csv`에 있다.

T24 33개의 범주별 구성은 다음과 같다.

| 범주 | 개수 |
|---|---:|
| snapshot HDF5 | 25 |
| restart | 2 |
| snapshot XMF | 1 |
| statistics | 1 |
| combined HDF5 | 1 |
| YAML (`t4_impact_r99_box4.yml`, `used_parameters.yml`, `unused_parameters.yml`) | 3 |
| **합계** | **33** |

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

## 3. T4-2 43개 증거 수준

T4-2 43개의 실제 구성은 **38 core + 5 SWIFT runtime extras**다. 이전 가설인 “38 core + 4 conditional + 1 unknown”과 총수만 43으로 같고, 구성은 다르다. conditional 4개(`t4b_final_verify.json`, `logs/build.log`, `logs/preflight.log`, `T4B_SHA256_MANIFEST.txt`)는 실제로 존재하지 않는다.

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

## 4. T4-1 잔여 복구 후보

### 4.1 현재 41개 분류

| 분류 | 개수 | 내용 |
|---|---:|---|
| 원본 보존 | 7 | combined, main YAML, YAML backup 2, failed log 2, `swift_run.log` |
| 2026-12-03 재실행 덮어쓰기 | 34 | snapshots 25, XMF 1, restart 2, statistics, dependency_graph, task_level, timesteps, used/unused YAML |
| **합계** | **41** | |

4개 FULL_MATCH는 combined, main YAML, YAML backup 2개다. 나머지 37개는 NO_BASELINE이며 mismatch는 0이다. 현재 snapshots 25개와 Restart 2개는 mtime 2026-12-03 06:00–08:41 UTC로, 원본이 아니라 비계획 재실행 결과다.

41개 전체 분류는 `T4-1_41_classification.csv`에 있다.

### 4.2 복구 후보

| 우선순위 | 후보 | 접근 방법 | 기대 | 위험 |
|---:|---|---|---|---|
| 1 | C: VSS / Shadow Copy | 관리자 PowerShell `vssadmin list shadows` | 2026-12-03 15:00 KST 이전 shadow copy에 이전 `ext4.vhdx`가 있을 수 있음 | 라이브 VHDX 교체·덮어쓰기 금지. 읽기 전용 복사만 |
| 2 | File History | `C:\Users\soulm\AppData\Local\Microsoft\Windows\FileHistory` 확인 | VHDX 버전이 있으면 복구 후보 | WSL VHDX는 File History 대상이 아닐 가능성 |
| 3 | OneDrive version history | `C:\Users\soulm\OneDrive` 확인 | 프로젝트 문서·스크립트 사본 가능 | WSL ext4 내부 파일은 동기화되지 않음 |
| 4 | WSL export/old VHDX | C/D에서 `*.vhdx`, `*.tar` 검색 | 과거 export 사본이 있으면 최우선 | 라이브 VHDX와 혼동 금지 |
| 5 | 외부·압축 백업 | 사용자 외장 디스크/압축 파일 확인 | 가장 확실한 원본 후보 | 자동 접근 불가 |

D:\SOULM은 Windows 사용자 폴더이고 SWIFT가 없으며, D:\SWIFT_DATA는 0 files다. D드라이브 가설은 복구 후보에서 제외한다.

### 4.3 첫 번째 읽기 전용 명령

**관리자 권한 PowerShell**에서 아래 한 명령만 실행한다.

```powershell
vssadmin list shadows
```

기대 결과는 두 가지다.

- `No items found` 또는 shadow copy 없음: VSS 후보 없음. 다음은 File History와 OneDrive 확인으로 넘어간다.
- shadow copy 목록이 나옴: `Shadow Copy Volume`, `Creation Time`을 기록한다. 2026-12-03 15:00 KST 이전 생성본이 있으면 그 안의 `ext4.vhdx`를 **읽기 전용으로 복사**해 검사한다. 라이브 VHDX를 교체하거나 덮어쓰지 않는다.

오류 대응: `Access denied`면 관리자 권한이 아니다. PowerShell을 “관리자로 실행”해 다시 실행한다. `vssadmin`이 없으면 Windows 버전 문제이므로 `Get-CimInstance Win32_ShadowCopy`로 대체한다.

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
| `OPEN_DECISIONS.md` | 없음 |
| `T8_MANIFEST_SCHEMA.json` | 없음 |
| `T8_REGISTRY_SCHEMA.json` | 없음 |
| Phase 2/3 results·evidence | 없음 |
| 현재 있는 T8 파일 | `GPT/scripts/t8_preflight_readonly.py`, `GPT/docs/T8_PREFLIGHT.md`뿐 |

즉 “Phase 2 13/13, Phase 3 17/17 PASS”는 **로컬 ZIP과 보고서에만 존재**하고, GitHub 정본에는 구현 본체가 없다. T8 전환 전에 이 파일들을 정본에 반영할 후보 목록과 SHA를 확정해야 한다.

### 5.3 잔여 위험

| 위험 | 내용 | 필요한 조치 |
|---|---|---|
| Registry schema 불일치 | `T8_REGISTRY_SCHEMA.json`의 `data_status` enum에 `quarantined` 없음 | 스키마 개정 승인 또는 T31 요구 재조정 |
| last-good 한 revision 손실 | last-good이 교체 전 revision | “교체 전” 유지 vs “교체 후 최신” 결정 |
| binary symlink TOCTOU | 검증과 exec 사이 창 | 쓰기 불가 경로 고정 또는 fd 기반 exec |
| WSL ext4 미검증 | Sandbox 일반 FS만 시험 | WSL ext4에서 T14/T20/T25 재실행 |
| 단일 호스트 flock | NFS/다중 호스트 보장 없음 | 단일 WSL 호스트 전제 명시 |
| 조기 실패 manifest | validator-PASS 보장 없음 | 조기 실패 정책 결정 |
| 실제 SWIFT/HDF5 미시험 | fake_swift 고정 바이트 | 실제 HDF5 partial/restart 시험은 별도 Gate |
| O-01 | 실제 Registry/RUNS_ROOT 생성 미승인 | 사용자 승인 후 bootstrap |

## 6. GitHub 문서와 실제 진행 상태의 차이

| 문서 | 현재 문구 | 실제 | 조치 |
|---|---|---|---|
| `GPT/TICKETS.md:39` | T24 0000/0013/0024 prefix-only, 나머지 full SHA 없음 | T24 33개 full SHA 전부 일치, 35/43 기준선 | T12 완료 시 갱신 |
| `GPT/docs/PROJECT_STATUS.md:9,87,92,465` | T24 CONDITIONAL, prefix-only | T24 33/33 MATCH, T4-2 35/43 | T12 완료 시 갱신 |
| `GPT/docs/T8_PREFLIGHT.md:133` | snapshot 3개 prefix-only | T24 33개 full SHA | T12 완료 시 갱신 |
| `GPT/docs/PLATFORM_REBASELINE_2026-12-04.md:28` | prefix-only, full baseline 없음 | T24 33개 full SHA | T12 완료 시 갱신 |
| `GPT/docs/T4B_ARTIFACT_MANIFEST.md` | log/statistics/restart/snapshots “미확보” | T24가 33개 SHA 확보 | T12 완료 시 갱신 |
| `GPT/tickets/T8.md:39` | T24 prefix-only | T24 33/33 MATCH | T12 완료 시 갱신 |
| GitHub master | Phase 2/3 코드·설계·결과 없음 | 로컬 ZIP에만 존재 | T8 전환 시 반영 후보 |

문서와 실제가 다르지만, 이번 작업에서는 **임의로 수정하거나 commit/push하지 않는다.** 위 표는 T12 마감 시 일괄 갱신할 후보 목록이다.

## 7. T12 마감 및 T8 전환 조건

### 7.1 T12 마감 조건

| 조건 | 현재 | 마감 전 필요한 일 |
|---|---|---|
| T4-1 외부 복구 후보 조사 | D는 제외, VSS/File History/OneDrive/외부 백업 미확인 | VSS 첫 조사 → 결과 기록 |
| T4-2 43개 inventory | 43/43 확정 | CSV·보고서 보존 |
| T4-2 기준선 | 35/43, 8 no baseline | 8개를 “기준선 없음”으로 명시하고 CONDITIONAL 유지 |
| T24 vs T12 | 33/33 MATCH | 보고서·CSV 보존 |
| 원본 무변경 | 확인 | RUN_DIR 수정·이동·삭제 없음 |
| SHA backfill 금지 | 준수 | 현재 SHA를 과거 기준선으로 소급하지 않음 |
| 사용자 승인 | 필요 | T12 마감 승인 |

T12는 “T4-1 원본을 찾았다”가 아니라 **“원본 손실을 증거로 확정하고, T4-2 35/43 기준선을 확보했으며, 남은 8개를 명시적으로 no-baseline으로 남긴다”**로 마감할 수 있다.

### 7.2 T8 전환 조건

| Gate | 조건 | 현재 |
|---|---|---|
| G1 | Phase 2/3 source·design·test plan·results를 GitHub에 반영할 후보 확정 | 로컬 ZIP에만 존재 |
| G2 | `T8_REGISTRY_SCHEMA.json` `data_status=quarantined` 결정 | 미결 |
| G3 | last-good 시점 결정 | 미결 |
| G4 | early failure manifest 정책 결정 | 미결 |
| G5 | WSL ext4에서 T14/T20/T25 재실행 | 미실행 |
| G6 | O-01 실제 Registry/RUNS_ROOT bootstrap 승인 | 미승인 |
| G7 | T24 WSL 33 SHA 확인 | 완료 (33/33 MATCH) |
| G8 | 실제 SWIFT 실행 전 사용자 승인 | 미승인 |

G1–G6이 끝나기 전에는 실제 Registry/RUNS_ROOT를 만들거나 실제 SWIFT 장시간 계산을 시작하지 않는다.

## 8. 산출물

| 파일 | 내용 |
|---|---|
| `T24_vs_T12_comparison.csv` | T24 33개와 T12 SHA 파일별 대조 |
| `T4-2_43_evidence_levels.csv` | T4-2 43개 증거 tier와 기준선 |
| `T4-1_41_classification.csv` | T4-1 41개 원본/재실행 분류 |
| `T8_recovery_inventory.csv` | T8 Phase 2/3 로컬 파일 SHA 목록 |
| `T12_T8_RESUME_REPORT.md` | 이 보고서 |
| `T12_T8_RESUME_SHA256SUMS.txt` | 산출물 SHA |

