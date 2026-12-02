# T4 반경 민감도 비교 — R50/R90/R99/Rmax

- 작성: Manus (2026-12-02)
- 상태: **분석 도구·절차 준비 완료, 실제 JSON 수치 입력 대기**
- 원칙: 읽기 전용. 결합 HDF5 생성, YAML 확정, SWIFT 실행, T4 완료 처리를 하지 않는다.
- 관련: T4_ACTUAL_DRYRUN.md, T4_CONVERSION_PLAN.md, T4.md, E-050

## 1. 목적

T4 충돌 초기조건에서 target과 impactor의 유효 반경을 R50, R90, R99, Rmax 중 무엇으로 선택할지 비교한다. 반경 선택은 접촉 거리, 탈출속도, 초기 분리거리, 접촉 시간, 충돌각에 직접 영향을 준다.

이 비교는 **물리조건 승인 전 검토**이며, 어떤 반경도 아직 공식 조건이 아니다.

## 2. 입력

사용자가 WSL에서 생성한 네 개의 변환 DRY-RUN JSON:

```
/tmp/T4_RADIUS_COMPARE.sc1gw5/r50.json
/tmp/T4_RADIUS_COMPARE.sc1gw5/r90.json
/tmp/T4_RADIUS_COMPARE.sc1gw5/r99.json
/tmp/T4_RADIUS_COMPARE.sc1gw5/rmax.json
```

각 JSON은 `GPT/scripts/t4_build_combined_ic.py`의 보고서다. 다음 키를 사용한다.

| JSON 키 | 의미 |
|---|---|
| `radii_code.target.r_enclosing` | target의 선택 반경(코드 단위) |
| `radii_code.impactor.r_enclosing` | impactor의 선택 반경(코드 단위) |
| `radii_code.*.r_max` | 외곽 최대 반경(코드 단위) |
| `mass_target_code`, `mass_impactor_code` | 질량(코드 단위) |
| `units` | `U_L`, `U_M`, `U_t` |
| `geometry_code` | COM 계 배치 위치·벌크 속도(코드 단위) |
| `geometry_assumptions_unconfirmed` | 설계 B, v_c/v_esc, t, radius_mode |

원본 T10 HDF5는 다시 읽지 않는다. JSON에 기록된 값만 사용한다.

## 3. 계산식

코드 단위를 SI로 바꾼다.

```
R = r_code * U_L / 100            [m]
M = mass_code * U_M / 1000        [kg]
r_c = R_target + R_impactor       [m]
v_esc = sqrt(2 G (M_t + M_i) / r_c)
r0 = |x_i - x_t|
v_rel = |v_i - v_t|
```

`G = 6.67430e-11`을 사용한다. 이는 `t4_actual_dryrun.py`와 같은 값이다. WoMa는 `6.67408e-11`을 쓰므로 접촉 시간에 약 `3.3e-5` 상대차가 생길 수 있다.

접촉 기하:

```
h = |r × v|
eps = 0.5 v_rel^2 - mu / r0
e = |v × h / mu - r / r0|
r_p = h^2 / (mu (1 + e))
v_contact = sqrt(2 (eps + mu / r_c))
b_contact = h / v_contact
B_contact = asin(b_contact / r_c)
contact_possible = (r_p <= r_c and v_contact 유한)
```

접촉 시간은 `scipy.integrate.solve_ivp`의 `|r| = r_c` 이벤트로 계산한다. SciPy가 없으면 자체 적응형 RK4로 계산한다.

## 4. 실행 명령

```bash
cd /tmp && \
curl -fsSL -o t4_radius_report.py https://raw.githubusercontent.com/soul047/SWIFT_0/3eeeafca9d49ce8077de727052e257d282bbf15a/GPT/scripts/t4_radius_report.py && \
echo "ab9f9a1f4bc9a335a73542d3463bdb3b39b454554184d9c964e27e37d84c97d0  t4_radius_report.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /tmp/t4_radius_report.py /tmp/T4_RADIUS_COMPARE.sc1gw5 \
  --json-out /tmp/t4_radius_summary.json
```

스크립트는 JSON만 읽고 아무 파일도 수정하지 않는다. `--json-out`은 분석 요약을 새 파일로 쓰는 선택 사항이다.

## 5. 결과 표 (2026-12-02 실제값)

사용자 JSON 요약과 독립 이체 적분(WoMa 재구성 + DOP853, G=6.67430) 결과다. 상세 계산과 E-049 대조는 [T4_RADIUS_SENSITIVITY_AUDIT.md](T4_RADIUS_SENSITIVITY_AUDIT.md)에 기록했다.

| 항목 | R50 | R90 | R99 | Rmax |
|---|---:|---:|---:|---:|
| Target 반경 (km) | 4,433.31 | 5,949.90 | 6,178.42 | 6,187.98 |
| Impactor 반경 (km) | 2,608.42 | 3,425.26 | 3,431.73 | 3,444.81 |
| 접촉거리 (km) | 7,041.73 | 9,375.16 | 9,610.15 | 9,632.79 |
| 탈출속도 (m/s) | 10,732.998 | 9,301.883 | 9,187.452 | 9,176.649 |
| 초기 분리거리 (km) | 28,802.005 | 29,584.161 | 29,676.697 | 29,685.733 |
| 초기 `b/rc` | 1.430068 | 1.256103 | 1.242590 | 1.241317 |
| 초기 상대속도 (m/s) | 5,306.937 | 5,236.314 | 5,228.144 | 5,227.348 |
| 접촉 `b/rc` | 0.707098 | 0.707098 | 0.707098 | 0.707098 |
| 접촉 B (deg) | 44.999287 | 44.999355 | 44.999361 | 44.999362 |
| 예상 접촉시간 (s) | 3,599.9706 | 3,599.9686 | 3,599.9713 | 3,599.9713 |
| 근점거리 (km) | 3,520.763 | 4,687.450 | 4,804.942 | 4,816.262 |

