# T4 충돌 초기조건 변환 설계 및 가짜 데이터 검증

- 작성: Manus (2026-12-02)
- 상태: **CONDITIONAL PASS** — T10 산출물 입력 적합성 확인, 변환 설계·초안·가짜 회귀 완료. 1차 실제 WSL DRY-RUN의 FAIL=1(속도 100배·초기 b 오판)을 분석해 수정했고, 수정본 실제 재실행은 PASS=38·FAIL=0·WARN=3이었다. **실제 결합 HDF5 생성과 SWIFT 충돌 계산은 하지 않았다.**
- 관련: T4_PREFLIGHT.md, T4_ACTUAL_DRYRUN.md, T4.md, T10_PLAN.md, E-046, E-048
- 산출물: `GPT/scripts/t4_build_combined_ic.py`, `GPT/scripts/t4_conversion_regress.sh`, `GPT/docs/T4_YAML_DRAFT.yml.txt`

## 1. 현재 판정과 WARN

사용자가 실제 WSL에서 T4 사전검증을 수행한 결과는 다음과 같다(사용자 보고 요약).

| 항목 | 값 |
|---|---:|
| PASS | 30 |
| FAIL | 0 |
| WARN | 9 |
| INFO | 55 |
| 판정 | CONDITIONAL PASS |

전체 WSL 로그 원문은 아직 저장소에 없다. 따라서 아래 WARN 분류는 사용자 요약과 T4_PREFLIGHT 설계 범위에 근거한 것이며, 원문 WARN 9건과 1:1 대조한 표가 아니다. 실제 로그가 제공되면 이 표를 갱신한다.

| WARN 범주 | 이번 설계의 처리 | 남는 판정 |
|---|---|---|
| `SmoothingLengths`/`InternalEnergies` 복수형 출력 필드 | 단수 입력 필드로 이름 변환, 값은 그대로 | 해소 |
| 두 천체 사이 ParticleID 17,196개 교집합 | target 보존, impactor 결정론적 재부여 | 해소 |
| `Densities` 등 추가 출력 필드 | `Density`로 변환, 나머지는 passthrough | 해소(추가 필드는 SWIFT가 무시) |
| T4 전용 YAML 없음 | `T4_YAML_DRAFT.yml.txt` 초안 작성 | 실제 실행 전 승인 필요 |
| B=45°, v_c=1 v_esc, t=3600 s, R99 | 설계상 가정으로만 표시, 스크립트 기본값 | **미확정, 승인 필요** |
| BoxSize/도메인 | 입자 범위와 입력 BoxSize로 계산, 좌표를 양수 영역으로 이동 | 설계 해소, 실제 값 확인 필요 |

## 2. 변환 파이프라인

```
T10 target snapshot (읽기 전용) ─┐
                                 ├─ 필드 정규화 → COM 기준 재정렬 → 충돌 배치
T10 impactor snapshot (읽기 전용)─┘        │
                                           ├─ ParticleID 전역 재부여
                                           ├─ Header/Units/BoxSize 통합
                                           └─ 새 HDF5 (원자적 쓰기, 덮어쓰기 금지)
```

1. 두 입력 파일의 SHA-256을 먼저 기록한다.
2. `/PartType0`의 모든 데이터셋을 읽고, 첫 차원이 입자 수와 같은지 검사한다.
3. 필수 필드와 단위·Header를 검증한다. 두 천체의 Units는 완전히 같아야 한다.
4. 각 천체의 질량가중 COM 위치·속도를 계산하고 입자 좌표·속도에서 뺀다. 내부 속도장(스핀 포함)은 보존된다.
5. WoMa `impact_pos_vel_b_v_c_t`로 target 정지 기준 impactor 위치·속도를 구한 뒤 COM 계로 변환한다.
6. 두 천체의 질량가중 COM이 박스 중심에 오고 총 운동량이 0이 되도록 배치한다.
7. target ID는 보존하고 impactor ID만 `max(target ID)+1`부터 순서대로 재부여한다.
8. 모든 물리 배열을 target → impactor 순서로 결합한다. 필드별 행 대응은 바뀌지 않는다.
9. Header를 target 기준으로 복사하고 입자 수·BoxSize·Time을 갱신한다.
10. 임시 파일에 쓴 뒤 `os.replace`로 새 경로에만 이동한다. 출력이 이미 있으면 중단한다.

## 3. HDF5 필드 변환

