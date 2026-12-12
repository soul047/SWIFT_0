# T12 WSL 인벤토리 분석 보고서

작성일: 2026-12-04 (KST)  
입력: 사용자 WSL에서 실행한 `t12_readonly_inventory.py` 출력  
원칙: 읽기 전용 증거 분석. 원본 파일 수정·이동·삭제·압축 없음.

## 0. 입력 증거

| 파일 | 크기 | SHA-256 |
|---|---:|---|
| `README.txt` | 522 B | `daa65ee2e597e6453651fdbfdbc787187c2fe6ef0cfdf7ed709d9af925b4b531` |
| `t12_inventory.csv` | 63,625 B | `899317df8a7340fb07a497bb26bd2b97181cd6721c7edf9bca0ab88ed5bd335d` |
| `t12_inventory.json` | 358,472 B | `a6514184e6b6dd3406c33c9e4a3fb58f9e72023f31625fef13cb211846f56904` |

- JSON schema: `1.0`
- Tool: `t12_readonly_inventory.py` v1.0.0 (READ_ONLY)
- Run: `2026-12-03T23:48:29.622892+00:00` → `2026-12-03T23:48:33.590309+00:00`
- Host: `minhoo` / `Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.43` / Python 3.14.4
- Hash enabled: `True`, strict: `False`
- Files: 174, directories: 11, errors: 0, symlinks: 0, other: 0

## 1. 전체 요약

| Target | Expected | Actual | Count status | Bytes | Full match | Mismatch | No baseline |
|---|---:|---:|---|---:|---:|---:|---:|
| `T4-1_DemoImpactRun3` | — | 41 | `EXPECTED_UNKNOWN` | 398,053,054 | 4 | 0 | 37 |
| `T4-2_DemoImpactRun4` | 43 | 43 | `MATCH` | 464,991,520 | 7 | 0 | 36 |
| `T10_target_snapshots` | 1 | 7 | `MISMATCH` | 60,502,049 | 1 | 0 | 6 |
| `T10_impactor_snapshots` | 1 | 7 | `MISMATCH` | 14,781,731 | 1 | 0 | 6 |
| `SWIFT_build_backups` | — | 76 | `EXPECTED_UNKNOWN` | 17,098,002 | 0 | 0 | 76 |
| `D_SWIFT_DATA` | — | 0 | `PROBE_ONLY` | 0 | 0 | 0 | 0 |
| **Total** | — | **174** | **WARN** | **955,426,356** | **13** | **0** | **161** |

- 총 용량: 955,426,356 B (911.2 MiB)
- SHA 계산: OK 174, error 0, changed during hash 0
- Overall: `WARN`
- Warnings: `T4-1_DemoImpactRun3:BASELINE_UNAVAILABLE,T4-2_DemoImpactRun4:BASELINE_UNAVAILABLE,T10_target_snapshots:MISMATCH,T10_target_snapshots:BASELINE_UNAVAILABLE,T10_impactor_snapshots:MISMATCH,T10_impactor_snapshots:BASELINE_UNAVAILABLE,SWIFT_build_backups:BASELINE_UNAVAILABLE`

## 2. T4-2 DemoImpactRun4 — 43/43 MATCH

### 2.1 실제 43개 구성

| 구성 | 개수 | 파일 |
|---|---:|---|
| Combined HDF5 | 1 | `t4_combined_r99_box4.hdf5` |
| Main YAML | 1 | `t4_impact_r99_box4.yml` |
| Snapshot HDF5 | 25 | `snapshots/t4_impact_r99_box4_0000.hdf5`–`0024.hdf5` |
| Snapshot XMF | 1 | `snapshots/t4_impact_r99_box4.xmf` |
| Restart | 2 | `restart/swift_000000.rst`, `.prev` |
| Run log | 1 | `swift_run.log` |
| Statistics | 1 | `statistics.txt` |
| T4B JSON | 4 | `t4b_build_report.json`, `t4b_validation.json`, `t4b_manifest.json`, `t4b_yaml_manifest.json` |
| T7 video | 2 | `T7_collision.mp4`, `T7_collision_v2.mp4` |
| SWIFT runtime extras | 5 | `dependency_graph_0.csv`, `task_level_0.txt`, `timesteps.txt`, `unused_parameters.yml`, `used_parameters.yml` |
| **Total** | **43** | |

### 2.2 이전 43개 가설과의 차이

이전 가설: **38 core + 4 conditional + 1 unknown = 43**.

실제: **38 core + 5 SWIFT runtime extras = 43**.

개수는 43으로 맞지만, **구성은 다릅니다.** 이전 가설의 conditional 4개는 실제로 없습니다.

