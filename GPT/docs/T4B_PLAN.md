# T4-2 실행 계획 — BoxSize 4배 확대

작성: Manus, 2026-12-02
상태: 준비 완료, 읽기 전용 사전검증 대기. 실제 결합 HDF5 생성·SWIFT 실행은 아직 하지 않았다.

## 1. 목적

T4-1(`DemoImpactRun3`)에서 63,710 km 박스가 24시간 진화에 비해 작아, 제거된 질량 0.09708376 code(1.5975%) 중 56.9%(전체의 0.9091%)가 탈출속도 미만의 결합 물질이었다. T4-2는 BoxSize를 254,840 km(254.84 code)로 4배 확대해 이 인공적 결합 질량 손실을 줄이는 것이 목적이다.

T4-2는 T4-1의 재실행이 아니라 **별도 실험**이다. T4-1 산출물은 수정하지 않는다.

## 2. 고정 조건

| 항목 | 값 | 변경 여부 |
|---|---|---|
| 반경 기준 | R99 | 유지 |
| 충돌각 B | 45° | 유지 |
| 접촉속도 | 1.0 v_esc | 유지 |
| 접촉까지 시간 | 3,600 s | 유지 |
| EOS | ANEOS forsterite S19 / Fe85Si15 S20 | 유지 |
| 입자 데이터 | T10 최종 settling 스냅샷 2개 | 유지 |
| 중력·유체 설정 | T4-1 YAML과 동일 | 유지 |
| BoxSize | **254.84 code = 254,840 km** | **변경 (4배)** |
| time_end | 86,400 s | 유지 |
| snapshot / statistics | 3,600 s / 600 s | 유지 |
| Restarts | 1 h, onexit | 유지 |

BoxSize 외의 물리조건은 바꾸지 않는다.

## 3. BoxSize 확대 방식

T4-1 결합 HDF5의 Header만 고치지 않는다. 원본 T10 입력에서 빌더를 다시 실행해 다음을 수행한다.

1. `--box-size-code 254.84`를 빌더에 전달한다.
2. 빌더는 `box = max(입자 범위, 입력 Header BoxSize, 254.84)`를 계산한다. T4-1에서는 입력 Header BoxSize 63.71이 지배했지만, T4-2에서는 254.84가 지배한다.
3. `shift = box/2`로 좌표를 이동해 질량중심(COM)을 새 박스 중심에 둔다. T4-1의 상대 배치·상대속도는 그대로 유지된다.
4. 빌더가 COM 중심, 운동량 0, 모든 입자 `[0, box]` 포함, 입자 수·질량·MaterialID 보존을 다시 검사한다.
5. 출력 Header의 `BoxSize`는 254.84로 기록된다.

이 방식은 물리적 초기조건을 바꾸지 않고 계산 영역만 키우는 순수 평행이동이다.

## 4. 산출물·경로

