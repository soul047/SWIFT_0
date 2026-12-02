# T4 YAML 확정 전 읽기 전용 사전점검

- 작성: Manus
- 작성일: 2026-12-02
- 상태: **두 번째 실행이 모드 플래그 누락으로 실패(E-059). 플래그 반영판 재생성 대기(SHA `cea49271...`)**
- 범위: T4 YAML 초안을 메모리에서만 `r99`로 치환해 공식 Demo YAML·실제 결합 HDF5·EOS·바이너리·SWIFT 소스와 대조한다.
- 금지 준수: YAML 파일 생성·수정 없음, 결합 HDF5 수정 없음, `swift` 실행 없음, T4 완료 처리 없음.

## 1. 목적

T4 YAML을 실제 실행용 파일로 확정하기 전에 다음 네 가지를 한 번에 확인한다.

1. 초안의 `InitialConditions.file_name`이 실제 결합 HDF5 `t4_combined_r99.hdf5`와 일치하는가.
2. 초안의 Units 5종이 HDF5 `Units`와 일치하고, YAML에 없는 `U_t`가 `U_L / UnitVelocity`로 올바르게 유도되는가.
3. EOS 두 테이블이 `DemoImpactRun3/../EoSTables/`에서 실제로 읽히고 T3 검증 SHA-256과 같은가.
4. `swift` 바이너리·`config.h`가 impact용이며, 잔여 WARN이던 `periodic`, `Flag_Entropy_ICs=0`, `ProgenitorParticleIDs` 중복이 실제 SWIFT 소스에서 문제가 되지 않는가.

이 단계는 **YAML 확정 자체가 아니다.** 검사 결과가 PASS여도 YAML 파일을 만들려면 사용자 승인이 필요하다.

## 2. 입력과 제안 값

| 항목 | 값 |
|---|---|
| RUN_ID | `r99` |
| YAML 초안 | `GPT/docs/T4_YAML_DRAFT.yml.txt` (2321 B, SHA-256 `1a7d006dbfbddce75905c706e82c2eac41068d4a8d5ca46fb7492866e27902d5`) |
| 실제 결합 HDF5 | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_combined_r99.hdf5` |
| 공식 비교 YAML | `/home/soulm/SWIFT/examples/Planetary/DemoImpact/demo_impact_n50.yml` |
| 제안 최종 YAML 경로 | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_impact_r99.yml` |
| EOS 기준 디렉터리 | `DemoImpactRun3/../EoSTables/` |
| 바이너리 | `/home/soulm/SWIFT/swift` |
| 빌드 설정 | `/home/soulm/SWIFT/config.h` |

제안 최종 YAML 경로는 **아직 존재하지 않아야 한다.** 존재하면 검사기는 FAIL로 중단한다.

## 3. 검사 항목

| 영역 | 검사 내용 | 판정 |
|---|---|---|
| YAML 구문 | 중복 키, 파싱 오류, 공식 YAML과 키 집합 비교 | 오류·중복·필수 누락은 FAIL, 파생 키 누락은 INFO |
| YAML 차이 | 공식 Demo와 다른 값 분류 | 물리 키 변경은 FAIL, 제안 값은 WARN |
| IC 경로 | `InitialConditions.file_name` == 실제 HDF5 파일명 | FAIL |
| periodic | `InitialConditions.periodic: 0` | FAIL |
| Units | U_M/U_L/U_I/U_T를 HDF5와 비교, `U_t=U_L/U_Velocity` 유도 | FAIL |
| HDF5 | 크기·SHA-256·N·총질량·`NumPart_Total`·필수 7필드 | FAIL |
| HDF5 Header | `Flag_Entropy_ICs=0`, BoxSize 63.71, 좌표 범위 | FAIL |
| ID | ParticleID 전역 중복 0, MaterialID 400/402 | FAIL |
| Progenitor | 전역 중복 개수 보고 | WARN (설계상 허용) |
| RuntimePars | 그룹 존재 여부 보고 | INFO |
| EOS | 두 파일 존재·크기·T3 SHA-256 일치 | FAIL |
| 바이너리 | 실행 권한, `EOS_PLANETARY=1`, `PLANETARY_FIXED_ENTROPY` 미정의 | FAIL |
| SWIFT 소스 | periodic YAML 사용, InternalEnergy 필수, entropy 변환, Progenitor 출력 전용 | PASS/WARN |
| 출력 안전 | `snapshots/` 비어 있음, `statistics.txt`·`restart/`·제안 YAML 없음 | FAIL |
| 쓰기 여부 | YAML을 쓰지 않음, `swift`를 실행하지 않음 | INFO/JSON |

