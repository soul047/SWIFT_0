# T4 R99 외곽 1% 및 SmoothingLength 감사

- 작성: Manus
- 작성일: 2026-12-02
- 상태: **WSL 읽기 전용 실행 대기.** 아래 표의 `PENDING`은 실제 HDF5 출력 전까지 추정하지 않는다.
- 목적: R99를 T4 공식 충돌 반경 기준으로 확정하기 전에, R99 바깥 1% 입자의 물리적 성격과 22.64 km 외곽 중첩이 SPH smoothing length와 어떤 관계인지 확인한다.
- 제약: T10 원본 HDF5 수정 금지, 결합 HDF5 생성 금지, `--write` 금지, SWIFT 실행 금지, T4 YAML 확정 금지, T4 완료 처리 금지, T5 이후 착수 금지. 실행 전후 SHA-256을 비교한다.
- 현재 T4 상태: **CONDITIONAL PASS 유지.**

---

## 1. 입력과 실행 명령

### 1.1 입력

| 천체 | 경로 |
|---|---|
| Target | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5` |
| Impactor | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5` |

### 1.2 스크립트

- `GPT/scripts/t4_r99_boundary_audit.py`
- 커밋 `35a119073`
- SHA-256 `517b8d234a9fb3dab19e3513da627b0f02a7b1ee18a754ff03470afb2654fc62`
- 버전 `2026-12-02.3`. 최초 실행에서 SWIFT Header의 `Code`가 bytes여서 `json.dump`가 실패했고, bytes/bytes 배열을 UTF-8 문자열로 변환하도록 수정했다. 이어 point-mass boundness에서 `r_km`를 m로 환산하지 않아 에너지가 1000배 과대 계산된 단위 버그를 수정했다. Bound fraction과 판정은 변하지 않지만 절대 에너지 값은 수정본으로 재산출한다. 합성 HDF5로 재현 테스트 통과.
- 읽기 전용. `h5py.File(path, "r")`만 사용하며 HDF5를 쓰지 않는다.
- 출력 JSON: `/tmp/t4_r99_boundary_audit.json`

### 1.3 WSL 실행 명령 (1개)

```bash
cd /home/soulm && \
curl -fsSL -o /tmp/t4_r99_boundary_audit.py \
  https://raw.githubusercontent.com/soul047/SWIFT_0/35a119073ec66779fed3146ed7e001dd0b93be70/GPT/scripts/t4_r99_boundary_audit.py && \
echo "517b8d234a9fb3dab19e3513da627b0f02a7b1ee18a754ff03470afb2654fc62  /tmp/t4_r99_boundary_audit.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /tmp/t4_r99_boundary_audit.py \
  --target /home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5 \
  --impactor /home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5 \
  --json-out /tmp/t4_r99_boundary_audit.json && \
echo "=== JSON ===" && cat /tmp/t4_r99_boundary_audit.json
```

성공 예상 출력:

- `==== T4 R99 BOUNDARY AUDIT ====`
- Target/Impactor별 `SHA same: True`, `R50/R90/R99/Rmax`, `outer r>R99`, `h all/outer`, `overlap/h`, `nearest-neighbor`, `directional`
- `Wrote JSON: /tmp/t4_r99_boundary_audit.json`
- `Input SHA-256 unchanged: True`
- `=== JSON ===` 뒤 전체 JSON

실패 시:

- SHA-256 검증 실패 → 실행 중단, 오류 전문 보고.
- `h5py`/`numpy`/`scipy` import 실패 → venv 경로 확인. WSL venv에는 T9 사전검증에서 h5py 3.16.0, numpy 2.5.5, scipy 1.18.1이 확인됐다.
- `missing required dataset` → T10 HDF5 필드 목록과 오류를 그대로 보고. 임의로 필드를 만들지 않는다.
- `Input SHA-256 unchanged: False` → 즉시 중단하고 원본 보존 상태를 보고.

---

## 2. 조사 방법

### 2.1 단위 변환

HDF5 `/Units`의 `U_L`(cm), `U_M`(g), `U_t`(s)를 사용한다.