| 항목 | 경로 |
|---|---|
| 새 RUN_DIR | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4` |
| 결합 HDF5 | `DemoImpactRun4/t4_combined_r99_box4.hdf5` |
| YAML | `DemoImpactRun4/t4_impact_r99_box4.yml` |
| snapshots | `DemoImpactRun4/snapshots/t4_impact_r99_box4_*.hdf5` |
| restart | `DemoImpactRun4/restart/swift_000000.rst` |
| statistics | `DemoImpactRun4/statistics.txt` |
| 로그 | `DemoImpactRun4/swift_run.log` |
| 매니페스트 | `DemoImpactRun4/t4b_manifest.json` |

`DemoImpactRun4`가 이미 존재하면 덮어쓰지 않고 중단한다.

## 5. 실행 순서

1. **사전검증(읽기 전용)**: `t4b_preflight.sh`가 T4-1·T10 SHA를 확인하고, 빌더 DRY-RUN과 독립 감사를 수행한다. 결합 HDF5는 만들지 않고 `swift`도 실행하지 않는다.
2. **결합 HDF5 생성**: 사전검증 PASS 후 `--write --accept-unconfirmed --box-size-code 254.84`로 새 파일을 만든다. 기존 파일이 있으면 중단한다.
3. **생성 검증**: 입자 수 118,327, 질량 6.077070, MaterialID 400/402, BoxSize 254.84, COM 127.42, 전체 입자 포함, 전역 ParticleID 중복 0을 확인한다.
4. **YAML 생성**: T4-1과 같은 초안에서 `RUN_ID=r99_box4`로 생성한다. `InitialConditions.file_name: t4_combined_r99_box4.hdf5`, `Snapshots.basename: t4_impact_r99_box4`. 34개 리프 키와 EOS 경로를 재검증한다.
5. **SWIFT 실행**: `swift --hydro --self-gravity --threads=8 t4_impact_r99_box4.yml`. T4-1과 같은 포그라운드 방식.
6. **최종 검증**: T4-1 검증 스크립트를 T4-2 경로·basename에 맞춰 실행하고, 아래 항목을 T4-1과 비교한다.

## 6. 검증 항목

- 초기·최종 입자 수와 질량
- 경계 이탈 입자 수와 질량
- 이탈 입자의 bound/unbound 분류
- 인공적인 bound mass 손실 비율
- 에너지 수지(ΔE_tot, 제거 에너지, 잔차)
- 운동량 수지(제거 운동량, 최종 잔존 운동량)
- 최종 잔존 천체 질량
- T4-1과 T4-2의 차이(제거 질량, 결합 손실, 잔존 질량, 에너지)

**잠정 목표**: 인공적 bound mass 손실 0.2% 이하. 이 값은 아직 공식 승인된 합격 기준이 아니며, 결과와 함께 별도 보고한다. 4배 확대가 실제로 손실을 얼마나 줄이는지는 아직 검증되지 않았으므로 사전 예상치를 결과처럼 기록하지 않는다.

## 7. 예상 비용

| 단계 | 예상 |
|---|---:|
| 읽기 전용 사전검증 | 약 1–2분 |
| 결합 HDF5 생성·검증 | 약 1–2분 |
| SWIFT 실행 | 약 2.5–3.0시간 (T4-1 2시간 32분, 입자 수 동일, 큰 박스로 트리 비용 약간 증가 가능) |
| 최종 검증 | 약 2–5분 |

## 8. 위험과 한계

- BoxSize 4배는 빈 공간이 늘어 중력 트리 깊이/비용이 약간 증가할 수 있다. 정확한 비용은 실행 전에 확정할 수 없다.
- 결합 손실이 0.2% 이하로 줄지 않을 수 있다. 그 경우 T4-2 결과를 그대로 기록하고, 추가 확대 여부는 별도 판단한다.
- bound/unbound 분류는 T4-1과 같은 방법(점질량 탈출속도 + 위치 에너지)을 사용한다. 분류 방법 자체를 바꾸지 않는다.
- T4-1과 T4-2는 같은 IC·같은 물리조건이지만 계산 영역이 다르므로, 최종 결과의 차이는 박스 효과와 수치적 카오스가 섞일 수 있다. 차이를 박스 효과만으로 단정하지 않는다.

## 9. 금지 사항

- T4-1 `DemoImpactRun3` 산출물 덮어쓰기·수정
- T10 원본 수정
- `swift` 재빌드
- EOS·바이너리 수정
- T5 이후 티켓 착수
- 검증 전 T4 완료 처리
- 사전검증 전 `--write` 또는 SWIFT 실행

## 10. 매니페스트 템플릿

```json
{
  "run_id": "T4B-r99-box4",
  "run_dir": "/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4",
  "box_size_code": 254.84,
  "box_size_km": 254840,
  "t41_reference": {
    "run_dir": "/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3",
    "combined_sha256": "af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28",
    "yaml_sha256": "cea49271295e7c195daa0c41836e7324a4266dd69bf72042976c12007ef6e7a2"
  },
  "inputs": {
    "target": {"path": "...", "sha256": "..."},
    "impactor": {"path": "...", "sha256": "..."}
  },
  "combined": {"path": "...", "size_bytes": null, "sha256": null},
  "yaml": {"path": "...", "sha256": null},
  "binary": {"path": "/home/soulm/SWIFT/swift", "sha256": "0b6c02127ae3bd52d7e129c6b0d3e290565fcff574ba08fae9d61d404869e19d"},
  "eos": {"forsterite": "...", "fe85si15": "..."},
  "execution": {"start": null, "end": null, "exit_code": null, "wall_seconds": null},
  "outputs": {"snapshots": null, "statistics_rows": null, "restart": null},
  "verification": {"json": null, "engineering": null, "scientific": null}
}
```