| T10 출력 이름 | T4 입력 이름 | 형식 | 처리 |
|---|---|---|---|
| `Coordinates` | `Coordinates` | float64 (N,3) | COM 재정렬 + 충돌 배치 + box/2 이동 |
| `Velocities` | `Velocities` | float32 (N,3) | COM 속도 제거 + 벌크 속도 추가 |
| `Masses` | `Masses` | float32 (N,) | 그대로 |
| `SmoothingLengths` | `SmoothingLength` | float32 (N,) | 이름만 변환 |
| `InternalEnergies` | `InternalEnergy` | float32 (N,) | 이름만 변환 |
| `ParticleIDs` | `ParticleIDs` | uint64 (N,) | target 보존, impactor 재부여 |
| `MaterialIDs` | `MaterialIDs` | int32 (N,) | 그대로 |
| `Entropies` | `Entropies` | float32 (N,) | 그대로(선택) |
| `Densities` | `Density` | float32 (N,) | 이름만 변환(선택) |
| `Pressures` | `Pressures` | 원래 형식 | passthrough, SWIFT IC 리더가 사용하지 않음 |
| `Potentials` | `Potentials` | 원래 형식 | passthrough |
| `ProgenitorParticleIDs` | `ProgenitorParticleIDs` | 원래 형식 | passthrough, **재부여하지 않음** |
| `SplitCounts`, `SplitTrees` | 같은 이름 | 원래 형식 | passthrough |

근거: `src/hydro/Planetary/hydro_io.h`의 입력 필드는 `Coordinates`, `Velocities`, `Masses`, `SmoothingLength`, `InternalEnergy`, `ParticleIDs`, `MaterialIDs`가 필수이고 `Density`가 선택이다. `PLANETARY_FIXED_ENTROPY`가 정의된 빌드에서만 `Entropies`가 필수다. 현재 충돌용 바이너리는 `EOS_PLANETARY=1`, `PLANETARY_FIXED_ENTROPY` 비활성으로 T3에서 확인했다.

추가 필드는 삭제하지 않는다. 이는 "원본 데이터 보존" 요구를 만족하지만, SWIFT가 무시하는 필드가 출력 파일에 남는다는 뜻이다. `ProgenitorParticleIDs`는 원래 impactor ID를 그대로 포함하므로 target ID와 값이 겹칠 수 있다. 이 필드는 입자 식별자가 아니라 provenance 메타데이터이며, SWIFT IC 리더가 읽지 않는다.

## 4. ParticleID 재부여

### 4.1 방식

```
target:   ID_t 그대로
impactor: ID_i_new = max(ID_t) + 1 + arange(N_i)
```

- target ID를 보존하므로 target의 기존 provenance와 후속 분석이 깨지지 않는다.
- impactor는 원래 ID 순서를 유지한 채 새 연속 범위를 받는다.
- 입자 수는 변하지 않는다.
- MaterialID와 모든 물리 배열은 같은 행 순서로 결합되므로 입자별 대응이 유지된다.
- 같은 입력 두 개를 다시 변환하면 같은 ID가 나온다(결정론적).
- `max(ID_t)+N_i`가 uint64 범위를 넘으면 중단한다.

### 4.2 검토한 대안

| 대안 | 문제 |
|---|---|
| impactor에 고정 offset 1,000,000 더하기 | target ID 범위가 커지면 충돌 가능, 데이터 의존적 |
| 두 천체 모두 0부터 재부여 | target provenance 훼손 |
| 해시 기반 ID | 충돌 가능성·비결정성·재현성 문제 |
| impactor ID를 그대로 두고 SWIFT가 처리 | 전역 고유성 위반, 입자 식별 오류 |

### 4.3 실제 기대값

T4 사전검증 보고 기준 target 101,131개, impactor 17,196개, 교집합 17,196개다. target 최대 ID를 M이라 하면 impactor 새 ID는 M+1 … M+17,196이다. 실제 M 값은 변환 dry-run에서 확인해야 하며, 임의로 가정하지 않는다.

## 5. Units, Header, BoxSize

### 5.1 Units

