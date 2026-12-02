# T4 실제 결합 HDF5 생성 및 독립 검증 (STEP 1–4)

- 작성: Manus
- 작성일: 2026-12-02
- 대상: SWIFT_0 v1.0 T4, R99 기준 실제 결합 초기조건
- 판정: **STEP 3·4 기술 검증 PASS**. T4 전체는 **CONDITIONAL PASS 유지**.

## 1. 승인된 조건

사용자가 2026-12-02 14:54에 실제 결합 HDF5 생성과 독립 검증까지 승인했다. 적용 조건은 다음과 같다.

| 항목 | 적용값 |
|---|---|
| Target | 원시지구 (T10 final settling snapshot) |
| Impactor | 테이아 (T10 final settling snapshot) |
| 반경 기준 | R99 |
| 충돌각 B | 45° |
| 접촉속도 | 1.0 v_esc |
| 접촉까지 시간 | 3,600 s |
| 출력 RUN_DIR | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3` |

이번 승인은 결합 HDF5 생성과 독립 검증까지다. T4 YAML 확정, SWIFT 충돌 계산, T4 완료 처리, T5 이후 착수는 포함하지 않는다. `swift` 바이너리는 실행하지 않았다.

## 2. 입력 파일

| 천체 | 경로 | 입자 수 | 크기 | SHA-256 |
|---|---|---:|---:|---|
| Target | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5` | 101,131 | 10,079,959 B | `594d18919ea0cae8e5809b5ea18517a693f4377b479c5901b16ec3e5a29306ae` |
| Impactor | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5` | 17,196 | 2,459,890 B | `cc6c255ecdedc26827d4e15fe2a264ed06891822f19ad0713894e1e6f7062080` |

두 파일 모두 `Header/Time=10000.0`, `BoxSize=[63.71, 63.71, 63.71]` code units였다. 실행 전후 SHA-256이 동일했다.

T10 입력 MaterialID 분포:

| 천체 | 400 | 402 | 합계 |
|---|---:|---:|---:|
| Target | 70,792 | 30,339 | 101,131 |
| Impactor | 12,051 | 5,145 | 17,196 |

Impactor 분포는 사전점검 스크립트의 초기 기대값(`400:17196`)과 달랐지만, 이는 기대값 가정 오류였고 원본 값은 보존됐다. 결합 후 분포는 `400:82,843`, `402:35,484`다.

## 3. 사용한 정본 스크립트

| 역할 | 경로 | 커밋 | SHA-256 |
|---|---|---|---|
| 결합 HDF5 변환 | `GPT/scripts/t4_build_combined_ic.py` | `5ec26b6476f5177d33fb718269066f5b2029be90` | `198db80fc6f4b55674b2e865d6b8d75881a4fa50d1282cf608d8f88b1b53f082` |
| STEP 1 사전점검 | `GPT/scripts/t4_write_preflight.py` | `dd5e8aa6f9e6d04251bfc4b6cd7fec6796d02fbe` | `99da0c2e6bcbd822712e1614a98b17080f131e87dda378695bf40e97d9c09807` |
| STEP 2 DRY-RUN 래퍼 | `GPT/scripts/t4_actual_dryrun.py` | `5ec26b6476f5177d33fb718269066f5b2029be90` | `bdee7bfe1e1cddb64be129acbbf71ce35020c5399c8226baa649a6cb35810062` |
| STEP 4 독립 검증 | `GPT/scripts/t4_validate_combined.py` | `f15d2f8fdd5ad04602d2b5fcc837ad07caebc6aa` | `013bd99e4df7df625651ef8bdc083ab1acc555d95be445eb61c4e5c9e6dbb5c8` |

## 4. STEP 1 — 실행 환경 확인

실제 WSL 출력 요약:

```text
PASS=19 FAIL=0 WARN=4 INFO=7
status=PASS
selected RUN_DIR=/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3
```

확인된 항목:

- `/home/soulm/SWIFT` HEAD `5a63f44eb5`, 사용자 변경 6개 보존(수정·삭제 없음)
- `/home/soulm/SWIFT-settling-build` HEAD `5a63f44eb5`, 사용자 변경 4개 보존
- venv Python 3.14.4, numpy 2.5.5, h5py 3.16.0, woma import 성공
- 변환 스크립트 SHA-256 일치
- 두 입력 SHA-256·입자 수·필수 필드·Entropies 존재 확인
- `DemoImpactRun3`가 아직 존재하지 않아 그대로 선택
- 부모 디렉터리 쓰기 가능, 여유 공간 950.29 GiB

WARN 4건은 Git 변경 파일, `/home/soulm/SWIFT_0` 미존재, Impactor MaterialID 기대값 차이였다. 모두 비차단이며 `FAIL`은 없었다.

## 5. STEP 2 — 실제 데이터 DRY-RUN

실제 WSL 출력 요약:

```text
PASS=38 FAIL=0 WARN=3
dry-run exit code=0
dry-run output absent=True
input SHA-256 unchanged=before == after
```

주요 기하:

| 항목 | 값 |
|---|---:|
| 접촉 b/rc | 0.7070989011560845 |
| 접촉각 B | 44.999361496757935° |
| 접촉까지 시간 | 3,599.969436108825 s |
| 초기 분리거리 r0 | 29,676,788.451 m |
| 접촉거리 rc | 9,610,152.128 m |
| 초기 상대속도 | 5,228.166150 m/s |
| 접촉 탈출속도 | 9,187.553009 m/s |
| 근점 | 4,804,943.324 m |
| 초기 b/rc | 1.242591337 |

WARN 3건은 입력 총 운동량(상대 5.15e−7), 결합 후 총 운동량(상대 9.4e−12), 미승인 기하 표시였다. 이는 물리적 실패가 아니며, 기하 조건은 이번 사용자 승인으로 확정됐다.

DRY-RUN 출력 `/tmp/T4_COMBINED_DRYRUN_STEP2.hdf5`는 생성되지 않았다.

## 6. STEP 3 — 실제 결합 HDF5 생성

### 6.1 재현 명령

```bash
set -euo pipefail