```text
x_km      = x_code * U_L / 1e5
v_m_s     = v_code * U_L / U_t / 100
m_kg      = m_code * U_M / 1000
rho_kg_m3 = rho_code * U_M / U_L^3 * 1000
h_km      = h_code * U_L / 1e5
Phi_J_kg  = Phi_code * (U_L/U_t)^2 * 1e-4
u_J_kg    = u_code * (U_L/U_t)^2 * 1e-4
```

`Densities`는 SWIFT 코드 단위(g/cm³ 계열)로 가정한다. 실제 HDF5 값이 비정상적으로 크거나 작으면 단위 가정을 재검토한다.

### 2.2 R50/R90/R99/Rmax

`t4_build_combined_ic.py`와 동일한 정의를 사용한다.

- 질량 가중 COM `x_com = Σ m_i x_i / Σ m_i`
- `r_i = |x_i - x_com|`
- `r` 오름차순 정렬, 질량 누적 `cum`
- R99 = `cum >= 0.99 M_total`을 처음 만족하는 입자의 `r`
- Rmax = 최대 `r` (단일 최외곽 입자)

### 2.3 외곽 1%의 정의

- 기본: `r > R99` (R99 경계 입자는 제외).
- 비교용: `r >= R99` (경계 포함).
- 보고: 입자 수, 수 비율, 총질량, 질량 비율, 반경 범위, 두께.

입자 질량이 균일하지 않으면 `r > R99`의 질량 비율은 정확히 1%가 아닐 수 있다. 이를 숨기지 않고 `mass_fraction`으로 그대로 보고한다.

### 2.4 Gravitational boundness

두 가지 정의를 함께 보고한다.

**Primary: HDF5 Potentials 기반**

```text
v_rel = v_i - v_com
E_spec = 0.5 |v_rel|^2 + Phi_i
bound = (E_spec < 0)
```

- `Phi`는 HDF5 `Potentials`를 J/kg로 변환한 값이다.
- 이는 **중력적 boundness만** 나타낸다. 내부에너지, 압력 지원, 수치적 바닥은 포함하지 않는다.
- `Potentials`가 양수이면 부호 규약이 다를 수 있으므로 `phi_median_sign`을 함께 보고한다.

**Secondary: 구형 근사**

```text
M_enc(<r) = 누적 질량
E_pm = 0.5 |v_rel|^2 - G M_enc(<r) / r
bound_pm = (E_pm < 0)
```

- `G = 6.67430e-11`.
- 비구형 천체에서는 근사다. Primary와 Secondary의 bound mass fraction이 크게 다르면 불확실성으로 기록한다.

### 2.5 SEAGen collar / 경계 입자

HDF5 필드에는 **직접적인 collar flag가 없다.** 따라서 다음을 구분해 보고한다.

- `direct_collar_flag`: `NOT_AVAILABLE`
- `ProgenitorParticleIDs`: `ParticleIDs`와 일치하는 비율, 고유 ID 수, 범위
- `SplitCounts`: 0이 아닌 입자 수(전체/외곽), 최댓값
- `SplitTrees`: dataset/group 구조
- `low_density_candidate`: 외곽 밀도가 전체 중앙값의 1% 미만인 입자 수와 질량 비율. 이는 **fluff 후보 heuristic**이며 collar 판정이 아니다.
- `radial_profile`: 0.9 R99부터 Rmax까지 20개 bin의 입자 수, 질량, 밀도 중앙값, h 중앙값, bound mass fraction.

### 2.6 SmoothingLength

- 전체 입자와 외곽 입자 각각에 대해 min, median, p90, p95, p99, max를 km로 보고한다.
- 22.64 km / h_median, /h_p90, /h_p99, /h_max를 전체와 외곽에 대해 계산한다.
- 천체별 R99–Rmax 중첩(`Rmax - R99`)에 대해서도 같은 비율을 계산한다. Target은 9.56 km, impactor는 13.08 km가 예상된다.

### 2.7 국소 입자 간격

