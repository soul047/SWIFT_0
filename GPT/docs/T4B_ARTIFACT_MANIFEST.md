# T4-2 산출물 보존 매니페스트

작성: Manus, 2026-12-03 00:30 KST
목적: T4-2를 SWIFT_0 v1.0 기준 충돌 결과로 채택한 뒤, 원본 HDF5·YAML·로그·Restart·스냅샷을 덮어쓰기나 삭제 없이 보존하고 SHA-256 증거를 남긴다.

## 1. 보존 원칙

- `DemoImpactRun4`의 파일은 읽기 전용으로 취급한다. 삭제, 이름 변경, 덮어쓰기, 재생성을 금지한다.
- `DemoImpactRun3`(T4-1)과 T10 정착 원본은 수정하지 않는다.
- T4-3(5배 박스)을 실행하더라도 새 RUN_DIR을 사용하며, T4-2 산출물을 재사용해 덮어쓰지 않는다.
- 로그와 Restart는 분석·재현 증거이므로 보존한다. 실패 로그도 삭제하지 않는다.

## 2. 보존 대상과 SHA-256

| 파일 | 경로 | SHA-256 | 상태 |
|---|---|---|---|
| T4-2 결합 HDF5 | `DemoImpactRun4/t4_combined_r99_box4.hdf5` | `a2b87984b175c2ed38d7c94a1da092f3af6f21e275580c44604256dd2f9cda02` | 기록 완료 |
| T4-2 YAML | `DemoImpactRun4/t4_impact_r99_box4.yml` | `115534657cae2218d33af79615449efd5e978ff52ffc01058cc6717b45146c70` | 기록 완료 |
| T4-2 실행 로그 | `DemoImpactRun4/swift_run.log` | 미확보 | 보존, SHA 대기 |
| T4-2 통계 | `DemoImpactRun4/statistics.txt` | 미확보 | 보존, SHA 대기 |
| T4-2 Restart | `DemoImpactRun4/restart/swift_000000.rst` | 미확보 | 보존, SHA 대기 |
| T4-2 스냅샷 25개 | `DemoImpactRun4/snapshots/t4_impact_r99_box4_*.hdf5` | 미확보 | 보존, SHA 대기 |
| T4-2 빌드 로그 | `/tmp/t4b_build_20261202_194829/build.log` | 미확보 | 보존, SHA 대기 |
| T4-2 사전검증 로그 | `/tmp/t4b_preflight_20261202_193713/preflight.log` | 미확보 | 보존, SHA 대기 |
| T4-1 결합 HDF5 | `DemoImpactRun3/t4_combined_r99.hdf5` | `af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28` | 불변 |
| T4-1 YAML | `DemoImpactRun3/t4_impact_r99.yml` | `cea49271295e7c195daa0c41836e7324a4266dd69bf72042976c12007ef6e7a2` | 불변 |
| SWIFT 바이너리 | `/home/soulm/SWIFT/swift` | `0b6c02127ae3bd52d7e129c6b0d3e290565fcff574ba08fae9d61d404869e19d` | 불변 |
| T10 target 원본 | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5` | preflight에서 불변 확인 | 불변 |
| T10 impactor 원본 | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5` | preflight에서 불변 확인 | 불변 |

`DemoImpactRun4/t4b_manifest.json`과 `t4b_yaml_manifest.json`은 빌드·YAML 생성 시점의 SHA-256과 크기를 담고 있으므로 함께 보존한다.

`/tmp`에 있는 빌드 로그·사전검증 로그·최종 검증 JSON은 재부팅 시 사라질 수 있다. 다음 명령으로 `DemoImpactRun4` 안에 복사해 영구 보존한다. 원본을 수정하지 않고 새 파일만 만든다.

```bash
RUN=/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4 && \
mkdir -p "$RUN/logs" && \
cp -p /tmp/t4b_build_20261202_194829/build.log "$RUN/logs/" && \
cp -p /tmp/t4b_preflight_20261202_193713/preflight.log "$RUN/logs/" && \
cp -p /tmp/t4b_final_verify.json "$RUN/t4b_final_verify.json" && \
ls -l "$RUN/logs" "$RUN/t4b_final_verify.json"
```

## 3. 전체 SHA-256 매니페스트 생성 명령

아래 명령은 원본을 수정하지 않고, `DemoImpactRun4` 안에 새 매니페스트 파일만 만든다.

```bash
cd /home/soulm/SWIFT/examples/Planetary/DemoImpactRun4 && \
sha256sum \
  t4_combined_r99_box4.hdf5 \
  t4_impact_r99_box4.yml \
  swift_run.log \
  statistics.txt \
  restart/swift_000000.rst \
  snapshots/*.hdf5 \
  > T4B_SHA256_MANIFEST.txt && \
cat T4B_SHA256_MANIFEST.txt
```

성공하면 `T4B_SHA256_MANIFEST.txt`에 결합 HDF5·YAML·로그·통계·Restart·스냅샷 25개의 SHA-256이 한 줄씩 기록된다. 이 출력을 `GPT/docs/T4B_ARTIFACT_MANIFEST.md`의 "미확보" 항목에 옮겨 기록하면 보존 증거가 완성된다.

## 4. 검증·재현 명령

T4-2 최종 검증은 다음 명령으로 재현한다.

```bash
cd /home/soulm && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /tmp/t4_final_verify.py \
  --run-dir /home/soulm/SWIFT/examples/Planetary/DemoImpactRun4 \
  --tag r99_box4 \
  --yaml-sha 115534657cae2218d33af79615449efd5e978ff52ffc01058cc6717b45146c70 \
  --combined-sha a2b87984b175c2ed38d7c94a1da092f3af6f21e275580c44604256dd2f9cda02 \
  --json-out /tmp/t4b_final_verify.json
```