## 4. SWIFT 소스에서 확인한 잔여 WARN의 의미

### 4.1 `RuntimePars/PeriodicBoundariesOn` 없음

`swift.c` 1106–1107행은 다음처럼 YAML에서 직접 읽는다.

```c
const int periodic =
    parser_get_param_int(params, "InitialConditions:periodic");
```

따라서 HDF5에 `RuntimePars/PeriodicBoundariesOn`이 없어도 YAML에 `periodic: 0`이 있으면 비주기 충돌로 설정된다. HDF5 `RuntimePars` 부재는 FAIL이 아니다.

### 4.2 `Flag_Entropy_ICs=0`과 `Entropies` 공존

`src/hydro/Planetary/hydro_io.h`는 `PLANETARY_FIXED_ENTROPY`가 정의되지 않은 impact 빌드에서 입력 필드 9개를 읽고, `Entropies`는 `#ifdef PLANETARY_FIXED_ENTROPY` 블록에서만 필수로 읽는다. 따라서 결합 HDF5의 `Entropies`는 이 빌드에서 읽히지 않는다.

`src/engine.c` 2372행은 `Flag_Entropy_ICs=0`일 때 `space_convert_quantities()`로 `InternalEnergy`에서 entropy를 계산한다. 실제 결합 HDF5는 `Flag_Entropy_ICs=0`이고 `InternalEnergy`가 있으므로 이 경로가 맞다. 만약 `Flag_Entropy_ICs=1`이면 `Entropies`를 읽지 않는 빌드에서 변환까지 건너뛰므로 위험하다. 그래서 검사기는 `Flag_Entropy_ICs=0`을 FAIL 기준으로 둔다.

### 4.3 `ProgenitorParticleIDs` 전역 중복 17,196개

`src/particle_splitting.h`의 `ProgenitorParticleIDs`는 `io_make_output_field`로만 정의되고, `io_make_input_field`로 읽히지 않는다. 즉 SWIFT가 초기조건에서 이 값의 전역 고유성을 요구하지 않는다. 원본 target ID를 보존한 설계는 유지하되, 검사기는 중복 개수를 WARN으로 계속 보고한다.

### 4.4 `SPH.delta_neighbours` — 실제 WSL에서 발견된 파생 키

실제 WSL 공식 YAML `/home/soulm/SWIFT/examples/Planetary/DemoImpact/demo_impact_n50.yml`은 스칼라 키가 33개이며, 저장소의 같은 파일(32개)에 없는 `SPH.delta_neighbours`를 포함한다.

그러나 `src/hydro_properties.c`는 이 값을 YAML에서 읽지 않는다. `SPH:resolution_eta`와 `SPH:h_tolerance`에서 `target_neighbours`와 `delta_neighbours`를 파생 계산한다. 따라서 T4 초안에 이 키가 없는 것은 결함이 아니다. 검사기는 이 키를 `YAML derived keys` INFO로 분리하고, 필수 키 누락 FAIL에서 제외한다.

## 5. 가짜 데이터 회귀 테스트

실제 T4 HDF5가 아닌 **합성 HDF5**로 검사기 로직만 시험했다. 합성 파일은 N=118,327, 총질량 6.07707 code, BoxSize 63.71, Units 1e8/1e27/1 s, MaterialID 400:82,843/402:35,484, ParticleID 0..118,326, `ProgenitorParticleIDs` 17,196개 중복을 갖도록 만들었다. EOS는 샌드박스의 실제 T3 테이블 복사본을 심볼릭 링크했다. 이 값들은 **검사기 시험이며 실제 T4 WSL 결과가 아니다.**

정상 회귀:

```text
PASS=62 FAIL=0 WARN=5 INFO=7
STATUS=PASS
proposed_yaml=/tmp/t4_yaml_test/DemoImpactRun3/t4_impact_r99.yml (written=False)
EXIT=0
```

WARN 5건은 승인 전 제안 값 4건(`time_end=86400`, snapshot 3600 s, statistics 600 s, restart 1/1 h/onexit)과 `ProgenitorParticleIDs` 중복 17,196개다. 합성 질량은 float32 반올림 때문에 초기 실행에서 WARN이었고, 허용오차를 1e-6으로 조정한 뒤 PASS로 바뀌었다. 실제 결합 HDF5는 별도 검증에서 총질량이 이미 확인됐다.

부정 회귀:

- `file_name`을 `wrong_combined.hdf5`로 변경
- `snapshots/dummy.hdf5` 생성
- `statistics.txt` 생성
- 제안 YAML 경로 생성

결과:

```text
FAIL | IC file_name ↔ combined filename
FAIL | snapshots dir empty
FAIL | statistics.txt absent
FAIL | proposed YAML absent
PASS=58 FAIL=4 WARN=5 INFO=7
STATUS=FAIL
EXIT=1
```

검사기는 실패를 정상적으로 검출했고, YAML 파일을 만들지 않았다.

### 5.1 실제 WSL 1차 실행 결과와 오탐 수정

사용자가 2026-12-02 15:30에 실제 WSL에서 실행한 1차 결과는 다음과 같다.

```text
PASS=61 FAIL=1 WARN=5 INFO=6
STATUS=FAIL
FAIL | YAML missing keys | SPH.delta_neighbours
```

나머지 항목은 모두 PASS였다. 결합 HDF5 SHA-256 `af570f...`, N=118,327, 총질량 6.07707027991637, `Flag_Entropy_ICs=0`, EOS 두 파일 SHA-256, `swift` 1,712,160 B, `config.h` impact 설정, 제안 YAML 부재가 실제 WSL에서 확인됐다.

FAIL 원인은 검사기가 공식 WSL YAML의 파생 키 `SPH.delta_neighbours`를 필수 키로 오인한 것이다. 4.4절 근거에 따라 검사기를 수정했고, 같은 조건의 합성 회귀에서 `PASS=62 FAIL=0 WARN=5 INFO=7, STATUS=PASS`를 확인했다.

### 5.2 실제 WSL 2차 실행 결과 — PASS

사용자가 2026-12-02 15:42에 수정 검사기로 다시 실행했다.

```text
/tmp/t4_yaml_draft.txt: OK
/tmp/t4_yaml_preflight.py: OK
PASS | YAML missing keys | 없음
INFO | YAML derived keys | SPH.delta_neighbours ...
PASS | IC file_name ↔ combined filename | t4_combined_r99.hdf5
PASS | combined SHA-256 | af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28
PASS | proposed YAML absent | 아직 없음: .../t4_impact_r99.yml
==== SUMMARY ====
PASS=62 FAIL=0 WARN=5 INFO=7
STATUS=PASS
proposed_yaml=/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_impact_r99.yml (written=False)
```

종료 코드 0. 실제 결합 HDF5·EOS·바이너리·config·SWIFT 소스 검사가 모두 통과했고, YAML 파일은 생성되지 않았다. `swift`도 실행하지 않았다.

## 6. 정상 회귀에서 확인된 주요 값