| 이전 가설 파일 | 실제 존재 |
|---|---|
| `t4b_final_verify.json` | 없음 |
| `logs/build.log` | 없음 |
| `logs/preflight.log` | 없음 |
| `T4B_SHA256_MANIFEST.txt` | 없음 |

대신 실제 43개에는 SWIFT가 실행 중 생성한 아래 5개가 포함됩니다.

- `dependency_graph_0.csv`
- `task_level_0.txt`
- `timesteps.txt`
- `unused_parameters.yml`
- `used_parameters.yml`

따라서 **43개 count MATCH는 “가설대로 43개가 맞았다”는 뜻이 아니라, “총 개수만 우연히 43개로 맞았다”**로 기록해야 합니다.

### 2.3 SHA 기준선 대조

**FULL_MATCH 7개**

| 파일 | SHA-256 |
|---|---|
| `T7_collision.mp4` | `418821b2ecf458a7853d03ce8ebafe84724e3693fe35731a80fb5d532e17f8db` |
| `T7_collision_v2.mp4` | `fbd3be57f9f590b888219eb2915ae627ba8c39558670469866953f80248dfd0d` |
| `snapshots/t4_impact_r99_box4_0000.hdf5` | `e26ce6f847f1eb4241c570049b405709e17bc5aab4fd8307f9ce89b84767fbe3` |
| `snapshots/t4_impact_r99_box4_0013.hdf5` | `8e4ac0e9b6eaff33c6a4cea1b073146ffb889fb8b564dc41306a3eb13c483f58` |
| `snapshots/t4_impact_r99_box4_0024.hdf5` | `255feafcc1dc5dfa6d9793dedc1fd9d2bf467a395eed10e6ea26605d4b5ef017` |
| `t4_combined_r99_box4.hdf5` | `a2b87984b175c2ed38d7c94a1da092f3af6f21e275580c44604256dd2f9cda02` |
| `t4_impact_r99_box4.yml` | `115534657cae2218d33af79615449efd5e978ff52ffc01058cc6717b45146c70` |

**NO_BASELINE 36개**: 25 snapshots 중 22개, restart 2, XMF 1, `swift_run.log`, `statistics.txt`, T4B JSON 4, SWIFT runtime extras 5.

**MISMATCH 0개.** 현재 SHA가 알려진 기준선과 다른 파일은 없습니다.

### 2.4 판정

**CONDITIONAL.** 43/43 파일 존재, 7개 전체 SHA 일치, 0개 불일치. 나머지 36개는 과거 전체 SHA 기준선이 없어 PASS로 올릴 수 없습니다.

## 3. T4-1 DemoImpactRun3 — 41개, 원본 미복구

### 3.1 실제 41개 구성

| 구성 | 개수 | 파일 |
|---|---:|---|
| Snapshot HDF5 | 25 | `snapshots/t4_impact_r99_0000.hdf5`–`0024.hdf5` |
| Snapshot XMF | 1 | `snapshots/t4_impact_r99.xmf` |
| Restart | 2 | `restart/swift_000000.rst`, `.prev` |
| Combined HDF5 | 1 | `t4_combined_r99.hdf5` |
| YAML | 3 | `t4_impact_r99.yml`, `used_parameters.yml`, `unused_parameters.yml` |
| YAML backup | 2 | `.header_fix.bak_20261202`, `.selfgrav_fix.bak_20261202` |
| Failed run log | 2 | `swift_run_failed_20261202_155616.log`, `_160353.log` |
| Run log | 1 | `swift_run.log` |
| Statistics | 1 | `statistics.txt` |
| SWIFT runtime extras | 3 | `dependency_graph_0.csv`, `task_level_0.txt`, `timesteps.txt` |
| **Total** | **41** | |

### 3.2 원본 보존 vs 재실행 덮어쓰기

| 분류 | 개수 | 파일 | 판단 근거 |
|---|---:|---|---|
| 원본 보존 | 7 | `t4_combined_r99.hdf5`, `t4_impact_r99.yml`, YAML backup 2, failed log 2, `swift_run.log` | mtime 2026-12-02, full match 4개, 원본 로그 크기 3,881,370 B 일치 |
| 2026-12-03 재실행 덮어쓰기 | 34 | snapshots 25, XMF 1, restart 2, statistics, dependency_graph, task_level, timesteps, used/unused params | mtime 2026-12-03 06:00–08:41 UTC |

### 3.3 SHA 기준선 대조

**FULL_MATCH 4개**

