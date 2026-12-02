# T4 실제 T10 데이터 DRY-RUN 절차 및 FAIL 원인 분석

- 작성: Manus (2026-12-02)
- 상태: **수정본 실제 WSL DRY-RUN 통과 (PASS=38, FAIL=0, WARN=3)** — 1차 FAIL=1의 원인을 독립 재현해 수정했고, 수정본을 실제 T10 데이터로 재실행했다. 이후 2026-12-02 사용자 승인에 따라 R99 결합 HDF5를 실제 생성·독립 검증했다(11.8절).
- 원칙: 이 문서의 1~11.7절은 DRY-RUN 시점의 읽기 전용 기록이다. 실제 `--write`와 결합 HDF5 생성은 11.8절의 별도 승인 범위에서만 수행했고, SWIFT 충돌 계산은 여전히 하지 않았다.
- 관련: T4_CONVERSION_PLAN.md, T4.md, EXECUTION_LOG.md E-048

## 1. 1차 실제 WSL DRY-RUN 결과

사용자 보고 기준이다. 전체 로그 원문은 아직 저장소에 없다.

| 항목 | 결과 |
|---|---:|
| PASS | 34 |
| FAIL | 1 |
| WARN | 2 |
| 실제 결합 HDF5 생성 | 없음 |
| T10 원본 SHA-256 | 사전·사후 동일 |
| 판정 | FAIL 1건 — 충돌 기하 검사 |

FAIL 항목은 충돌 기하 검사였다. 보고서 값은 다음과 같다.

| 항목 | 1차 보고서 값 | 판정 |
|---|---:|---|
| `impact_parameter_normalized` | 1.242591 | FAIL로 오판 |
| `impact_angle_deg` | `None` | FAIL로 오판 |
| `time_to_contact_s` | 8033.494 | 요청 3600 s와 불일치 |
| target 벌크 속도(코드) | `[6.345617031e-6, -2.470563138e-6, 0]` | 100배 작음 |
| impactor 벌크 속도(코드) | `[-4.237381010e-5, 1.649755615e-5, 0]` | 100배 작음 |
| 기계적 에너지 변화 | `1.231435602e37 J` | 동일 상태 비교가 아님 |

## 2. 원인 1 — WoMa SI 속도를 코드 속도로 바꿀 때 100배 오류

### 2.1 단위 정의

SWIFT 코드 속도 단위는 `U_L/U_t`이며, T3에서 확인한 값은 `U_L=1e8 cm`, `U_t=1 s`다. 따라서

```
1 code velocity = 1e8 cm/s = 1e6 m/s
```

WoMa `impact_pos_vel_b_v_c_t`는 SI 단위(m, kg, s)를 받고 SI 속도(m/s)를 반환한다. 그러므로 변환식은

```
v_code = v_SI[m/s] * 100[cm/m] * U_t[s] / U_L[cm]
```

이어야 한다. 기존 코드는 `v_SI / (U_L/U_t)`만 써서 `100 cm/m` 인자를 빠뜨렸다. `U_t=1`일 때 기존 결과는 정확히 100배 작다.

### 2.2 수정 전후 비교

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 변환식 | `v_SI / (U_L/U_t)` | `v_SI * 100 * U_t / U_L` |
| `U_L=1e8`, `U_t=1` | `v_SI * 1e-8` | `v_SI * 1e-6` |
| target x 성분 | `6.345617031e-6` | `6.345617031e-4` |
| impactor x 성분 | `-4.237381010e-5` | `-4.237381010e-3` |
| 상대속도 크기 | `52.28 m/s` | `5228.17 m/s` |

수정 후 target/impactor 벌크 속도는 각각 `[6.345617031e-4, -2.470563138e-4, 0]`, `[-4.237381010e-3, 1.649755615e-3, 0]` 코드 단위가 되어야 한다. 이는 실제 WSL 재실행에서 확인할 항목이다.

코드에는 `si_velocity_to_code()`를 추가했고, 보고서에 `velocity_conversion` 블록으로 SI 입력, 코드 속도 단위, 변환 인자, 수식을 남긴다.

## 3. 원인 2 — `b=1.242591`, `B=None`은 오류가 아니다

WoMa의 `b`는 **접촉 시점**의 충돌변수다. `impact_pos_vel_b_v_c_r` 소스에서 접촉 위치는 `y_c = b * r_c`로 정의된다. 즉 `b=sin(B)`는 접촉 순간의 값이다.