- 두 입력의 `/Units` 5개 속성(`U_L`, `U_M`, `U_t`, `U_I`, `U_T`)이 `rtol=1e-12`로 같아야 한다.
- 출력에는 target의 Units를 그대로 복사한다.
- **입자별 물리량(좌표·질량·내부에너지 등)의 단위 변환은 하지 않는다.** T10 두 산출물이 같은 코드 단위를 쓰므로 값은 그대로 결합한다.
- WoMa 배치 계산에서만 SI로 변환하고, 결과를 다시 코드 단위로 되돌린다. 이때 **속도는 `v_code = v_SI[m/s] * 100[cm/m] * U_t / U_L`**로 변환해야 한다. `100 cm/m`를 빠뜨리면 벌크 속도가 100배 작아진다(E-048).

### 5.2 Header

| 속성 | 처리 | 근거 |
|---|---|---|
| `NumPart_Total[0]` | target+impactor | SWIFT IC 리더가 읽음 |
| `NumPart_Total[1:]` | 0 | planetary 단일 gas type |
| `NumPart_Total_HighWord` | 0 | 입자 수가 2^32 미만 |
| `NumPart_ThisFile` | 존재 시 [N,0,…] | WoMa 형식 유지 |
| `BoxSize` | 계산값 3축 동일 | 0이면 안 됨 |
| `Time` | 0.0 | IC 시점. T10 최종 시간을 물려받지 않음 |
| `Flag_Entropy_ICs` | 두 입력이 같아야 하며 그 값 유지 | 1이면 Entropies 필수 |
| `MassTable` | target 값 유지, `[0]`은 0이어야 함 | explicit Masses와 충돌 방지 |
| `NumFilesPerSnapshot` | 1 | SWIFT는 단일 파일 IC만 허용 |
| `Dimension` | 3 | 3D |
| `/RuntimePars/PeriodicBoundariesOn` | 0이어야 함 | 충돌은 비주기 |

SWIFT 소스 근거: `src/serial_io.c:634-641`, `src/parallel_io.c:858-880`이 `Flag_Entropy_ICs`, `BoxSize`, `NumPart_Total`, `NumPart_Total_HighWord`를 읽는다. `NumFilesPerSnapshot`이 1이 아니면 중단한다. `/Units`가 없으면 내부 단위를 가정하지만(`src/common_io.c:727-765`), T4는 Units를 명시한다.

### 5.3 BoxSize

```
box_from_particles = 2 * (max|x_com| + 0.05 * R_max)
box = max(box_from_particles, target BoxSize, impactor BoxSize)
x_final = x_com + box/2
```

- `BoxSize`는 물리적 충돌 파라미터가 아니라 계산 도메인 경계다.
- T10 settling IC는 WoMa `boxsize=10 R_E`로 생성되어 좌표가 박스 중심에 있다. 충돌 배치는 두 천체를 COM 기준으로 다시 놓으므로 기존 박스보다 넓어질 수 있다.
- 최종 좌표가 `[0, box]` 안에 있는지 검사한다.
- WoMa `save_particle_data`가 `boxsize/2`를 더하는 것과 같은 관례를 쓴다. 다만 T4 스크립트는 WoMa 저장 함수를 쓰지 않고 직접 HDF5를 쓴다.
- BoxSize가 0인 입력도 계산값으로 대체한다. T10 산출물의 실제 BoxSize는 dry-run 보고서에서 확인한다.

## 6. 충돌 배치 설계

### 6.1 COM 기준 재정렬

각 천체 b에 대해

```
M_b = Σ m_i
x_com,b = Σ m_i x_i / M_b
v_com,b = Σ m_i v_i / M_b
x'_i = x_i - x_com,b + x_place,b
v'_i = v_i - v_com,b + v_place,b
```

내부 속도 `v_i - v_com,b`는 보존된다. 따라서 T10 settling에서 생긴 내부 운동·스핀은 죽지 않는다. 기존 `make_impact_init_cond.py`는 모든 입자 속도를 0으로 두고 벌크 속도만 주지만, T4는 정착된 상태를 입력으로 쓰므로 내부 속도를 유지하는 것이 물리적으로 더 정직하다.

### 6.2 WoMa 배치

```python
pos_i_rel, vel_i_rel = woma.impact_pos_vel_b_v_c_t(
    b=sin(radians(B)), v_c=f, t=3600,
    R_t=R_target, R_i=R_impactor,
    M_t=M_target, M_i=M_impactor,
    units_b="b", units_v_c="v_esc")
```

target 정지 기준 결과를 COM 계로 변환한다.

```
p_com = M_i * pos_i_rel / (M_t + M_i)
v_com = M_i * vel_i_rel / (M_t + M_i)
place_t = -p_com          place_i = pos_i_rel - p_com
bvel_t  = -v_com          bvel_i  = vel_i_rel - v_com
```