RUN_DIR=/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3
OUT="$RUN_DIR/t4_combined_r99.hdf5"
TARGET=/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5
IMPACTOR=/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5
CONV=/tmp/t4_build_combined_ic.py
PY=/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python
LOG=/tmp/t4_write_combined_$(date +%Y%m%d_%H%M%S).log

test -x "$PY"
test -f "$CONV"
test ! -e "$RUN_DIR"
mkdir "$RUN_DIR"

before_t=$(sha256sum "$TARGET" | awk '{print $1}')
before_i=$(sha256sum "$IMPACTOR" | awk '{print $1}')

"$PY" "$CONV" \
  --target "$TARGET" \
  --impactor "$IMPACTOR" \
  --output "$OUT" \
  --write \
  --accept-unconfirmed \
  --radius-mode r99 \
  --impact-angle-deg 45 \
  --v-contact-vesc 1.0 \
  --time-to-contact-s 3600 \
  --json-report /tmp/t4_write_report.json \
  2>&1 | tee "$LOG"

after_t=$(sha256sum "$TARGET" | awk '{print $1}')
after_i=$(sha256sum "$IMPACTOR" | awk '{print $1}')

test "$before_t" = "$after_t"
test "$before_i" = "$after_i"
test -s "$OUT"

stat -c '%n | %s bytes | %y' "$OUT"
sha256sum "$OUT"
echo "INPUT_SHA_UNCHANGED target=$after_t impactor=$after_i"
echo "LOG=$LOG"
```

### 6.2 실제 결과

| 항목 | 값 |
|---|---|
| 상태 | `WRITTEN` |
| 생성 시각 | 2026-12-02 15:03:15 +0900 |
| 출력 경로 | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_combined_r99.hdf5` |
| 파일 크기 | 5,586,659 B |
| 출력 SHA-256 | `af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28` |
| 전체 입자 수 | 118,327 |
| 총질량 (code) | 6.07707027991637 |
| Target 질량 (code) | 5.28554289675958 |
| Impactor 질량 (code) | 0.7915273831567902 |
| 총질량 (SI) | 6.07707027991637e24 kg |
| COM (code) | `[3.185500000e+01, 3.185500000e+01, 3.185500000e+01]` |
| COM-box centre (code) | `[-1.42e-14, -1.63e-13, -3.06e-13]` |
| 총 운동량 (code) | `[-1.61e-13, 2.12e-14, 2.01e-13]`, norm `2.58e-13` |
| BoxSize (code) | 63.709999999999994 |
| Header NumPart_Total | `[118327, 0, 0, 0, 0, 0]` |
| Flag_Entropy_ICs | 0 |
| MaterialID | `400:82,843`, `402:35,484` |
| 출력 로그 | `/tmp/t4_write_combined_20261202_150309.log` |
| 변환 보고서 | `/tmp/t4_write_report.json` |