| 파일 | SHA-256 |
|---|---|
| `t4_combined_r99.hdf5` | `af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28` |
| `t4_impact_r99.header_fix.bak_20261202` | `5f8a8d4edd2a2d9d51ddccf0d0878c4029cefcff1fd2b918bc151424b74b9581` |
| `t4_impact_r99.selfgrav_fix.bak_20261202` | `ea9efff17a08caef4ae30b75b0703f4a87a6eddfe9bd050472bfb5eb221f9326` |
| `t4_impact_r99.yml` | `cea49271295e7c195daa0c41836e7324a4266dd69bf72042976c12007ef6e7a2` |

**NO_BASELINE 37개. MISMATCH 0개.**

### 3.4 판정

- 원본 combined HDF5, main YAML, YAML backup 2개, failed log 2개, `swift_run.log`는 보존됐습니다.
- 원본 snapshots 25개, Restart 2개, statistics는 현재 없습니다. 현재 25개 snapshots와 Restart 2개는 **2026-12-03 재실행 결과**입니다.
- 따라서 T4-1 원본은 `exact-recovered`가 아니며, 현재 로컬 범위에서는 **미복구**입니다.
- 남은 외부 후보: Windows Volume Shadow Copy, File History, OneDrive version history, 외부/압축 백업. 아직 미확인입니다.

## 4. T10 — SHA 불일치가 아니라 파일 수 불일치

| Target | Expected | Actual | HDF5 | XMF | Final 0005 | Earlier HDF5 | SHA mismatch |
|---|---:|---:|---:|---:|---|---:|---:|
| `T10_target_snapshots` | 1 | 7 | 6 | 1 | FULL_MATCH | 5 | 0 |
| `T10_impactor_snapshots` | 1 | 7 | 6 | 1 | FULL_MATCH | 5 | 0 |

T10 target/impactor는 각각 **6개 HDF5 + 1개 XMF = 7개**입니다. 최종 `0005.hdf5`는 알려진 전체 SHA와 일치합니다. 나머지 earlier HDF5 5개와 XMF 1개는 기준선이 없습니다. `MISMATCH`는 예상 1개 대비 실제 7개라는 **count mismatch**이며, SHA 손상이 아닙니다.

## 5. SWIFT_build_backups

- 76개 파일, 17,098,002 B (16.3 MiB), 디렉터리 7개.
- 전체 SHA 0개 일치, 76개 NO_BASELINE, 0개 mismatch.
- T4-1/T4-2 원본 복구와 직접 관련된 증거는 아닙니다.

## 6. D:\SWIFT_DATA

- `/mnt/d/SWIFT_DATA` root exists, directory, symlink 아님.
- probe mode, actual files 0, directories 0, bytes 0.
- 따라서 D:\SWIFT_DATA는 현재 비어 있으며 T4-1 원본 복구 소스가 아닙니다.

## 7. 최종 판정

| 항목 | 판정 | 근거 |
|---|---|---|
| T4-2 | **CONDITIONAL** | 43/43 count MATCH, 7 full match, 36 no baseline, 0 mismatch |
| T4-1 | **원본 미복구** | 원본 7개 보존, snapshots/Restart/statistics는 2026-12-03 재실행 결과 |
| T10 | **SHA 정상, count MISMATCH** | final 0005 full match, earlier 5 HDF5 + XMF no baseline |
| 전체 | **WARN** | 174 files, 13 full match, 0 mismatch, 161 no baseline |

## 8. 해석상 주의

- 이 보고서의 SHA-256은 **현재 상태 값**입니다. 원본 실행 시점 이후 변경되지 않았다는 역사적 증명이 아닙니다.
- `NO_BASELINE`은 “파일이 정상”이라는 뜻이 아니라 “비교할 과거 전체 SHA가 없다”는 뜻입니다.
- T4-2 43개 count MATCH는 구성까지 맞았다는 뜻이 아닙니다. 실제 구성은 38 core + 5 SWIFT runtime extras입니다.
- T4-1 current snapshots는 원본이 아니라 2026-12-03 비계획 재실행 결과입니다.

## 9. 다음 단계

1. T4-2는 CONDITIONAL로 유지하고, 36개 no-baseline 파일은 “T12 현재 SHA”로 별도 라벨링하지 않는 한 PASS로 올리지 않습니다.
2. T4-1 원본 복구는 D드라이브가 아니라 **C드라이브의 VSS/File History/OneDrive version history**를 읽기 전용으로 확인합니다.
3. C드라이브 정리 시 `SWIFT`, `SWIFT-settling-build`, `DemoImpactRun3/4`, `T12_reports`, `SWIFT-build-backups`는 삭제 대상에서 제외합니다.
4. WSL VHDX compaction/이동은 T12 증거 확보 후 별도 승인으로 진행합니다.