속도 변환은 다음 순서를 지킨다.

```
WoMa 반환: vel_i_rel [m/s]
→ vel_i_rel_code = vel_i_rel * 100 * U_t / U_L
→ v_com = M_i * vel_i_rel_code / (M_t + M_i)
```

`U_L=1e8 cm`, `U_t=1 s`이면 `100*U_t/U_L = 1e-6`이다. 기존 코드의 `vel_i_rel/(U_L/U_t)`는 `1e-8`이므로 100배 작다. 이 오류는 접촉 시간을 3600 s에서 8033 s로 늘리고, 접촉 `b`를 0.707이 아니라 1.24로 보이게 만들었다.

**초기 `b`와 접촉 `b`를 구분한다.** WoMa의 `b=sin(B)`는 접촉 시점 `y_c=b*r_c`의 값이다. 중력 집속이 있으면 초기 위치의 `h/(v*r_c)`는 1보다 클 수 있다. 판정은 접촉 `b`, 접촉 `B`, `rp<=r_c`로 해야 하며, 초기 `b/rc>1`은 FAIL이 아니다. 자세한 실제 보고서 분석은 `T4_ACTUAL_DRYRUN.md`에 있다.

이렇게 하면 총 COM 위치·속도가 0이 된다. 이후 `+box/2` 이동으로 좌표를 양수 영역에 둔다.

### 6.3 반지름 정의

`R99`는 질량가중 COM에서 반지름 순으로 정렬한 뒤 누적 질량이 0.99 M에 도달하는 반지름으로 정의한다. 스크립트는 `r99`, `r90`, `r50`, `rmax`를 지원하지만 기본값은 `r99`다.

### 6.4 미확정 물리조건

아래 값은 **T4 사전검증에서 쓴 가정**이며, 사용자 승인 전에는 공식 T4 조건이 아니다. 스크립트는 이 값을 보고서에 `geometry_assumptions_unconfirmed`로 표시하고, `--write`에도 `--accept-unconfirmed`를 요구한다.

| 조건 | 현재 가정 | 물리적 의미 | 대안 | 영향 |
|---|---:|---|---|---|
| 충돌각 B | 45° | contact 시 target 중심–impactor 중심–상대속도 벡터가 이루는 각. `b=sin B` | 30°, 45°, 60° | 작을수록 정면 충돌, 클수록 grazing. 각운동량·충돌 에너지·튐/합체 비율 변화 |
| 접촉속도 v_c | 1.0 v_esc | 두 천체가 접촉할 때 상대속도. 1 v_esc는 포물선 궤도(무한대에서 정지) | 1.0, 1.1, 1.2 v_esc | 클수록 충돌 에너지·용융·방출 증가 |
| 접촉까지 시간 t | 3,600 s | 초기 분리 거리를 정하는 역산 시간. 결과 물리량 자체가 아니라 초기 배치 파라미터 | 1,800 / 3,600 / 7,200 s | 초기 분리·BoxSize·계산 시간 변화. 1시간은 canonical |
| 반지름 | R99 | 접촉 거리 `R_t+R_i`와 v_esc를 정하는 유효 반경 | R50, R90, R99, Rmax | Rmax는 접촉 거리·v_esc를 과대평가, R50은 과소평가 |

승인 요청: 위 네 항목을 T4 공식 조건으로 확정할지, 대안 값을 쓸지 결정해야 한다. 특히 R99는 외곽 입자 몇 개에 민감하므로 R90/R99/Rmax의 실제 값을 비교한 뒤 확정하는 것이 좋다.

## 7. T4 전용 YAML 초안

초안 파일: `GPT/docs/T4_YAML_DRAFT.yml.txt` (텍스트 초안이며 실행용 `.yml`이 아니다).

| 키 | 초안 | 공식 DemoImpact와 차이 | 승인 필요 |
|---|---|---|---|
| `InitialConditions.file_name` | `t4_combined_<RUN_ID>.hdf5` | 새 결합 HDF5 | RUN_ID 확정 후 |
| `periodic` | 0 | 동일 | 아니오 |
| `TimeIntegration.time_end` | 86400 | 공식 54000 | **예** |
| `Snapshots.delta_time` | 3600 | 공식 2000 | **예** |
| `Statistics.delta_time` | 600 | 공식 1000 | **예** |
| `Restarts.enable` | 1 | 공식 0 | **예** |
| `Restarts.delta_hours` | 1.0 | 공식 없음 | **예** |
| EOS 경로 | `../EoSTables/...` | 동일 | T3에서 검증됨 |
| SPH/Gravity | 공식 값 | 동일 | 아니오 |