## 5. 금지 사항

- `DemoImpactRun4` 파일 삭제·덮어쓰기·이름 변경
- `DemoImpactRun3` 또는 T10 원본 수정
- T4-3 실행 시 T4-2 RUN_DIR 재사용
- 로그·Restart·스냅샷을 분석 편의를 위해 삭제하거나 재생성

## 6. 2026-12-12 T12/T24 기준선 갱신

이 절은 2절의 “미확보” 표기를 삭제하지 않고, T12 **CLOSED (2026-12-12)** 종료 시점의 최신 증거를 추가한다. 2절은 2026-12-03 작성 시점의 상태이고, 아래가 2026-12-12 최종 판정이다.

### 6.1 기준선 확보 결과

| 범주 | 파일 수 | 기준선 상태 | 근거 |
|---|---:|---|---|
| combined HDF5 | 1 | **T24 MATCH** | 기존 T4B SHA + T24 |
| main YAML | 1 | **T24 MATCH** | 기존 T4B SHA + T24 |
| snapshot HDF5 | 25 | **T24 25/25 MATCH** | T24 `T24_20261203_230604_SHA256SUMS.txt` |
| snapshot XMF | 1 | **T24 MATCH** | T24 |
| restart | 2 | **T24 2/2 MATCH** | T24 |
| statistics.txt | 1 | **T24 MATCH** | T24 |
| used/unused parameters YAML | 2 | **T24 2/2 MATCH** | T24 |
| T7 MP4 | 2 | 기존 T7 기준선 | T7 문서 |
| **소계** | **35** | **35/43 기준선 확보** | |
| `swift_run.log` | 1 | **NO_BASELINE** | T24의 `run.log` 패턴에 걸리지 않음 |
| `t4b_build_report.json` | 1 | **NO_BASELINE** | 과거 SHA 없음 |
| `t4b_manifest.json` | 1 | **NO_BASELINE** | 과거 SHA 없음 |
| `t4b_validation.json` | 1 | **NO_BASELINE** | 과거 SHA 없음 |
| `t4b_yaml_manifest.json` | 1 | **NO_BASELINE** | 과거 SHA 없음 |
| `dependency_graph_0.csv` | 1 | **NO_BASELINE** | T12 current only |
| `task_level_0.txt` | 1 | **NO_BASELINE** | T12 current only |
| `timesteps.txt` | 1 | **NO_BASELINE** | T12 current only |
| **no-baseline 소계** | **8** | | |
| **T4-2 전체** | **43** | **CONDITIONAL** | 43/43 존재, 35/43 기준선, mismatch 0 |

### 6.2 T24 입력 증거

| 항목 | 값 |
|---|---|
| 파일 | `T24_20261203_230604_SHA256SUMS.txt` |
| 크기 | 3,347 B |
| SHA-256 | `7fa3542099a8403763090d508fb9221cda70dd09f45f56dd5c81828b43e1b559` |
| T24 항목 | 33 |
| T12 현재 SHA와 MATCH | **33/33** |
| MISMATCH / MISSING | **0 / 0** |
| T24 생성 시각 | 2026-12-03 23:06:04 KST |

T24는 T4-2 실행 종료 후 약 24시간 뒤에 생성된 기준선이다. 최초 실행 시점의 SHA가 아니므로, T24 값을 “2026-12-02 실행 당시와 동일했다”는 증거로 소급 해석하지 않는다.

### 6.3 T4-2 43개 구성

T4-2 43개는 **38 core + 5 SWIFT runtime extras**다. 2026-12-03에 가정했던 conditional 4개(`t4b_final_verify.json`, `logs/build.log`, `logs/preflight.log`, `T4B_SHA256_MANIFEST.txt`)는 실제로 존재하지 않는다.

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

### 6.4 최종 판정

**T4-2 Historical integrity: CONDITIONAL.** 43/43 파일 존재, 35/43 과거 SHA 기준선, 8/43 no-baseline, 0 mismatch. 기준선이 없는 8개를 PASS로 승격하지 않는다.

**T4-2 Scientific verdict: CONDITIONAL PASS 유지.** bound loss 0.07756%, energy residual -0.0483%, final mass 99.29%, unbound fraction 89.051%로 90% 기준에 0.949%p 미달한다. 90% 기준은 완화하지 않는다.

### 6.5 T4-1 참고

T4-1 현재 41개는 원본 7개 + 2026-12-03 재실행 덮어쓰기 34개다. T4-1 원본 복구는 **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**로 종료됐으며, 현재 Run3는 T4-1 원본을 대체하지 않는다. 파일별 분류는 `T4-1_41_classification.csv`에 있다.

### 6.6 증거 파일

- `GPT/evidence/T12_2026-12-12/T24_20261203_230604_SHA256SUMS.txt`
- `GPT/evidence/T12_2026-12-12/T24_vs_T12_comparison.csv`
- `GPT/evidence/T12_2026-12-12/T4-2_43_evidence_levels.csv`
- `GPT/evidence/T12_2026-12-12/T4-1_41_classification.csv`
- `GPT/docs/T12_CLOSURE.md`
- `GPT/docs/T12_CLOSURE_REPORT.md`

검증:

```bash
cd GPT/evidence/T12_2026-12-12
sha256sum -c SHA256SUMS
sha256sum -c T12_T8_RESUME_SHA256SUMS.txt
```