| 항목 | 결과 |
|---|---|
| `<RUN_ID>` 치환 | 5개, 메모리에서만 `r99` |
| 공식 YAML 키 | WSL 33개(저장소 사본 32개), 차이는 파생 키 `SPH.delta_neighbours` |
| 초안 키 | 34개 (`Restarts.delta_hours`, `Restarts.onexit` 추가) |
| 누락 키 | 필수 없음. `SPH.delta_neighbours`는 SWIFT 파생 계산이므로 INFO |
| IC 파일명 | `t4_combined_r99.hdf5` 일치 |
| periodic | 0 |
| Units | U_M=1e27, U_L=1e8, U_I=1, U_T=1 |
| U_t 유도 | `U_L/UnitVelocity=1` == HDF5 `U_t` |
| UnitVelocity | `U_L/U_t=1e8` |
| HDF5 N | 118,327 |
| Header NumPart_Total | `[118327,0,0,0,0,0]` |
| Flag_Entropy_ICs | 0 |
| 필수 필드 7종 | 모두 존재 |
| ParticleID | 118,327 unique, 중복 0 |
| MaterialID | 400:82,843 / 402:35,484 |
| Progenitor 중복 | 17,196 (WARN) |
| EOS forsterite | 39,067,522 B, SHA `81ca291e…` 일치 |
| EOS Fe85Si15 | 41,487,447 B, SHA `db28af22…` 일치 |
| config | `EOS_PLANETARY=1`, `PLANETARY_FIXED_ENTROPY` 미정의 |
| 출력 경로 | snapshots/statistics/restart/제안 YAML 모두 없음 |

## 7. 실제 WSL 실행 명령

검사기 정본:

- 경로: `GPT/scripts/t4_yaml_preflight.py`
- 커밋: `6e021c6f6faf941468d9222a9f896353b6012ef3`
- SHA-256: `0debee1a041b2f6ebac9bac9f50f1345f1a07383130ce24c9a07ccc0bdd17a9a`

```bash
cd /home/soulm && \
curl -fsSL -o /tmp/t4_yaml_draft.txt \
  https://raw.githubusercontent.com/soul047/SWIFT_0/6e021c6f6faf941468d9222a9f896353b6012ef3/GPT/docs/T4_YAML_DRAFT.yml.txt && \
echo "1a7d006dbfbddce75905c706e82c2eac41068d4a8d5ca46fb7492866e27902d5  /tmp/t4_yaml_draft.txt" | sha256sum -c - && \
curl -fsSL -o /tmp/t4_yaml_preflight.py \
  https://raw.githubusercontent.com/soul047/SWIFT_0/6e021c6f6faf941468d9222a9f896353b6012ef3/GPT/scripts/t4_yaml_preflight.py && \
echo "0debee1a041b2f6ebac9bac9f50f1345f1a07383130ce24c9a07ccc0bdd17a9a  /tmp/t4_yaml_preflight.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /tmp/t4_yaml_preflight.py \
  --official-yaml /home/soulm/SWIFT/examples/Planetary/DemoImpact/demo_impact_n50.yml \
  --draft /tmp/t4_yaml_draft.txt \
  --combined /home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_combined_r99.hdf5 \
  --run-dir /home/soulm/SWIFT/examples/Planetary/DemoImpactRun3 \
  --run-id r99 \
  --proposed-yaml /home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_impact_r99.yml \
  --swift /home/soulm/SWIFT/swift \
  --config /home/soulm/SWIFT/config.h \
  --source-dir /home/soulm/SWIFT \
  --json-out /tmp/t4_yaml_preflight.json
```

## 8. 성공 판정 기준

다음을 모두 만족해야 PASS다.

1. 두 SHA-256 검증이 `OK`.
2. 스크립트 종료 코드 0.
3. 요약이 `PASS=62`, `FAIL=0`, `WARN=5`, `INFO=7`, `STATUS=PASS` (환경 차이로 ±1 가능).
4. `IC file_name ↔ combined filename` PASS.
5. `combined SHA-256` PASS.
6. `Units UnitMass_in_cgs`, `UnitLength_in_cgs`, `UnitTime consistency` PASS.
7. `Flag_Entropy_ICs=0` PASS.
8. `EOS` 두 파일 SHA-256 PASS.
9. `proposed YAML absent` PASS, `written=False`.
10. 실행 후 `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_impact_r99.yml`가 없어야 한다.
11. 실행 전후 결합 HDF5 SHA-256이 동일해야 한다.

예상 WARN은 다음 5건이다.

- `TimeIntegration.time_end`: 86400 제안
- `Snapshots.delta_time`: 3600 제안
- `Statistics.delta_time`: 600 제안
- `Restarts.enable`: 1 제안
- `ProgenitorParticleIDs` 중복 17,196개

예상 INFO는 `SPH.delta_neighbours` 파생 키, 공식 YAML 대비 `file_name`·`Snapshots.basename` 변경, HDF5 `Entropies` 존재, `RuntimePars` 없음, EOS 헤더 등이다. 실제 개수는 실행 환경에 따라 달라질 수 있다.