초안의 86400 s, 3600 s, 600 s, restart 1은 **제안**이다. T4 티켓에 계산 종료 시간이 명시되어 있지 않으므로 임의로 승인된 값으로 기록하지 않는다. 실제 실행 전 T4_PREFLIGHT와 별도 YAML 사전검증으로 경로·키를 다시 확인해야 한다.

## 8. 가짜 HDF5 회귀 테스트

실행 명령:

```bash
T4_PYTHON=/path/to/venv/bin/python \
PYTHONPATH=/path/to/woma-parent \
T4_TEST_DIR=/tmp/t4conv_regress \
bash GPT/scripts/t4_conversion_regress.sh
```

가짜 데이터는 target 6입자, impactor 4입자, ID 교집합 4개, MaterialID 400/402, 복수형 필드, 추가 필드를 포함한다.

| # | 테스트 | 결과 |
|---:|---|---|
| 1 | dry-run exit 0 | PASS |
| 2 | dry-run이 출력 파일을 만들지 않음 | PASS |
| 3 | write exit 0 | PASS |
| 4 | 출력 파일 생성 | PASS |
| 5 | 필드명 변환·필수 필드·추가 필드 보존 | PASS |
| 6 | 입자 수 10, 질량 합 보존 | PASS |
| 7 | target ID 보존, impactor 106–109, 전역 고유 | PASS |
| 8 | MaterialID 400/402 개수 보존 | PASS |
| 9 | Header 입자 수·BoxSize·Time·Units | PASS |
| 10 | COM = box/2, 모든 좌표가 [0,box] | PASS |
| 11 | 두 번째 write가 논리적으로 동일 | PASS |
| 12 | `--accept-unconfirmed` 없는 write 거부 | PASS |
| 13 | 기존 출력 덮어쓰기 거부 | PASS |
| 14 | SmoothingLength 누락 거부 | PASS |
| 15 | Units 불일치 거부 | PASS |
| 16 | Flag_Entropy_ICs 불일치 거부 | PASS |
| 17 | target ParticleID 중복 거부 | PASS |
| 18 | 출력=입력 경로 거부 | PASS |
| 19 | Flag_Entropy_ICs=1 + Entropies 허용 | PASS |
| 20 | periodic=1 거부 | PASS |
| 21 | WoMa SI m/s → 코드 속도 100배 인자 회귀 | PASS |

요약: **PASS=18, FAIL=0** (테스트 함수 기준; 위 표의 일부 항목은 한 함수 안에서 복수 assert로 검사). 실제 T10 HDF5에는 적용하지 않았다. 속도 회귀는 가짜 HDF5를 `U_L=1e8 cm`, `U_t=1 s`로 만들고, 실제 WoMa 알고리즘과 같은 가짜 WoMa를 독립 호출해 변환 보고서의 벌크 속도와 비교한다.

## 9. 위험과 미해결 사항

| 위험 | 영향 | 완화 |
|---|---|---|
| 실제 T10 WARN 9건 원문 미확보 | 일부 WARN이 설계 범위 밖일 수 있음 | 전체 WSL 로그 확보 후 1:1 대조 |
| 실제 결합 HDF5 미생성 | 필드·ID·Header가 실제 데이터에서 검증되지 않음 | 승인 후 dry-run → 보고서 검토 → write |
| `ProgenitorParticleIDs` passthrough | impactor 원 ID가 남아 target ID와 값 중복 | SWIFT가 읽지 않음. 필요 시 후속 정책 결정 |
| 추가 필드 `Pressures` 등 | SWIFT가 무시하지만 파일 크기 증가 | 보존 우선. 필요 시 명시적 drop 옵션 |
| BoxSize 계산 | 실제 T10 BoxSize가 0이거나 작으면 도메인 오류 가능 | dry-run에서 실제 BoxSize·좌표 범위 확인 |
| float32 속도 | 운동량 0 검사에 round-off 존재 | float32 eps 기반 허용오차 사용 |
| SI→코드 속도 100배 오류 | 접촉 시간·충돌변수·각이 모두 틀어짐 | `100*U_t/U_L` 회귀 추가, E-048 기록 |
| 초기 `b/rc>1` 오판 | 정상 중력 집속 궤도를 FAIL 처리 | 접촉 `b`·`B`·`rp<=rc`로 판정 분리 |
| R99 외곽 민감도 | 접촉 거리·v_esc 변동 | R50/R90/R99/Rmax 비교 후 승인 |
| YAML 86400 s 등 | 계산 시간·스냅샷 수·디스크 사용량 | 사용자 승인 전 실행 금지 |
| Restart 1시간 | 파일 수·용량 증가 | 필요 시 delta_hours 조정 |
| SWIFT 실제 읽기 미검증 | HDF5 형식은 맞아도 런타임 오류 가능 | 결합 후 T4 전용 사전검증, 그 다음 실행 승인 |