중력 집속이 있는 궤도에서는 초기 위치에서 계산한 `h/(v_initial * r_c)`가 1보다 클 수 있다. 이것은 충돌 불가능을 뜻하지 않는다. 1차 래퍼는 초기 `b`를 접촉 `b`로 착각해 `b>1`이면 `B=None`으로 만들고 FAIL 처리했다.

| 구분 | 1차 보고서 | 의미 |
|---|---:|---|
| 초기 `b/rc` | 1.242591 | 정상. 중력 집속으로 접촉 `b`보다 큼 |
| 접촉 `b/rc` | 약 0.7071이어야 함 | 설계 `B=45°` |
| 접촉 `B` | 45°이어야 함 | 설계값 |
| 근점 거리 `rp` | `rp <= rc`이면 접촉 가능 | 실제 판정 기준 |

수정 후 래퍼는 다음을 분리해 보고한다.

- `impact_parameter_initial_m`, `impact_parameter_initial_normalized`
- `impact_parameter_contact_m`, `impact_parameter_normalized`
- `impact_angle_deg` — 접촉 시점 기준
- `contact_possible` — `rp <= rc`와 `v_contact` 유한성으로 판정
- `contact impact parameter matches design`, `contact impact angle matches design` — 설계 가정과 비교하는 PASS/FAIL

가짜 데이터 시험에서 초기 `b/rc=1.2419465`, 접촉 `b/rc=0.7070989`, 접촉 `B=44.99936°`, `t=3599.97 s`가 재현됐다. 1차 실제 보고서의 초기 `b/rc=1.242591`과 같은 구조다.

## 4. 원인 3 — 접촉 시간 8033.494 s

`time_to_contact`는 속도가 100배 작아진 상태에서 계산됐다. 속도가 작으면 궤도가 더 크게 휘고 접촉까지 오래 걸린다. 샌드박스 독립 적분에서도

| 속도 | 접촉 시간 |
|---|---:|
| 수정 후 | 3600.5 s |
| 100배 작은 속도 | 8051.5 s |

로 재현됐다. 1차 보고서의 8033.494 s는 이 오류의 결과이며, 별도의 기하 오류가 아니다. 수정 후 래퍼는 SciPy가 있으면 `solve_ivp`, 없으면 자체 적응형 RK4로 적분하고, 요청 3600 s와 5% 이내인지 검사한다. SciPy 부재는 더 이상 WARN 사유가 아니다.

## 5. 원인 4 — 에너지 1.2314e37 J는 동일 상태 비교가 아니다

`before`는 두 입력을 각자의 원래 COM 위치·속도에 둔 상태이고, `after`는 설계된 충돌 배치로 **위치와 벌크 속도를 바꾼** 상태다. 위치·속도를 바꾸면 궤도 KE와 상호 PE가 변하는 것이 당연하다. 이 차이는 에너지 보존 실패가 아니다.

수정 후 보고서는 다음을 분리한다.

| 항목 | 의미 | 판정 |
|---|---|---|
| `delta internal KE` | 강체 이동·균일 부스트로 변하지 않아야 함 | PASS/FAIL |
| `delta orbital KE` | 설계 배치 변경의 결과 | INFO, 보존 검사 아님 |
| `delta potential` | 설계 배치 변경의 결과 | INFO, 보존 검사 아님 |
| `delta total mechanical` | 위 항목의 합 | 보존 실패로 판정하지 않음 |

가짜 시험에서 `delta internal KE = 0`이었다. 실제 T10 재실행에서도 이 값이 수치 오차 범위여야 한다.

## 6. 수정된 고정 산출물

| 항목 | 값 |
|---|---|
| 저장소 | `soul047/SWIFT_0` |
| 수정 코드 커밋 | `5ec26b6476f5177d33fb718269066f5b2029be90` |
| 변환 스크립트 | `GPT/scripts/t4_build_combined_ic.py` |
| 변환 스크립트 SHA-256 | `198db80fc6f4b55674b2e865d6b8d75881a4fa50d1282cf608d8f88b1b53f082` |
| DRY-RUN 래퍼 | `GPT/scripts/t4_actual_dryrun.py` |
| DRY-RUN 래퍼 SHA-256 | `bdee7bfe1e1cddb64be129acbbf71ce35020c5399c8226baa649a6cb35810062` |
| 회귀 스크립트 | `GPT/scripts/t4_conversion_regress.sh` |
| 회귀 스크립트 SHA-256 | `3484d5c146c855372b09cbe7dbd9f347b7d9c3a24f7c52f1d75a384171cf8240` |