ParticleID:

| 항목 | 값 |
|---|---|
| Target 보존 | 0..101,130 |
| Impactor 재부여 | 101,131..118,326 |
| 원본 target/impactor 교집합 | 17,196 |
| 결합 후 전역 중복 | 0 |
| 전략 | target 보존, impactor = max(target)+1 + arange(N_i) |

데이터셋 14종:

`Coordinates`, `Density`, `Entropies`, `InternalEnergy`, `Masses`, `MaterialIDs`, `ParticleIDs`, `Potentials`, `Pressures`, `ProgenitorParticleIDs`, `SmoothingLength`, `SplitCounts`, `SplitTrees`, `Velocities`.

필드명 변환:

- `SmoothingLengths` → `SmoothingLength`
- `InternalEnergies` → `InternalEnergy`
- `Densities` → `Density`
- 그 외 필드는 passthrough

입력 SHA-256은 생성 후에도 다음과 같이 동일했다.

```text
target  594d18919ea0cae8e5809b5ea18517a693f4377b479c5901b16ec3e5a29306ae
impactor cc6c255ecdedc26827d4e15fe2a264ed06891822f19ad0713894e1e6f7062080
```

## 7. STEP 4 — 독립 검증

검증 스크립트는 변환 스크립트를 import하지 않고 입력 두 파일과 출력 파일을 직접 대조했다.

실제 WSL 출력 요약:

```text
PASS=42 FAIL=0 WARN=2 INFO=4
status=PASS
json=/tmp/t4_validation_report.json
```

### 7.1 10개 검증 항목

| # | 항목 | 실제 결과 | 판정 |
|---:|---|---|---|
| 1 | 전체 입자 수 보존 | 101,131 + 17,196 = 118,327; Header `[118327,0,...]` | PASS |
| 2 | 총질량 보존 | 6.077070279916370 code, rel_diff 0.000e+00; target/impactor 질량 배열 정확히 일치 | PASS |
| 3 | ParticleID 전역 중복 | unique 118,327, duplicates 0; target 0..101130, impactor 101131..118326 | PASS |
| 4 | MaterialID 400/402 보존 | 82,843 / 35,484, 배열 정확히 일치 | PASS |
| 5 | SWIFT 필수 데이터셋 | 7종 모두 존재, shape 정상; Density·Entropies도 존재 | PASS |
| 6 | 추가 데이터셋 보존 | 14종, 입력 합집합과 정확히 일치 | PASS |
| 7 | Header·Units | Units 동일, BoxSize 63.71, Time 0, Flag_Entropy_ICs 0, MassTable[0] 0, NumFilesPerSnapshot 1 | PASS |
| 8 | BoxSize·좌표 범위 | 좌표 `[21.82410878, 61.06489236]` code, `[0, 63.71]` 내부 | PASS |
| 9 | COM·운동량 | COM-box centre `3.468e-13`, `|p|=1.570e-12` code, 내부 KE 상대차 `6.329e-09` | PASS |
| 10 | 입력 원본 SHA-256 | target·impactor 모두 전후 동일 | PASS |

### 7.2 Header·Units 세부

- Units: `U_L=1e8 cm`, `U_M=1e27 g`, `U_t=1 s`, `U_I=1`, `U_T=1`
- BoxSize: `[63.71, 63.71, 63.71]`
- Header Time: 0.0 (초기조건)
- `NumPart_Total`: `[118327, 0, 0, 0, 0, 0]`
- `NumPart_Total_HighWord`: all zero
- `NumPart_ThisFile`: `[118327, 0, 0, 0, 0, 0]`
- `NumFilesPerSnapshot`: 1
- `Flag_Entropy_ICs`: 0
- `MassTable[0]`: 0
- `RuntimePars/PeriodicBoundariesOn`: **없음** (WARN, 아래 위험 참조)

### 7.3 COM·운동량·내부 에너지