- 외곽 입자에 대해 SciPy `cKDTree`로 최근접 이웃 거리를 계산한다.
- `h_i / nn_i`의 분포를 보고한다.
- SciPy가 없으면 `NOT_AVAILABLE`로 남기고, 평균 h만으로 대체하지 않는다.

### 2.8 접촉 방향

E-049 R99 접촉 위치 `(7,080,105.59, 6,498,240.43, 0) m`를 정규화한 방향 `(0.737, 0.676, 0)`을 사용한다. Target은 `+dir`, impactor는 `-dir` 기준으로 다음을 비교한다.

- Forward: `cos(angle) > 0.5` (접촉 방향 60° 이내)
- Backward: `cos(angle) < -0.5`
- 각각의 입자 수, 외곽 질량 비율, 밀도 중앙값, h 중앙값, bound mass fraction

이 방향은 R50/R90/Rmax에서는 근사다. R99 E-049 기준의 대표 방향으로만 사용한다.

---

## 3. 외곽 1% 입자 분석표 (PENDING)

### 3.1 Target

| 항목 | 값 |
|---|---:|
| 전체 입자 수 | PENDING |
| R99 (km) | PENDING |
| Rmax (km) | PENDING |
| 외곽 입자 수 (`r > R99`) | PENDING |
| 외곽 입자 수 비율 | PENDING |
| 외곽 총질량 (kg) | PENDING |
| 외곽 질량 비율 | PENDING |
| 외곽 반경 범위 (km) | PENDING |
| 외곽 두께 Rmax−R99 (km) | PENDING |
| 밀도 min / median / mean / max (kg/m³) | PENDING |
| 외곽/전체 밀도 중앙값 비 | PENDING |
| MaterialID 분포 | PENDING |
| ParticleID 범위 / 고유 수 | PENDING |
| 속도 median / p90 / max (m/s) | PENDING |
| radial velocity median (m/s) | PENDING |
| tangential velocity median (m/s) | PENDING |
| bound mass fraction (Potentials) | PENDING |
| bound mass fraction (구형 근사) | PENDING |
| `Potentials` median sign | PENDING |
| `SplitCounts` nonzero 외곽 | PENDING |
| `ProgenitorParticleIDs` = `ParticleIDs` 비율 | PENDING |
| low-density candidate 수 / 외곽 질량 비 | PENDING |
| collar 직접 flag | NOT_AVAILABLE |

### 3.2 Impactor

| 항목 | 값 |
|---|---:|
| 전체 입자 수 | PENDING |
| R99 (km) | PENDING |
| Rmax (km) | PENDING |
| 외곽 입자 수 (`r > R99`) | PENDING |
| 외곽 입자 수 비율 | PENDING |
| 외곽 총질량 (kg) | PENDING |
| 외곽 질량 비율 | PENDING |
| 외곽 반경 범위 (km) | PENDING |
| 외곽 두께 Rmax−R99 (km) | PENDING |
| 밀도 min / median / mean / max (kg/m³) | PENDING |
| 외곽/전체 밀도 중앙값 비 | PENDING |
| MaterialID 분포 | PENDING |
| ParticleID 범위 / 고유 수 | PENDING |
| 속도 median / p90 / max (m/s) | PENDING |
| radial velocity median (m/s) | PENDING |
| tangential velocity median (m/s) | PENDING |
| bound mass fraction (Potentials) | PENDING |
| bound mass fraction (구형 근사) | PENDING |
| `Potentials` median sign | PENDING |
| `SplitCounts` nonzero 외곽 | PENDING |
| `ProgenitorParticleIDs` = `ParticleIDs` 비율 | PENDING |
| low-density candidate 수 / 외곽 질량 비 | PENDING |
| collar 직접 flag | NOT_AVAILABLE |

---

## 4. SmoothingLength 통계 (PENDING)

### 4.1 Target

| 통계 | 전체 입자 (km) | 외곽 입자 (km) |
|---|---:|---:|
| min | PENDING | PENDING |
| median | PENDING | PENDING |
| p90 | PENDING | PENDING |
| p95 | PENDING | PENDING |
| p99 | PENDING | PENDING |
| max | PENDING | PENDING |