## 7. 실제 WSL 재실행 명령

아래 명령은 `/tmp`에만 스크립트·로그·JSON을 만들며, T10 원본과 Git 작업 트리는 수정하지 않는다.

```bash
cd /tmp && \
curl -fsSL -o t4_build_combined_ic.py https://raw.githubusercontent.com/soul047/SWIFT_0/5ec26b6476f5177d33fb718269066f5b2029be90/GPT/scripts/t4_build_combined_ic.py && \
echo "198db80fc6f4b55674b2e865d6b8d75881a4fa50d1282cf608d8f88b1b53f082  t4_build_combined_ic.py" | sha256sum -c - && \
curl -fsSL -o t4_actual_dryrun.py https://raw.githubusercontent.com/soul047/SWIFT_0/5ec26b6476f5177d33fb718269066f5b2029be90/GPT/scripts/t4_actual_dryrun.py && \
echo "bdee7bfe1e1cddb64be129acbbf71ce35020c5399c8226baa649a6cb35810062  t4_actual_dryrun.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python /tmp/t4_actual_dryrun.py
```

기본 경로는 다음과 같다.

- target: `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5`
- impactor: `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5`
- 출력: `/tmp/T4_COMBINED_DRYRUN.hdf5` (생성되면 안 됨)
- 변환 보고서: `/tmp/t4_dryrun.json`
- 감사 보고서: `/tmp/t4_actual_dryrun_report.json`

경로가 다르면 `--target`, `--impactor`로 지정한다. `--write`는 절대 붙이지 않는다.

## 8. 성공 판정 기준

| 항목 | 기대 |
|---|---|
| 종료 코드 | 0 |
| FAIL | 0 |
| 실제 결합 HDF5 | 생성되지 않음 |
| T10 원본 SHA-256 | 사전·사후 동일 |
| 변환 보고서 `velocity_conversion.si_m_s_to_code_factor` | `1e-6` (U_L=1e8, U_t=1) |
| target 벌크 속도 | `[6.345617031e-4, -2.470563138e-4, 0]` 코드 단위 |
| impactor 벌크 속도 | `[-4.237381010e-3, 1.649755615e-3, 0]` 코드 단위 |
| 초기 `b/rc` | 약 1.24 (정상) |
| 접촉 `b/rc` | 약 0.7071 |
| 접촉 `B` | 약 45° |
| 접촉 시간 | 약 3600 s, 요청 대비 5% 이내 |
| 내부 KE 변화 | 수치 오차 범위 |

WARN은 미승인 물리조건(B/v_c/t/R99)에 대한 것이 1건 이상 남을 수 있다. WARN 자체는 종료 코드 0을 유지하지만, 실제 물리조건 승인으로 간주하지 않는다.

## 9. 가짜 데이터 시험 결과

가짜 WoMa를 실제 WoMa `impact_pos_vel_b_v_c_r/t` 알고리즘과 동일하게 맞추고, `U_L=1e8 cm`, `U_t=1 s`로 시험했다.

| 시험 | 결과 |
|---|---|
| 변환 회귀 18종 | PASS=18, FAIL=0 |
| 래퍼 가짜 시험 | PASS=37, FAIL=0, WARN=2 |
| 초기 `b/rc` | 1.2419465 |
| 접촉 `b/rc` | 0.7070989 |
| 접촉 `B` | 44.99936° |
| 접촉 시간 | 3599.97 s |
| 출력 HDF5 | 생성되지 않음 |

WARN 2건은 가짜 입력의 총 운동량과 미승인 물리조건에 대한 것이다. 실제 T10 입력에서는 총 운동량이 수치 오차 범위인지 별도로 확인한다.

## 10. 제한

- Manus 클라우드는 사용자 WSL 파일에 접근할 수 없다. 실제 DRY-RUN은 WSL에서 실행해야 한다.
- 이 문서와 수정 코드는 실제 결합 HDF5 생성이나 SWIFT 실행을 승인하지 않는다.
- 실제 재실행 결과가 나오면 JSON·로그를 검토한 뒤에만 다음 단계(결합 파일 생성) 승인을 논의한다.
- T4는 여전히 **CONDITIONAL PASS**이며 완료가 아니다.

## 11. 수정본 실제 WSL 재실행 결과 — 2026-12-02 11:33

사용자가 수정 커밋 `5ec26b64…`의 고정 URL로 WSL에서 재실행했다. 로그 `/tmp/t4_actual_dryrun_20261202_113320.log`.