| 항목 | R50 | R90 | R99 | Rmax |
|---|---:|---:|---:|---:|
| Target rmax (km) | 6,187.98 | 6,187.98 | 6,187.98 | 6,187.98 |
| Impactor rmax (km) | 3,444.81 | 3,444.81 | 3,444.81 | 3,444.81 |
| rmax/R99 target | 1.001547 | 1.001547 | 1.001547 | 1.001547 |
| rmax/R99 impactor | 1.003811 | 1.003811 | 1.003811 | 1.003811 |
| 질량 target (M⊕) | 0.8850 | 0.8850 | 0.8850 | 0.8850 |
| 질량 impactor (M⊕) | 0.1325 | 0.1325 | 0.1325 | 0.1325 |
| 접촉 가능 | True | True | True | True |

## 6. 해석 규칙

- **B와 접촉시간은 독립 검증이 아니다.** 네 모드는 모두 WoMa에 `B=45°`, `v_c=1 v_esc`, `t=3600 s`를 넣어 생성된다. 따라서 네 모드 모두 B≈45°, t≈3600 s가 나오는 것은 정상이며, 반경 선택을 구분하는 지표가 아니다.
- 단, [T4_RADIUS_SENSITIVITY_AUDIT.md](T4_RADIUS_SENSITIVITY_AUDIT.md) 4.4절의 교차검증은 표의 `r0`·`v_rel`만으로 `r(3600)=r_c`가 되는 `b0`를 풀어 B와 v_c를 입력으로 넣지 않는다. 이 교차검증이 45°/1.000 v_esc를 재현하면 기하 일관성의 독립 근거가 된다.
- 실제 차이는 **R, r_c, v_esc, r0, v_rel, b0/rc**에서 나온다.
- `b_c/rc`는 네 모드 모두 약 0.7071이어야 한다. 하나라도 벗어나면 변환·기하 계산 오류다.
- `v_contact/v_esc`는 약 1.0이어야 한다. 포물선 궤도 조건이다.
- `r_p <= r_c`여야 접촉 가능하다.
- `rmax/R99`가 1에 가까우면 외곽 입자 민감도가 작다. 1보다 크면 R99가 외곽 질량을 일부 제외한다는 뜻이다.
- `R50`은 질량 중심부만 포함하므로 접촉 거리와 탈출속도를 과소평가할 수 있다.
- `Rmax`는 외곽 입자 하나에 민감해 접촉 거리와 탈출속도를 과대평가할 수 있다.
- `R99`는 외곽 1% 질량을 제외하는 절충안이다. T2의 `45.05° / 1.0008 v_esc / 3601.5 s` 설계 영역과 비교한다.

## 7. 판정 원칙

이 비교만으로 R99를 공식 승인하지 않는다. 다음 조건을 함께 만족할 때 승인 후보로 올린다.

1. 네 모드 모두 `b_c/rc≈0.7071`, `B≈45°`, `t≈3600 s`, `contact_possible=True`.
2. R99의 `r0`가 BoxSize와 계산 비용 측면에서 합리적이다.
3. R99의 `v_esc`가 T2 설계 영역과 크게 벗어나지 않는다.
4. Rmax/R99 차이가 물리적으로 설명 가능하다.
5. R50/R90/R99/Rmax 중 하나를 선택할 근거가 수치로 제시된다.

최종 승인은 사용자 몫이며, 승인 전에는 결합 HDF5 생성과 SWIFT 실행을 하지 않는다.

## 8. 실제 감사 결과 (2026-12-02)
R50/R90/R99/Rmax의 실제 JSON 요약과 독립 이체 궤도 적분 결과는 [T4_RADIUS_SENSITIVITY_AUDIT.md](T4_RADIUS_SENSITIVITY_AUDIT.md)에 기록했다. 핵심은 다음과 같다.
- 네 모드 모두 접촉각 44.9993–44.9994°, 접촉속도/탈출속도 0.999995, 접촉시간 3,599.969–3,599.971초로 일관됐다. `r_p/r_c=0.499986`은 포물선·45°의 해석값 0.5와 일치한다.
- R99는 E-049 실제값과 접촉시간 0.002초, 접촉각 0.0000004°, 근점 0.001 km 이내로 일치했다.
- Rmax/R99 차이는 접촉거리 +22.64 km(+0.236%), 초기 분리거리 +9.04 km(+0.030%), 접촉시간·각도·속도비는 사실상 0이다.
- Rmax 합 기준 외곽 중첩 상한은 R50 2,591 km(36.8%), R90 258 km(2.75%), R99 22.64 km(0.236%), Rmax 0 km다. R50/R90은 최초 접촉 초기조건으로 부적합하다.
- 판정: **R99 권고 확정 가능(조건부).** 외곽 1% 입자의 boundness와 22.64 km 중첩 대 SmoothingLength 비교가 남은 조건이다. T4는 CONDITIONAL PASS 유지.