| 비율 | 전체 h | 외곽 h |
|---|---:|---:|
| 22.64 km / h_median | PENDING | PENDING |
| 22.64 km / h_p90 | PENDING | PENDING |
| 22.64 km / h_p99 | PENDING | PENDING |
| 22.64 km / h_max | PENDING | PENDING |
| 9.56 km / h_median | PENDING | PENDING |
| 9.56 km / h_p90 | PENDING | PENDING |
| 9.56 km / h_p99 | PENDING | PENDING |
| 9.56 km / h_max | PENDING | PENDING |
| nearest-neighbor median (km) | — | PENDING |
| h/nn median | — | PENDING |

### 4.2 Impactor

| 통계 | 전체 입자 (km) | 외곽 입자 (km) |
|---|---:|---:|
| min | PENDING | PENDING |
| median | PENDING | PENDING |
| p90 | PENDING | PENDING |
| p95 | PENDING | PENDING |
| p99 | PENDING | PENDING |
| max | PENDING | PENDING |

| 비율 | 전체 h | 외곽 h |
|---|---:|---:|
| 22.64 km / h_median | PENDING | PENDING |
| 22.64 km / h_p90 | PENDING | PENDING |
| 22.64 km / h_p99 | PENDING | PENDING |
| 22.64 km / h_max | PENDING | PENDING |
| 13.08 km / h_median | PENDING | PENDING |
| 13.08 km / h_p90 | PENDING | PENDING |
| 13.08 km / h_p99 | PENDING | PENDING |
| 13.08 km / h_max | PENDING | PENDING |
| nearest-neighbor median (km) | — | PENDING |
| h/nn median | — | PENDING |

---

## 5. 접촉 방향 외곽 분석 (PENDING)

| 천체 | 구간 | 입자 수 | 외곽 질량 비 | 밀도 중앙값 | h 중앙값 | bound mass fraction |
|---|---|---:|---:|---:|---:|---:|
| Target | Forward (`cos>0.5`) | PENDING | PENDING | PENDING | PENDING | PENDING |
| Target | Backward (`cos<-0.5`) | PENDING | PENDING | PENDING | PENDING | PENDING |
| Impactor | Forward (`cos>0.5`) | PENDING | PENDING | PENDING | PENDING | PENDING |
| Impactor | Backward (`cos<-0.5`) | PENDING | PENDING | PENDING | PENDING | PENDING |

---

## 6. 판정 기준 (제안, 아직 적용하지 않음)

아래 기준은 실제 출력 전에 미리 정의한 **제안**이다. 사용자 승인 없이 공식 합격 기준으로 기록하지 않는다. 수치는 물리적 근거와 함께 제안하며, 출력 후 필요하면 조정 사유를 기록한다.

### 6.1 R99 공식 채택 권고 (A)

다음을 모두 만족할 때:

1. 외곽 1% 질량 비율이 약 0.5–1.5% 범위에 있어, R99 정의와 실제 외곽 집합이 일관된다.
2. 외곽 입자의 bound mass fraction(Potentials)이 0.9 이상이다. 즉 외곽 1%가 중력적으로 결합된 물질이다.
3. 외곽 밀도 중앙값이 전체 중앙값의 1% 이상이다. 즉 극단적인 수치적 fluff가 아니다.
4. 22.64 km / h_median이 1 이하이고, 22.64 km / h_p90도 1 이하이다. 즉 중첩이 smoothing length보다 작다.
5. `SplitCounts` nonzero 외곽이 0이고, `ProgenitorParticleIDs` 이상이 없다.
6. h/nn 중앙값이 0.5–3 범위에 있어, h와 국소 입자 간격이 정상 SPH 관계에 있다.

### 6.2 R99 채택 가능하지만 추가 물리 검증 필요 (B)

다음 중 하나 이상:

- 외곽 bound mass fraction이 0.5–0.9.
- 외곽 밀도 중앙값이 전체의 0.1–1%.
- 22.64 km / h_median이 1–2.
- h/nn 중앙값이 0.3–0.5 또는 3–5.
- collar proxy 이상이 일부 있으나 질량 비중이 작음.
- Potentials와 구형 근사의 bound fraction이 0.2 이상 차이.