| 항목 | 결과 |
|---|---:|
| PASS | 38 |
| FAIL | 0 |
| WARN | 3 |
| 종료 코드 | 0 |
| 실제 결합 HDF5 | 미생성 (`/tmp/T4_COMBINED_DRYRUN.hdf5` 부재) |
| T10 원본 SHA-256 | target·impactor 모두 사전·사후 동일 |

### 11.1 충돌 기하

| 항목 | 값 | 판정 |
|---|---:|---|
| 초기 분리 `r0` | 29,676,788.45 m | — |
| 접촉 거리 `rc` | 9,610,152.13 m | — |
| 근점 거리 `rp` | 4,804,943.32 m | `rp < rc` |
| 초기 `b/rc` | 1.2425913367 | 정상(중력 집속) |
| 접촉 `b/rc` | 0.7070989012 | 설계 `sin45°=0.70710678`과 일치 |
| 접촉 `B` | 44.9993615° | 설계 45°와 일치 |
| 접촉 시간 | 3,599.9694 s | 요청 3,600 s와 0.0009% 차이 |
| 적분 방법 | `solve_ivp` | SciPy 정상 사용 |
| `contact_possible` | True | 접촉 가능 |

초기 상대속도 `v_rel=5228.1662 m/s`는 접촉 탈출속도 `v_esc=9187.5530 m/s`보다 작다. 이것은 오류가 아니라 포물선 궤도의 정상적인 가속 구간이다. `v_esc * sqrt(rc/r0) = 5228.25 m/s`로 실제 초기 속도와 0.0016% 이내에서 일치한다. 즉 접촉 시 `v_c=1.0 v_esc`인 포물선 궤도가 구성됐다.

### 11.2 속도 변환

| 항목 | 값 |
|---|---|
| WoMa 반환 SI 상대속도 | `[-4871.942713, 1896.811928, 0] m/s` |
| 코드 속도 단위 | `1e8 cm/s` |
| SI→코드 인자 | `1e-6` |
| target 벌크 속도 | `[6.345617031e-4, -2.470563138e-4, 0]` 코드 |
| impactor 벌크 속도 | `[-4.237381010e-3, 1.649755615e-3, 0]` 코드 |

수정 전 보고값의 정확히 100배이며, 예상값과 일치한다.

### 11.3 에너지·운동량

| 항목 | before | after |
|---|---:|---:|
| 내부 KE | `2.374816860067266e27 J` | `2.374816860067266e27 J` |
| 궤도 KE | `5.311980041e18 J` | `9.408709360e30 J` |
| 상호 PE | `-1.231436543e37 J` | `-9.409019501e30 J` |
| 총 운동량 크기 | `1.636791e22 kg m/s` | `2.985958e17 kg m/s` |

내부 KE는 완전히 동일하다. before/after의 궤도 KE·PE 차이는 배치 변경 때문이며 보존 실패가 아니다. after의 궤도 KE와 PE 차이는 `3.1e26 J`로, 사용한 `G=6.67430e-11`과 WoMa `G=6.67408e-11`의 상대차 `3.3e-5`와 일치한다.

### 11.4 WARN 3건 판정

| WARN | 값 | 판정 |
|---|---:|---|
| 입력 총 운동량 | `1.636791e22 kg m/s` | 물리적으로 무시 가능. `M_total≈6.077e24 kg`, `v_rel=5228.17 m/s` 기준 상대 크기 `5.15e-7` |
| 결합 후 총 운동량 | `2.985958e17 kg m/s` | 물리적으로 무시 가능. 등가 속도 `4.9e-8 m/s`, 상대 크기 `9.4e-12` |
| 미승인 충돌 기하 | B/v_c/t/R99 | 설계 가정이며 아직 공식 승인 아님 |

입력 총 운동량은 두 T10 정착 산출물의 잔류 COM 속도가 완전히 상쇄되지 않은 것이다. 변환기는 각 천체의 COM 속도를 제거한 뒤 설계 벌크 속도를 넣으므로, 이 값은 결합 파일의 물리 배치에 사용되지 않는다. 결합 후 운동량은 float32 반올림 수준이다.

현재 WARN 기준은 절대값(`1e-6 × 질량 합`, `1e-6 × |p_before|`)이라 물리적 의미가 약하다. 다음 상대 기준을 **제안**하지만 아직 적용하지 않는다.

```
|p| / (M_total * v_rel) < 1e-6
```

이 기준이면 입력 `5.15e-7`, 출력 `9.4e-12`로 둘 다 통과한다. 적용하려면 별도 승인이 필요하다.