## 9. 실패 시 대응

| FAIL | 의미 | 조치 |
|---|---|---|
| `combined SHA-256` | 결합 HDF5가 생성 후 변경됨 | 즉시 중단. STEP 3 산출물과 SHA를 재확인하고 덮어쓰지 않는다 |
| `IC file_name` | YAML 초안과 실제 파일명 불일치 | YAML을 만들지 말고 불일치 원인을 보고한다 |
| `Units` | YAML/HDF5 단위 불일치 | YAML을 만들지 말고 단위 정의를 재검토한다 |
| `Flag_Entropy_ICs` | 0이 아님 | impact 빌드에서 entropy 초기화 위험. 실행 금지 |
| `EOS` | 경로·SHA 불일치 | T3 EOS 디렉터리와 상대경로를 재확인한다 |
| `snapshots dir empty` / `statistics.txt absent` / `proposed YAML absent` | 기존 출력과 충돌 | 덮어쓰지 말고 새 RUN_DIR 또는 새 RUN_ID를 승인받는다 |
| `config PLANETARY_FIXED_ENTROPY` | impact 빌드에 settling 옵션 | 바이너리 재빌드 없이 실행하지 말고 보고한다 |

## 10. 다음 승인 사항

2026-12-02 15:45 사용자 승인으로 다음 두 가지가 확정됐다.

1. `t4_impact_r99.yml` 실제 파일 생성.
2. `time_end=86400`, snapshot 3600 s, statistics 600 s, restart 1 h/onexit 값의 공식 채택.

남은 별도 승인은 다음과 같다.

1. `/home/soulm/SWIFT/swift --hydro --self-gravity --threads=8 t4_impact_r99.yml` 실행.
2. T4 완료 처리 및 T5 이후 착수.

특히 YAML 생성 단계에서도 `swift`는 실행하지 않는다. T4는 **CONDITIONAL PASS**를 유지한다.

## 11. YAML 실제 생성 명령 (승인 후, swift 미실행)

생성 스크립트 정본:
- 경로: `GPT/scripts/t4_write_yaml.sh`
- 커밋: `7c17711859858a21f21fe83666b20355851c99c0`
- SHA-256: `c9685cba7a913ceb8efa16e25f339a234fe4fc2088a080ed5cf45354fef6ed64`

스크립트는 초안을 고정 커밋 `66ba7cb649489514d0ba209e6f12ad4f34295f98`에서 받아 SHA-256으로 검증하고, 다음 변환만 적용해 `t4_impact_r99.yml`을 만든다.

1. 초안 머리말(`DRAFT ONLY`)을 승인 사실·입력 SHA·실행 명령 머리말로 교체.
2. `<RUN_ID>` 5곳을 `r99`로 치환.
3. `# PROPOSAL` 주석 제거, 줄 끝 공백 제거.
4. 키 이름과 값은 초안 그대로.

```bash
cd /home/soulm && \
curl -fsSL -o /tmp/t4_write_yaml.sh \
  https://raw.githubusercontent.com/soul047/SWIFT_0/7c17711859858a21f21fe83666b20355851c99c0/GPT/scripts/t4_write_yaml.sh && \
echo "c9685cba7a913ceb8efa16e25f339a234fe4fc2088a080ed5cf45354fef6ed64  /tmp/t4_write_yaml.sh" | sha256sum -c - && \
bash /tmp/t4_write_yaml.sh
```

성공 판정 기준:
1. `/tmp/t4_write_yaml.sh: OK`.
2. `STATUS=PASS`, `PASS=41 FAIL=0`, 종료 코드 0.
3. `final YAML SHA-256 | 5f8a8d4edd2a2d9d51ddccf0d0878c4029cefcff1fd2b918bc151424b74b9581`.
4. `combined SHA-256 unchanged | af570fdf...`.
5. `size_bytes=2202`, `leaf key count | 34`, `<RUN_ID>`·`PROPOSAL` 잔존 0.
6. `swift_not_run=True`, `yaml_written=True`.

실패 시 대응:

| FAIL | 의미 | 조치 |
|---|---|---|
| `이미 존재하므로 덮어쓰지 않는다` | YAML이 이미 있음 | 덮어쓰지 않는다. 기존 파일 SHA를 보고하고 지시를 기다린다 |
| `결합 HDF5 SHA-256 불일치` | 입력이 생성 후 변경됨 | 중단. 결합 HDF5를 재검증한다 |
| `초안 SHA-256 불일치` | 고정 커밋 초안이 다름 | 중단하고 보고한다. 우회하지 않는다 |
| `최종 YAML SHA-256 불일치` | 변환 결과가 승인본과 다름 | 파일을 지우지 말고 내용을 보고한다 |
| `EOS ... 없음` | 상대경로 불일치 | RUN_DIR 구조를 재확인한다 |

### 11.1 실제 WSL 생성 결과 — PASS (2026-12-02 15:51)

사용자가 11절 명령을 실행했다. 결과는 **PASS=41 FAIL=0, STATUS=PASS, exit 0**이었다.

```text
/tmp/t4_write_yaml.sh: OK
PASS | proposed YAML absent
PASS | combined SHA-256 before | af570fdf...
PASS | draft SHA-256 | 1a7d006d...
PASS | YAML written
PASS | leaf key count | 34
PASS | final YAML SHA-256 | 5f8a8d4edd2a2d9d51ddccf0d0878c4029cefcff1fd2b918bc151424b74b9581
PASS | combined SHA-256 unchanged | af570fdf...
size_bytes=2202
STATUS=PASS
yaml_written=True
swift_not_run=True
```

생성 파일: `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_impact_r99.yml`, 2,202 B, SHA-256 `5f8a8d4e...`. 결합 HDF5는 변경되지 않았다. `swift`는 실행하지 않았다.

### 11.2 YAML 머리말 명령 오류와 재생성 (E-057)

15:56 첫 SWIFT 실행은 `Error: no parameter file was supplied.`로 종료됐다. SWIFT 2026.04에서 `-f`는 `--cpu-frequency`이고 파라미터 파일은 위치 인자다. 초안 12행의 `-f t4_impact_<RUN_ID>.yml` 명령이 잘못이었고, 최종 YAML 머리말에 그대로 복사됐다.

- 초안 `GPT/docs/T4_YAML_DRAFT.yml.txt`는 이력으로 보존한다(SHA를 바꾸지 않는다). 대신 최종 YAML 머리말만 수정한다.
- 수정판 기대값: 2,199 B, SHA-256 `ea9efff17a08caef4ae30b75b0703f4a87a6eddfe9bd050472bfb5eb221f9326`.
- 기존 YAML(`5f8a8d4e...`)과 실패 로그는 삭제하지 않고 `t4_impact_r99.header_fix.bak_20261202`, `swift_run_failed_20261202_155616.log`로 보존한다.
### 11.3 수정판 재생성 결과 — PASS (2026-12-02 16:02)

```text
PASS | final YAML SHA-256 | ea9efff17a08caef4ae30b75b0703f4a87a6eddfe9bd050472bfb5eb221f9326
PASS | combined SHA-256 unchanged | af570fdf...
size_bytes=2199
PASS=41 FAIL=0
STATUS=PASS
```

디렉터리 보존 상태: `t4_impact_r99.yml`(2,199 B, 새 파일), `t4_impact_r99.header_fix.bak_20261202`(2,202 B, 기존판), `swift_run_failed_20261202_155616.log`(8,007 B), `t4_combined_r99.hdf5`(5,586,659 B). 삭제된 파일은 없다.

### 11.4 실행 모드 플래그 반영 (E-059)

16:03 실행은 `Error: At least one of --hydro, --external-gravity or --self-gravity must be chosen.`으로 종료됐다. T10에서 성공한 `--hydro --self-gravity --threads=8`을 붙인다. 머리말이 바뀌므로 기대 YAML은 2,229 B, SHA-256 `cea49271295e7c195daa0c41836e7324a4266dd69bf72042976c12007ef6e7a2`이다. 기존 YAML(`ea9efff1...`)과 실패 로그는 이름을 바꿔 보존한다.