### 6.3 Rmax로 변경 권고 (C)

다음 중 하나 이상:

- 외곽 bound mass fraction이 0.5 미만.
- 외곽 밀도 중앙값이 전체의 0.1% 미만이고, low-density candidate가 외곽 질량의 50% 이상.
- 22.64 km / h_median이 2 초과.
- `SplitCounts` nonzero 외곽이 외곽 질량의 10% 이상이거나, collar 오염이 명확.
- Potentials 부호가 양수로 나와 boundness 판정 자체가 신뢰할 수 없음.

Rmax를 선택하면 외곽 중첩은 0이 되지만, 단일 최외곽 입자 의존성은 남는다. Rmax 선택 시에도 그 입자의 boundness와 h를 함께 기록해야 한다.

---

## 7. 과학적 불확실성

1. **Potentials의 범위.** T10 HDF5의 `Potentials`가 해당 천체의 self-gravity만 포함하는지, 주변 물질/주기 경계의 영향을 포함하는지 이번 감사만으로 확정할 수 없다. `Potentials`와 구형 근사의 차이를 함께 기록해 불확실성을 드러낸다.
2. **압력 지원.** Gravitational boundness는 내부에너지·압력 지원을 포함하지 않는다. 외곽 입자가 gravitationally unbound여도 압력으로 천체에 붙어 있을 수 있다. 따라서 "unbound = fluff"로 단정하지 않는다.
3. **Collar 직접 flag 부재.** `ProgenitorParticleIDs`, `SplitCounts`, `SplitTrees`는 collar membership의 직접 증거가 아니다. `low_density_candidate`도 heuristic이다.
4. **구형 중첩 상한.** 22.64 km는 `Rmax_t + Rmax_i - (R99_t + R99_i)`의 구형 상한이다. 실제 접촉 방향에서의 국소 중첩은 이보다 작거나 클 수 있다. 접촉 방향 분석은 E-049 R99 방향의 근사다.
5. **T10 스냅샷과 T4 초기조건의 차이.** T10 최종 스냅샷은 settling 후 상태다. T4 결합 IC는 이 상태를 그대로 변환하지만, 시간 진화·경계 효과가 외곽 입자에 남아 있을 수 있다.
6. **R99/Rmax 차이의 비선형성.** 접촉거리 차이는 0.236%로 작지만, giant impact 결과는 비선형이다. 45° 충돌은 grazing 경계에서 멀지만, 저해상도 R99 vs Rmax 비교 없이 "결과 차이 0"이라고 단정하지 않는다.

---

## 8. 최종 권고 (PENDING)

실제 WSL JSON 출력 후 다음 형식으로 채운다.

- **판정:** A / B / C 중 하나.
- **근거:** 외곽 질량 비, bound fraction, density ratio, 22.64 km/h 비율, h/nn, collar proxy.
- **반대 의견:** Rmax 또는 R90을 선택해야 하는 이유.
- **남은 검증:** 실제 접촉 방향 국소 중첩, 저해상도 R99 vs Rmax 비교, Potentials 범위 확인.
- **T4 상태:** CONDITIONAL PASS 유지. 실제 결합 HDF5 생성·SWIFT 실행은 사용자 별도 승인.

---

## 9. 실행 후 기록 절차

1. 사용자가 위 1.3절 명령을 WSL에서 실행한다.
2. stdout 요약과 `/tmp/t4_r99_boundary_audit.json`을 Manus에 전달한다.
3. Manus가 3–5절의 PENDING 표를 실제 값으로 채운다.
4. 6절 제안 기준과 대조해 A/B/C를 판정한다.
5. `EXECUTION_LOG.md`에 E-053으로 기록하고, T4 티켓·PROJECT_STATUS·기존 T4 문서에 연결한다.
6. Git 커밋·푸시 후 고정 커밋 URL과 SHA-256을 보고한다.

이 감사는 읽기 전용이며, 실제 결합 HDF5 생성·SWIFT 충돌 계산·T10 원본 수정을 포함하지 않는다.