### 11.5 판정

- **DRY-RUN 기술 검증: 통과.** FAIL=0, 출력 HDF5 미생성, T10 원본 불변.
- **T4 전체: CONDITIONAL PASS 유지.** 실제 결합 HDF5 생성과 SWIFT 충돌 계산은 아직 승인되지 않았다.
- 다음 단계는 사용자의 물리조건 승인(B=45°, v_c=1 v_esc, t=3600 s, R99)과 결합 HDF5 생성 승인이다.
### 11.6 반경 감도 감사 연결
R50/R90/R99/Rmax 실제 JSON 요약과 독립 이체 적분 결과는 [T4_RADIUS_SENSITIVITY_AUDIT.md](T4_RADIUS_SENSITIVITY_AUDIT.md)에 기록했다. 네 모드 모두 접촉각 44.9993–44.9994°, v_c/v_esc 0.999995, 접촉시간 3,599.969–3,599.971초로 일관됐고, R99는 E-049와 접촉시간 0.002초·접촉각 0.0000004°·근점 0.001 km 이내로 일치했다. Rmax/R99 차이는 접촉거리 +0.236%에 불과하며, 외곽 중첩 상한은 R50 36.8%, R90 2.75%, R99 0.236%, Rmax 0이다. 당시 판정은 **R99 권고 확정 가능(조건부)**이었고, 후속 E-053에서 외곽 1% boundness와 SmoothingLength 비교를 완료해 **A. R99 공식 기준 채택 권고**로 확정했다.
### 11.7 R99 외곽 감사 연결
R99 확정 전 외곽 1% 입자와 SmoothingLength를 조사하는 읽기 전용 감사를 WSL에서 완료했다. 상세 내용은 [T4_R99_BOUNDARY_AUDIT.md](T4_R99_BOUNDARY_AUDIT.md), 실행 기록은 E-053에 있다. 스크립트 `GPT/scripts/t4_r99_boundary_audit.py`(커밋 `35a119073`, SHA-256 `517b8d23…`)는 T10 원본을 수정하지 않았고, 실행 전후 SHA-256이 동일했다.

- Target 외곽 `r>R99`: 1,011입자(0.9997%), 질량 5.284058e22 kg(0.9997%), 두께 9.558 km, 외곽/전체 밀도 비 0.710, bound 1.000, 22.64 km/h_outer median 0.0719, h/nn median 2.174.
- Impactor 외곽 `r>R99`: 171입자(0.9944%), 질량 7.872094e21 kg(0.9945%), 두께 13.080 km, 외곽/전체 밀도 비 0.902, bound 1.000, 22.64 km/h_outer median 0.0745, h/nn median 1.362.
- Low-density candidate 0, SplitCounts nonzero 0. 외곽 1%는 저밀도 fluff/collar가 아니라 bound·고밀도 외곽 껍질이다.
- 22.64 km 겹침의 lens 질량 상한은 target 1.1–1.6e19 kg, impactor 1.1–1.2e19 kg으로 총질량의 10^-6–10^-5 수준이다.
- 판정: **A. R99 공식 기준 채택 권고.** T4는 CONDITIONAL PASS 유지. 실제 결합 HDF5 생성·SWIFT 충돌 계산은 사용자 별도 승인.

### 11.8 실제 결합 HDF5 생성·독립 검증 연결
11.5의 “실제 결합 HDF5 생성 미승인”은 당시 DRY-RUN 시점의 기록이다. 이후 2026-12-02 14:54 사용자 승인에 따라 R99, B=45°, v_c=1.0 v_esc, t=3600 s로 실제 결합 HDF5를 생성하고 독립 검증했다.

- 출력: `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_combined_r99.hdf5`
- 크기: 5,586,659 B
- SHA-256: `af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28`
- STEP 3: `WRITTEN`, N=118,327, 총질량 6.07707027991637 code
- STEP 4: **PASS=42 FAIL=0 WARN=2, status=PASS**
- 입력 SHA-256 전후 동일
- WARN: `RuntimePars/PeriodicBoundariesOn` 없음, `ProgenitorParticleIDs` 전역 중복 17,196개(설계상 보존)
- 상세: [T4_COMBINED_IC_BUILD.md](T4_COMBINED_IC_BUILD.md)

T4는 여전히 **CONDITIONAL PASS**다. T4 YAML 확정, SWIFT 충돌 계산, T4 완료, T5 이후 착수는 별도 승인 전 금지다.