## 10. 실제 T4까지 남은 작업

1. **사용자 승인**: B, v_c, t, R99/R90/Rmax, time_end, snapshot/statistics 주기, restart 정책.
2. **실제 T10 dry-run**: 원본 읽기 전용, 출력 없음. target/impactor 최종 스냅샷의 실제 BoxSize·Units·ID 최대값·R50/R90/R99/Rmax·COM/운동량을 보고.
3. **보고서 검토**: 새 ID 범위, BoxSize, 예상 파일 크기, 물리 배치 값 확인.
4. **결합 HDF5 생성 승인**: `--write --accept-unconfirmed`로 새 RUN_DIR에만 생성. 원본 SHA-256 사전·사후 비교.
5. **결합 HDF5 사전검증**: T4_PREFLIGHT 또는 동등 검사로 필드·ID·단위·COM·운동량·EOS·YAML 확인.
6. **T4 전용 YAML 확정**: RUN_ID, 파일명, 시간, 스냅샷, restart, EOS 경로를 실제 값으로 채우고 별도 검증.
7. **SWIFT 실행 승인**: 스레드 8, 새 출력 디렉터리, 로그·종료 코드 기록.
8. **실행 후 검증**: 스냅샷 수·크기·에너지·질량·MaterialID·뷰어.

T4 완료 조건은 실제 충돌 계산과 스냅샷 생성이다. 현재는 **CONDITIONAL PASS**이며 완료가 아니다.

## 11. 재현 명령

가짜 테스트(샌드박스):

```bash
cd /home/ubuntu/SWIFT_0
T4_PYTHON=/tmp/fake/venv/bin/python \
PYTHONPATH=/tmp/t4pylib \
T4_TEST_DIR=/tmp/t4conv_regress_run \
bash GPT/scripts/t4_conversion_regress.sh
```

실제 T10 dry-run(승인 후, 출력 없음):

```bash
cd /home/soulm/SWIFT-settling-build/examples/Planetary
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /home/soulm/SWIFT_0/GPT/scripts/t4_build_combined_ic.py \
  --target TARGET_FINAL.hdf5 \
  --impactor IMPACTOR_FINAL.hdf5 \
  --output /tmp/T4_COMBINED_DRYRUN.hdf5 \
  --json-report /tmp/t4_dryrun.json
```

`--write`는 위 명령에 `--write --accept-unconfirmed`를 붙이며, 실제 RUN_DIR과 승인된 조건이 확정된 뒤에만 사용한다.

## 12. 수정본 실제 재실행 결과 — 2026-12-02

- 결과: PASS=38, FAIL=0, WARN=3, exit 0. 결합 HDF5 미생성, T10 원본 SHA-256 불변.
- 접촉 b/rc=0.7070989, 접촉 B=44.99936°, 접촉 시간 3,599.969 s, contact_possible=True.
- target/impactor 벌크 속도 `[6.345617031e-4, -2.470563138e-4, 0]`/`[-4.237381010e-3, 1.649755615e-3, 0]` 코드. SI→코드 인자 1e-6.
- 내부 KE before=after=`2.374816860067266e27 J`. 궤도 KE·PE 차이는 설계 배치 변경이며 보존 실패가 아니다.
- WARN 3건: 입력 총 운동량(상대 5.15e-7), 결합 후 총 운동량(상대 9.4e-12), 미승인 기하. 상대 운동량 기준은 제안만 하고 적용하지 않았다.
- 판정: DRY-RUN 기술 검증 통과, T4 전체는 CONDITIONAL PASS 유지. 실제 결합 HDF5 생성·SWIFT 실행은 별도 승인 전까지 금지.
