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