| 항목 | 값 |
|---|---:|
| COM-box centre norm | 3.468e−13 code |
| 총 운동량 norm | 1.569602e−12 code |
| 운동량 허용치 | 1.192e−05 code |
| 내부 KE 출력 | 2.374816875e−09 code |
| 내부 KE 입력 | 2.374816860e−09 code |
| 내부 KE 상대차 | 6.329e−09 |
| 천체 중심 거리 | 2.967679e+07 m (29,676.788 km) |
| 상대속도 | 5.228166e+03 m/s |
| R99 접촉거리 | 9.610152e+06 m (9,610.152 km) |

### 7.4 ProgenitorParticleIDs

| 항목 | 값 |
|---|---|
| 보존 | 입력 순서·값 정확히 보존, PASS |
| 전역 중복 | 17,196 |
| Target/impactor 원본 ID 교집합 | 17,196 |
| 출력 ParticleIDs와 동일한 값 | 101,131 / 118,327 |
| 판정 | **WARN, FAIL 아님** |

Target 원본 ID는 `0..101130`, Impactor 원본 ID는 `0..17195`이므로 두 `ProgenitorParticleIDs`를 단순 연결하면 17,196개가 중복된다. 이는 기존 설계대로 원본 값을 보존한 결과다. SWIFT가 `ProgenitorParticleIDs`를 고유 키로 요구하지 않는 한 문제가 아니지만, 실제 SWIFT 실행 전에 입력 리더가 이 필드를 어떻게 취급하는지 확인해야 한다.

## 8. 남은 위험과 불확실성

| 위험 | 내용 | 영향 | 대응 |
|---|---|---|---|
| `RuntimePars/PeriodicBoundariesOn` 없음 | 출력 HDF5에 RuntimePars 그룹이 없다. 변환기는 target에 그룹이 없으면 만들지 않는다. | SWIFT가 YAML `InitialConditions.periodic`을 사용하면 문제 없음. HDF5만 보고 periodic을 판단하면 불확실 | T4 YAML에서 `periodic: 0`을 명시하고, 실제 실행 로그로 확인 |
| `Flag_Entropy_ICs=0` + `Entropies` 존재 | Target Header flag가 0이다. SWIFT는 일반적으로 InternalEnergy를 사용하지만, Planetary IC 리더의 우선순위는 실행 전 확인 필요 | 잘못된 열역학 입력 선택 가능성 | T4 YAML/리더 확인, 첫 SWIFT 실행 로그에서 EOS·에너지 입력 확인 |
| `ProgenitorParticleIDs` 중복 17,196 | 원본 ID를 보존했기 때문 | SWIFT가 고유성을 요구하면 문제 | 실행 전 리더 확인. 필요하면 별도 승인 후 재부여 |
| `--accept-unconfirmed` 문구 | 변환 보고서의 `geometry_assumptions_unconfirmed.note`가 “NOT approved”로 남아 있다. 스크립트가 승인 상태를 반영하지 않기 때문 | 문서 혼선 | 이번 승인 조건(R99/B45/v_c=1/t=3600)은 확정. 보고서 문구는 legacy label로 기록 |
| 실제 SWIFT 미실행 | 결합 HDF5의 구조·보존은 검증했지만 SWIFT가 읽고 계산을 시작하는 것은 아직 검증하지 않았다 | 초기조건 로딩 실패 가능성 | T4 YAML 확정·별도 승인 후 첫 실행에서 확인 |
| BoxSize 63.71 | 입력 BoxSize와 동일. 좌표 범위는 내부 | 도메인 경계 문제 없음 | 실제 실행 로그 확인 |
| 파일 크기 5,586,659 B | 예상 gzip 추정 6.85 MB보다 작음 | 압축률 차이, 구조 문제 아님 | 검증에서 14개 필드·shape·값 확인 |

## 9. 최종 판정

- **STEP 3 실제 결합 HDF5 생성: 성공.**
- **STEP 4 독립 검증: PASS=42, FAIL=0, WARN=2, status=PASS.**
- 입력 원본 SHA-256: **불변.**
- 출력 HDF5: `DemoImpactRun3/t4_combined_r99.hdf5`, 5,586,659 B, SHA-256 `af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28`.
- T4 전체: **CONDITIONAL PASS 유지.**
- 아직 하지 않은 것: T4 YAML 최종 확정, SWIFT 충돌 계산, T4 완료 처리, T5 이후 착수.

**결합 HDF5 생성 성공은 실제 충돌 시뮬레이션 성공과 다르다.** 다음 단계는 T4 YAML 초안 검토·확정과 SWIFT 실행 승인이다.
