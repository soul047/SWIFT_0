# T4 R99 외곽 1% 및 SmoothingLength 감사

- 작성: Manus
- 작성일: 2026-12-02
- 상태: **읽기 전용 감사 완료**
- 최종 판정: **A. R99 공식 기준 채택 권고**
- T4 상태: **CONDITIONAL PASS 유지.** 실제 결합 HDF5 생성·T4 YAML 확정·SWIFT 충돌 계산·T4 완료·T5 이후 착수는 사용자 별도 승인 전 금지.
- 목적: R99 바깥 1% 입자의 물리적 성격과 22.64 km 외곽 중첩이 SPH smoothing length와 어떤 관계인지 확인하고, R99/Rmax 중 T4 v1 기준을 결정한다.
- 제약: T10 원본 HDF5 수정 금지, 결합 HDF5 생성 금지, `--write` 금지, SWIFT 실행 금지. 실행 전후 원본 SHA-256을 비교했다.

---

## 1. 실행 증거

### 1.1 입력과 스크립트

| 항목 | 값 |
|---|---|
| Target | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5` |
| Impactor | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5` |
| 스크립트 | `GPT/scripts/t4_r99_boundary_audit.py` |
| 스크립트 커밋 | `35a119073ec66779fed3146ed7e001dd0b93be70` |
| 스크립트 SHA-256 | `517b8d234a9fb3dab19e3513da627b0f02a7b1ee18a754ff03470afb2654fc62` |
| 스크립트 버전 | `2026-12-02.3` |
| 실행 방식 | WSL venv Python, `h5py.File(path, "r")` 읽기 전용 |
| 출력 JSON | `/tmp/t4_r99_boundary_audit.json` |

### 1.2 원본 SHA-256

| 천체 | 실행 전 | 실행 후 | 판정 |
|---|---|---|---|
| Target | `594d18919ea0cae8e5809b5ea18517a693f4377b479c5901b16ec3e5a29306ae` | 동일 | PASS |
| Impactor | `cc6c255ecdedc26827d4e15fe2a264ed06891822f19ad0713894e1e6f7062080` | 동일 | PASS |

전체 `inputs_sha_unchanged: true`. 읽기 전용 감사 중 원본 HDF5는 변경되지 않았다.

### 1.3 스크립트 수정 이력

1. 최초 실행에서 SWIFT Header의 `Code`가 bytes여서 `json.dump`가 실패했다. `bytes`/`np.bytes_` 및 bytes 배열을 UTF-8 문자열로 바꾸는 `clean()`/`py_scalar()` 수정 후 합성 HDF5로 재현 테스트했다.
2. 2차 실행에서 point-mass boundness가 `r_km`를 m로 환산하지 않아 E_pm이 1000배 과대 계산되는 단위 버그를 발견했다. `r_m = r_km * 1000`으로 수정했다. 이 수정은 bound fraction과 A/B/C 판정을 바꾸지 않는다.
3. 최종 실행에서 `version 2026-12-02.3`, `sha_unchanged True`, target/impactor point-mass E_pm 중앙값 `-5.6796e7`/`-1.5312e7` J/kg를 확인했다.

---

## 2. 조사 방법

### 2.1 단위 변환

HDF5 `/Units`의 `U_L`(cm), `U_M`(g), `U_t`(s)를 사용했다.

```text
x_km      = x_code * U_L / 1e5
v_m_s     = v_code * U_L / U_t / 100
m_kg      = m_code * U_M / 1000
rho_kg_m3 = rho_code * U_M / U_L^3 * 1000
h_km      = h_code * U_L / 1e5
Phi_J_kg  = Phi_code * (U_L/U_t)^2 * 1e-4
```

절대 밀도값은 SWIFT `Densities` 필드의 단위 규약에 의존한다. 이 감사에서는 **외곽/전체 밀도 비율**을 우선 사용했으며, 이 비율은 단위 변환에 무관하다.

### 2.2 R50/R90/R99/Rmax

`t4_build_combined_ic.py`와 동일한 질량 가중 정의를 사용했다.

- 질량 가중 COM `x_com = Σ m_i x_i / Σ m_i`
- `r_i = |x_i − x_com|`
- `r` 오름차순 정렬, 질량 누적 `cum`
- R99 = `cum >= 0.99 M_total`을 처음 만족하는 입자의 `r`
- Rmax = 최대 `r` (단일 최외곽 입자)

### 2.3 외곽 1%의 정의

- 기본: `r > R99` (R99 경계 입자는 제외)
- 비교용: `r >= R99` (경계 포함)
- 입자 질량이 균일하지 않으므로 `mass_fraction`을 그대로 보고했다.

### 2.4 Gravitational boundness

**Primary: HDF5 Potentials 기반**

```text
v_rel = v_i − v_com
E_spec = 0.5 |v_rel|^2 + Phi_i
bound = (E_spec < 0)
```

- `Phi`는 HDF5 `Potentials`를 J/kg로 변환한 값이다.
- 중력적 boundness만 나타내며 내부에너지·압력 지원·수치적 바닥은 포함하지 않는다.
- `Potentials` 부호 규약은 `phi_median_sign`으로 별도 확인했다.

**Secondary: 구형 근사**

```text
M_enc(<r) = 누적 질량
E_pm = 0.5 |v_rel|^2 − G M_enc(<r) / r
bound_pm = (E_pm < 0)
```

- `G = 6.67430e-11`.
- 비구형 천체에서는 근사다. Primary와 Secondary의 bound fraction이 크게 다르면 불확실성으로 기록한다.

### 2.5 SEAGen collar·경계 proxy

HDF5에는 직접적인 collar membership flag가 없다. 따라서 다음을 구분해 보고했다.

- `direct_collar_flag`: `NOT_AVAILABLE`
- `ProgenitorParticleIDs`: `ParticleIDs`와 일치하는 비율, 고유 ID 수, 범위
- `SplitCounts`: 0이 아닌 입자 수(전체/외곽), 최댓값
- `SplitTrees`: dataset/group 구조
- `low_density_candidate`: 외곽 밀도가 전체 중앙값의 1% 미만인 입자. 이는 fluff 후보 heuristic이며 collar 판정이 아니다.
- `radial_profile`: 0.9 R99부터 Rmax까지 20개 bin의 입자 수, 질량, 밀도 중앙값, h 중앙값, bound mass fraction.

SEAGen의 `collar`는 구면 위의 **위도 방향 영역**을 뜻하며, radial boundary를 뜻하지 않는다. SEAGen은 nested spherical shell에 입자를 배치하므로 radial profile의 빈 구간은 shell 이산화로 나타날 수 있다. 이 구분을 해석에 반영했다.

### 2.6 SmoothingLength와 국소 간격

- 전체 입자와 외곽 입자 각각 min, median, p90, p95, p99, max를 km로 계산했다.
- `22.64 km / h`와 천체별 `Rmax − R99` 중첩(`9.558 km`, `13.080 km`) / h를 계산했다.
- SciPy `cKDTree`로 외곽 입자의 최근접 이웃 거리 `nn`을 계산하고 `h/nn` 분포를 보고했다.

### 2.7 접촉 방향

E-049 R99 접촉 위치 `(7,080,105.59, 6,498,240.43, 0) m`를 정규화한 방향 `(0.737, 0.676, 0)`을 사용했다. Target은 `+dir`, impactor는 `−dir` 기준으로 Forward(`cos > 0.5`)와 Backward(`cos < −0.5`)를 비교했다.

---

## 3. 외곽 1% 입자 분석표

### 3.1 Target (원시지구)

| 항목 | 값 |
|---|---:|
| 전체 입자 수 | 101,131 |
| 전체 질량 | 5.285543e24 kg (0.885024 M⊕) |
| R50 | 4,433.307 km |
| R90 | 5,949.904 km |
| R99 | 6,178.419 km |
| Rmax | 6,187.977 km |
| 외곽 `r > R99` 입자 수 | 1,011 |
| 외곽 입자 수 비율 | 0.9997% |
| 외곽 총질량 | 5.284058e22 kg (0.008848 M⊕) |
| 외곽 질량 비율 | 0.9997% |
| 외곽 반경 범위 | 6,178.422–6,187.977 km |
| 외곽 두께 `Rmax − R99` | 9.558 km |
| 외곽 밀도 min / median / mean / max | 3,130.30 / 3,148.53 / 3,148.51 / 3,165.64 kg/m³ |
| 전체 밀도 중앙값 (도출) | 4,435.06 kg/m³ |
| 외곽/전체 밀도 중앙값 비 | 0.710 |
| MaterialID 분포 | 400: 1,011 |
| ParticleID 범위 / 고유 수 | 87,094–101,076 / 1,011 |
| 속도 median / p90 / max | 30.293 / 41.705 / 75.433 m/s |
| Radial velocity median | 24.559 m/s |
| Tangential velocity median | 16.593 m/s |
| Bound mass fraction (Potentials) | 1.000 |
| Bound mass fraction (point-mass) | 1.000 |
| `Potentials` median sign | negative |
| Potential E_spec median | −5.702169e7 J/kg |
| Point-mass E_pm median | −5.679636e7 J/kg |
| `SplitCounts` nonzero 외곽 | 0 (max 0) |
| `ProgenitorParticleIDs` = `ParticleIDs` | 1.000 (전체/외곽 모두) |
| Low-density candidate 수 / 외곽 질량 비 | 0 / 0.000 |
| Collar 직접 flag | `NOT_AVAILABLE` |

### 3.2 Impactor (테이아)

| 항목 | 값 |
|---|---:|
| 전체 입자 수 | 17,196 |
| 전체 질량 | 7.915274e23 kg (0.132535 M⊕) |
| R50 | 2,608.423 km |
| R90 | 3,425.259 km |
| R99 | 3,431.733 km |
| Rmax | 3,444.813 km |
| 외곽 `r > R99` 입자 수 | 171 |
| 외곽 입자 수 비율 | 0.9944% |
| 외곽 총질량 | 7.872094e21 kg (0.001318 M⊕) |
| 외곽 질량 비율 | 0.9945% |
| 외곽 반경 범위 | 3,431.768–3,444.813 km |
| 외곽 두께 `Rmax − R99` | 13.080 km |
| 외곽 밀도 min / median / mean / max | 3,081.64 / 3,089.75 / 3,089.66 / 3,096.96 kg/m³ |
| 전체 밀도 중앙값 (도출) | 3,424.84 kg/m³ |
| 외곽/전체 밀도 중앙값 비 | 0.902 |
| MaterialID 분포 | 400: 171 |
| ParticleID 범위 / 고유 수 | 12,374–17,114 / 171 |
| 속도 median / p90 / max | 26.981 / 31.670 / 40.908 m/s |
| Radial velocity median | 25.074 m/s |
| Tangential velocity median | 9.568 m/s |
| Bound mass fraction (Potentials) | 1.000 |
| Bound mass fraction (point-mass) | 1.000 |
| `Potentials` median sign | negative |
| Potential E_spec median | −1.533001e7 J/kg |
| Point-mass E_pm median | −1.531170e7 J/kg |
| `SplitCounts` nonzero 외곽 | 0 (max 0) |
| `ProgenitorParticleIDs` = `ParticleIDs` | 1.000 (전체/외곽 모두) |
| Low-density candidate 수 / 외곽 질량 비 | 0 / 0.000 |
| Collar 직접 flag | `NOT_AVAILABLE` |

### 3.3 표 해석

- 외곽 1%의 질량 비율은 target 0.9997%, impactor 0.9945%로 R99 정의와 일관된다.
- 외곽 밀도 중앙값은 전체 중앙값의 71.0%/90.2%다. 저밀도 대기나 fluff로 볼 수 있는 수준이 아니다.
- 두 천체 모두 외곽 입자는 MaterialID 400 단일 조성이며, ParticleID는 고유하다.
- 두 천체 모두 low-density candidate가 0이고, `SplitCounts` nonzero도 0이다.
- `ProgenitorParticleIDs`가 `ParticleIDs`와 100% 일치하지만, 이는 SEAGen이 입자 ID를 그대로 보존하는 방식일 수 있으므로 collar 부재의 증거로 단정하지 않는다.

---

## 4. Boundness 및 SEAGen collar 분석

### 4.1 Boundness 결과

| 항목 | Target | Impactor |
|---|---:|---:|
| 외곽 bound mass fraction (Potentials) | 1.000 | 1.000 |
| 외곽 bound mass fraction (point-mass) | 1.000 | 1.000 |
| `phi_median_sign` | negative | negative |
| Potential E_spec median | −5.702169e7 J/kg | −1.533001e7 J/kg |
| Point-mass E_pm median | −5.679636e7 J/kg | −1.531170e7 J/kg |
| Potential vs point-mass 차이 | 0.396% | 0.122% |
| `0.5 v²` median | 458.8 J/kg | 364.0 J/kg |
| `|Phi| / (0.5 v²)` | 1.24e5 | 4.21e4 |

외곽 입자의 E_spec은 모두 음수이며, 중력 포텐셜 항이 운동항보다 4–5자리 크다. 따라서 boundness는 속도 오차나 `v_com` 정의에 민감하지 않다. Potentials 기반과 point-mass 기반의 median 차이는 0.4%/0.1% 이내로, 두 독립 정의가 일치한다.

**물리적 의미.** 외곽 1%는 중력적으로 결합된 물질이다. 다만 이는 압력 지원까지 포함한 동역학적 안정성을 증명하지 않는다. 외곽 입자가 gravitationally bound이면서 압력으로 지지되는 얇은 껍질일 수 있다.

**단위 수정.** 최초 JSON의 point-mass E_pm은 `r_km`를 m로 환산하지 않아 1000배 과대였다. 수정 후 median은 위 표와 같다. Bound fraction 1.000과 판정은 변하지 않았다.

### 4.2 SEAGen collar·경계 proxy

| 항목 | Target | Impactor |
|---|---:|---:|
| 직접 collar flag | `NOT_AVAILABLE` | `NOT_AVAILABLE` |
| `ProgenitorParticleIDs` = `ParticleIDs` (전체) | 1.000 | 1.000 |
| `ProgenitorParticleIDs` = `ParticleIDs` (외곽) | 1.000 | 1.000 |
| `ProgenitorParticleIDs` 고유 수 | 101,131 | 17,196 |
| `ProgenitorParticleIDs` 범위 | 0–101,130 | 0–17,195 |
| `SplitCounts` nonzero (전체/외곽) | 0 / 0 | 0 / 0 |
| `SplitCounts` max | 0 | 0 |
| `SplitTrees` 구조 | Dataset, shape null | Dataset, shape null |
| Low-density candidate 수 | 0 | 0 |
| Low-density candidate 외곽 질량 비 | 0.000 | 0.000 |

**해석.**

- HDF5 필드만으로는 SEAGen collar membership을 직접 판정할 수 없다.
- `ProgenitorParticleIDs`와 `SplitCounts`는 provenance/split proxy이며, collar flag가 아니다. 둘 다 이상이 없지만, 이것이 collar 부재를 증명하지는 않는다.
- Low-density heuristic에서 fluff 후보가 0이다. 외곽 1%는 밀도가 높고 bound되어 있으므로, 저밀도 collar나 수치적 fluff로 볼 근거가 없다.
- SEAGen의 collar는 구면 위도 영역이고, radial shell과는 다르다. Radial profile의 빈 구간과 얇은 고밀도 껍질은 SEAGen의 이산 shell 배치로 설명할 수 있다. 다만 SEAGen layer metadata가 HDF5에 없으므로, “완전히 물리적 외곽”이라고 단정하지 않고 “bound된 외곽 껍질”로 기록한다.

---

## 5. SmoothingLength 통계와 22.64 km 중첩

### 5.1 전체/외곽 h 통계 (km)

| 통계 | Target 전체 | Target 외곽 | Impactor 전체 | Impactor 외곽 |
|---|---:|---:|---:|---:|
| min | 199.900 | 314.427 | 213.803 | 303.606 |
| median | 280.994 | 314.992 | 293.555 | 303.835 |
| p90 | 305.408 | 315.218 | 303.726 | 303.964 |
| p95 | 314.714 | 315.283 | 303.797 | 304.015 |
| p99 | 315.020 | 315.453 | 303.896 | 304.089 |
| max | 315.755 | 315.589 | 304.179 | 304.103 |

### 5.2 22.64 km 및 천체별 중첩 / h

| 비율 | Target | Impactor |
|---|---:|---:|
| 22.64 km / h_median (전체) | 0.0806 | 0.0771 |
| 22.64 km / h_p90 (전체) | 0.0741 | 0.0745 |
| 22.64 km / h_p99 (전체) | 0.0719 | 0.0745 |
| 22.64 km / h_max (전체) | 0.0717 | 0.0744 |
| 22.64 km / h_median (외곽) | 0.0719 | 0.0745 |
| 22.64 km / h_p90 (외곽) | 0.0718 | 0.0745 |
| 22.64 km / h_p99 (외곽) | 0.0718 | 0.0745 |
| 22.64 km / h_max (외곽) | 0.0717 | 0.0744 |
| 천체별 중첩 `Rmax−R99` / h_body median | 0.0340 | 0.0446 |
| 천체별 중첩 / h_body p90 | 0.0313 | 0.0431 |
| 천체별 중첩 / h_body p99 | 0.0303 | 0.0430 |
| 천체별 중첩 / h_body max | 0.0303 | 0.0430 |
| h_outer median / 외곽 두께 | 32.96 | 23.23 |

**핵심.** 22.64 km는 외곽 h의 7.2–7.5%다. SPH 커널 support에 비하면 작은 값이며, 두 천체의 외곽 껍질이 커널 하나의 10분의 1 정도만 겹친다. 천체별 중첩은 3.0–4.5% h로 더 작다.

### 5.3 외곽 입자의 국소 간격

| 통계 | Target 외곽 | Impactor 외곽 |
|---|---:|---:|
| nn min (km) | 6.661 | 30.257 |
| nn median (km) | 144.982 | 222.976 |
| nn mean (km) | 205.478 | 311.913 |
| nn p90 (km) | 415.978 | 678.757 |
| nn max (km) | 1,709.432 | 1,772.463 |
| h/nn min | 0.184 | 0.171 |
| h/nn median | 2.174 | 1.362 |
| h/nn mean | 2.935 | 2.165 |
| h/nn p90 | 6.396 | 5.248 |
| h/nn p99 | 9.994 | 9.302 |
| h/nn max | 47.305 | 10.044 |

Target의 h/nn median 2.17은 제안 범위 0.5–3 안에 있지만, p90 6.4, max 47.3으로 외곽 입자 간격이 불균일하다. Impactor는 median 1.36으로 더 균일하지만 p90 5.25다. 이는 외곽 1%가 균일한 껍질이 아니라, shell 위에 불규칙하게 배치된 boundary layer임을 보여준다. 다만 중첩 22.64 km가 h의 7% 수준이므로, 이 불균일이 충돌 초기 조건 전체를 지배하지는 않는다.

### 5.4 접촉 방향별 외곽 분포

| 천체 | 구간 | 입자 수 | 외곽 질량 비 | 밀도 중앙값 (kg/m³) | h 중앙값 (km) | Bound (Potentials) |
|---|---|---:|---:|---:|---:|---:|
| Target | Forward (`cos>0.5`) | 202 | 0.1998 | 3,146.70 | 315.050 | 1.000 |
| Target | Backward (`cos<−0.5`) | 192 | 0.1899 | 3,148.66 | 314.990 | 1.000 |
| Impactor | Forward (`cos>0.5`) | 63 | 0.3684 | 3,089.64 | 303.831 | 1.000 |
| Impactor | Backward (`cos<−0.5`) | 65 | 0.3801 | 3,089.89 | 303.829 | 1.000 |

외곽 1%는 접촉 방향 전후로 거의 대칭이다. Target은 forward/backward 질량 비 20.0%/19.0%, impactor는 36.8%/38.0%로, 특정 방향에만 몰린 collar가 아니다. h와 밀도도 전후방에서 사실상 같다.

### 5.5 22.64 km 겹침의 질량 상한

R99 접촉거리 `9,610.152 km`에서 Rmax 구면 두 개가 겹치는 lens를 구면 근사로 계산했다.

| 항목 | 값 |
|---|---:|
| 겹침 두께 | 22.638 km |
| Lens 부피 | 3.5589e6 km³ = 3.5589e15 m³ |
| Target 외곽 밀도 기준 lens 질량 상한 | 1.121e19 kg |
| Impactor 외곽 밀도 기준 lens 질량 상한 | 1.100e19 kg |
| 전체 밀도 중앙값 기준 상한 (Target/Impactor) | 1.578e19 / 1.219e19 kg |
| Target 총질량 대비 | 2.1e−6–3.0e−6 |
| Impactor 총질량 대비 | 1.4e−5–1.5e−5 |
| Target 외곽 1% 질량 대비 | 0.021% |
| Impactor 외곽 1% 질량 대비 | 0.140% |

**해석.** 구면 근사 상한에서도 겹침 lens의 질량은 target 총질량의 0.0003% 이하, impactor 총질량의 0.0015% 이하이며, 각 천체 외곽 1% 질량의 0.02%/0.14% 이하다. 22.64 km는 h의 7%이고, 질량으로도 무시할 수준이다. 실제 겹침 질량은 이 상한보다 작을 가능성이 높다.

---

## 6. Radial profile과 SEAGen shell 구조

### 6.1 Target

| bin | 반경 범위 (km) | 입자 수 | 질량 비 | 밀도 중앙값 (kg/m³) | h 중앙값 (km) |
|---|---|---:|---:|---:|---:|
| 0 | 5,560.577–5,591.947 | 658 | 0.006507 | 3,695.76 | 298.604 |
| 4 | 5,686.057–5,717.427 | 1,472 | 0.014556 | 3,595.20 | 301.366 |
| 11 | 5,905.647–5,937.017 | 3,429 | 0.033906 | 3,467.96 | 305.003 |
| 13 | 5,968.387–5,999.757 | 24 | 0.000237 | 3,466.14 | 305.046 |
| 14 | 5,999.757–6,031.127 | 2 | 0.0000198 | 3,446.26 | 305.638 |
| 15–17 | 6,031.127–6,125.237 | 0 | 0 | — | — |
| 18 | 6,125.237–6,156.607 | 9 | 0.0000890 | 3,172.60 | 314.199 |
| 19 | 6,156.607–6,187.977 | 9,916 | 0.098053 | 3,156.84 | 314.719 |

Target는 6,031–6,125 km 구간이 비어 있고, 6,125–6,188 km에 얇은 고밀도 외곽 껍질이 있다. R99 6,178.419 km는 이 껍질의 외곽 절반에 위치한다. 외곽 1%는 이 껍질의 가장 바깥 skin이다.

### 6.2 Impactor

| bin | 반경 범위 (km) | 입자 수 | 질량 비 | 밀도 중앙값 (kg/m³) | h 중앙값 (km) |
|---|---|---:|---:|---:|---:|
| 0 | 3,088.559–3,106.372 | 35 | 0.002036 | 3,249.71 | 298.764 |
| 4 | 3,159.810–3,177.623 | 773 | 0.044956 | 3,255.58 | 298.596 |
| 7 | 3,213.249–3,231.061 | 3 | 0.000174 | 3,275.20 | 298.004 |
| 8 | 3,231.061–3,248.873 | 1 | 0.0000582 | 3,262.99 | 298.374 |
| 9 | 3,248.873–3,266.686 | 0 | 0 | — | — |
| 10 | 3,266.686–3,284.499 | 1 | 0.0000582 | 3,253.47 | 298.644 |
| 11–16 | 3,284.499–3,391.375 | 0 | 0 | — | — |
| 17 | 3,391.375–3,409.187 | 1 | 0.0000582 | 3,084.08 | 304.017 |
| 18 | 3,409.187–3,426.999 | 2,247 | 0.130687 | 3,093.81 | 303.701 |
| 19 | 3,426.999–3,444.813 | 1,120 | 0.065140 | 3,091.44 | 303.780 |

Impactor는 3,249–3,391 km의 넓은 구간이 거의 비어 있고, 3,409–3,445 km에 얇은 고밀도 외곽 껍질이 있다. R99 3,431.733 km는 이 껍질의 외곽 절반에 위치한다.

### 6.3 SEAGen 해석

- SEAGen은 nested spherical shell에 입자를 배치한다. Radial profile의 빈 구간과 얇은 고밀도 껍질은 이 이산 shell 배치와 일치한다.
- SEAGen의 `collar`는 구면 위도 영역이지 radial boundary가 아니다. 따라서 “collar 때문에 외곽에 저밀도 입자가 생겼다”는 해석은 이 데이터에서 지지되지 않는다.
- 외곽 껍질의 밀도는 전체 중앙값의 71%/90%로 높고, bound fraction은 100%다. 저밀도 fluff나 수치적 collar보다는, bound된 외곽 shell로 보는 것이 타당하다.
- 다만 HDF5에는 SEAGen layer boundary, shell radius, particle placement metadata가 없으므로, 이 껍질이 “물리적으로 설계된 외곽층”인지 “이산화 과정의 boundary shell”인지 완전히 구분할 수 없다. 이는 **비차단 불확실성**으로 남긴다.

---

## 7. R99 vs Rmax 최종 비교

### 7.1 기하·동역학 비교

| 항목 | R99 | Rmax | 차이 |
|---|---:|---:|---:|
| Target 반경 (km) | 6,178.419 | 6,187.977 | +9.558 km |
| Impactor 반경 (km) | 3,431.733 | 3,444.813 | +13.080 km |
| 접촉거리 (km) | 9,610.152 | 9,632.790 | +22.638 km (+0.2356%) |
| 초기 중심거리 (km) | 29,676.79 | 29,685.85 | +9.036 km (+0.0305%) |
| 초기 상대속도 (km/s) | 5.2282 | 5.2274 | −0.796 m/s (−0.0152%) |
| 접촉까지 시간 (s) | 3,599.9694 | 3,599.9713 | +0.0019 s |
| 접촉각 (deg) | 44.999361 | 44.999362 | ≈0 |
| 접촉속도 / 탈출속도 | 0.9999947 | 0.9999960 | +1.3e−6 |
| 근점 거리 / 접촉거리 | 0.499986 | 0.499986 | ≈0 |

R99와 Rmax의 차이는 접촉거리 +0.236%, 초기 분리 +0.031%, 초기 상대속도 −0.015%다. 접촉시간은 +0.0019 s, 접촉각은 사실상 0, 접촉속도비 차이는 1.3e−6이다. 독립 궤도 적분에서도 두 모드는 같은 포물선·45° 해석값(0.5)에 수렴했다.

### 7.2 Rmax의 장단점

**장점**

- 외곽 22.64 km 겹침을 완전히 제거한다.
- 가장 바깥 입자까지 포함하므로 “기하학적 최외곽”을 사용한다.

**단점**

- Rmax는 단일 최외곽 입자에 의해 결정된다. 입자 하나의 위치 오차나 수치적 산란에 민감하다.
- R99 대비 접촉거리가 22.64 km 커지지만, 이는 0.236%에 불과하고 동역학적 차이가 사실상 없다.
- 외곽 1%는 bound·고밀도이며 fluff가 아니므로, Rmax로 바꿔서 제거할 “가짜 외곽”이 아니다.
- Rmax를 쓰면 target/impactor 모두 반경이 커져 초기 중심거리가 9.036 km 증가하지만, 상대속도와 접촉시간은 거의 변하지 않는다. 이는 물리적 이점이라기보다 미세한 기하 조정이다.

**판단.** Rmax의 유일한 실질적 장점은 겹침 0이지만, 겹침은 h의 7%이고 lens 질량 상한도 총질량의 0.0003–0.0015%다. Rmax의 단일 입자 민감도가 더 큰 비용이다. 따라서 Rmax로 변경할 과학적 이유는 약하다.

---

## 8. 과학적 해석

### Q1. R99 바깥 1%가 실제 천체의 물리적 외곽을 구성하는가?

**결론: 질량 분포의 외곽 1%로서는 그렇다. 다만 “뚜렷한 물리적 표면”이라기보다 SPH 해상도가 허용하는 얇은 boundary shell이다.**

근거:

- 외곽 질량 비율 0.9997%/0.9945%로 R99 정의와 일관된다.
- 외곽 밀도 중앙값은 전체의 71%/90%로 높다.
- Potentials와 point-mass 양쪽에서 bound fraction 1.000이다.
- Low-density candidate 0, SplitCounts nonzero 0.
- 접촉 방향 전후로 대칭이며, 특정 방향의 collar에 몰려 있지 않다.

한계:

- 외곽 두께 9.558/13.080 km는 h_outer median 314.992/303.835 km의 3.0%/4.3%에 불과하다. 외곽 1%는 커널 하나보다 훨씬 얇은 skin이다.
- SPH 밀도는 경계에서 커널이 잘려 과소평가될 수 있다. 따라서 밀도 비 0.71/0.90은 **하한**으로 보는 것이 안전하다.
- Radial profile의 빈 구간과 얇은 고밀도 껍질은 SEAGen의 이산 shell 배치와 일치하지만, layer metadata가 없어 완전히 분해하지 못했다.

### Q2. R99 배치의 외곽 중첩이 SPH 관점에서 문제가 될 수준인가?

**결론: 아니다. 22.64 km는 외곽 h의 7.2–7.5%이고, 질량 상한도 무시할 수준이다.**

근거:

- 22.64/h_outer median = 0.0719/0.0745.
- 22.64/h_outer p90 = 0.0718/0.0745.
- 22.64/h_outer max = 0.0717/0.0744.
- 천체별 중첩/h_body median = 0.0340/0.0446.
- Lens 질량 상한: target 1.1–1.6e19 kg (총질량의 2–3e−6), impactor 1.1–1.2e19 kg (총질량의 1.4–1.5e−5).
- Lens 질량은 각 외곽 1% 질량의 0.02%/0.14% 이하다.
- 접촉 방향 전후의 h·밀도·bound fraction이 대칭이다.

한계:

- 22.64 km는 구면 상한이며, 실제 3D 입자 분포의 국소 겹침은 더 작거나 클 수 있다. 다만 접촉 방향 분석에서 강한 비대칭은 보이지 않았다.
- SPH 초기 조건에서 작은 겹침은 압력 kick을 만들 수 있다. 0.07 h는 일반적으로 작은 값이지만, 실제 SWIFT 충돌 계산에서 초기 압력·에너지 변화가 예상보다 크면 별도 진단이 필요하다. 이는 T4 실행 후 확인할 항목이다.

### Q3. Rmax를 사용하면 실제로 의미 있는 이점이 있는가?

**결론: 없다. Rmax는 겹침을 0으로 만들지만, 동역학적 차이가 0.236% 수준이고 단일 입자 민감도를 추가한다.**

- 접촉거리 +0.2356%, 초기 분리 +0.0305%, 초기 속도 −0.0152%.
- 접촉시간 +0.0019 s, 접촉각 ≈0, 접촉속도비 +1.3e−6.
- 외곽 1%는 fluff가 아니므로 Rmax로 제거할 대상이 아니다.
- Rmax는 단일 최외곽 입자에 의존한다.

### Q4. R99를 T4 v1 공식 기준으로 채택해도 되는가?

**결론: A. R99 공식 기준 채택 권고.**

- R99는 전체 질량의 99%를 포함하면서, 외곽 1%의 bound·고밀도 성격을 확인했다.
- 22.64 km 겹침은 SPH h와 질량 모두에서 무시할 수준이다.
- Rmax와의 동역학 차이는 0.236% 이하이고, Rmax의 단일 입자 민감도가 더 큰 비용이다.
- R99는 Rmax보다 outlier에 강하고, R90/R50보다 질량 대표성이 높다.

단, 이는 **Manus의 기술 권고**이며, T4 물리조건의 공식 승인은 사용자 별도 승인이다. T4는 CONDITIONAL PASS를 유지한다.

---

## 9. 제안 판정 기준 대조

아래 기준은 감사 전에 제안한 것이며, 사용자 승인 전까지 공식 합격 기준이 아니다.

| # | 제안 A 기준 | Target | Impactor | 판정 |
|---|---|---:|---:|---|
| 1 | 외곽 질량 비율 0.5–1.5% | 0.9997% | 0.9945% | PASS |
| 2 | Bound mass fraction (Potentials) ≥ 0.9 | 1.000 | 1.000 | PASS |
| 3 | 외곽/전체 밀도 중앙값 ≥ 0.01 | 0.710 | 0.902 | PASS |
| 4 | 22.64 km / h_median ≤ 1, / h_p90 ≤ 1 | 0.0719 / 0.0718 | 0.0745 / 0.0745 | PASS |
| 5 | SplitCounts nonzero 외곽 = 0, Progenitor 이상 없음 | 0, 1.000 | 0, 1.000 | PASS |
| 6 | h/nn median 0.5–3 | 2.174 | 1.362 | PASS |

6개 기준을 모두 충족하므로 **A**로 판정한다. 기준 5의 “Progenitor 이상 없음”은 `ProgenitorParticleIDs = ParticleIDs` 1.000을 의미하며, collar 부재의 직접 증거는 아니다. 기준 3의 밀도 비는 단위 변환에 무관하다.

---

## 10. 반대 의견과 재반론

### 반대 의견 1: “겹침을 완전히 없애려면 Rmax가 맞다.”

Rmax는 겹침을 0으로 만든다. 엄격한 non-overlapping 초기 조건을 원한다면 합리적이다. 그러나 겹침 22.64 km는 h의 7%이고, lens 질량 상한은 총질량의 0.0003–0.0015%다. Rmax는 단일 최외곽 입자에 의존하며, 접촉거리만 0.236% 키운다. 겹침 제거의 물리적 이득보다 outlier 민감도의 비용이 크다.

### 반대 의견 2: “외곽 1%는 h보다 얇은 boundary skin이므로 R90이 더 안정적이다.”

R90은 외곽 10%를 제거하므로 boundary skin 영향을 줄일 수 있다. 그러나 R90은 질량의 10%를 제거하고 접촉거리를 2.45% 줄인다. 이는 R99 vs Rmax의 0.236% 차이보다 10배 큰 물리적 변경이다. 외곽 1%가 bound·고밀도임을 확인한 이상, R90을 정당화할 근거는 약하다.

### 반대 의견 3: “R99를 유지하되 두 천체를 22.64 km 더 떨어뜨려 겹침을 없애면 된다.”

가능한 설계 선택이지만, 이는 반경 기준이 아니라 충돌 기하 변경이다. 초기 분리거리와 접촉시간이 변하고, T2 설계값(45.05°, 1.0008 v_esc, 3,601.5 s)과의 비교도 다시 해야 한다. R99의 겹침이 문제가 되지 않는 수준이므로, 별도 승인 없이 기하를 바꿀 이유는 없다.

### 판정을 바꿀 조건

다음 중 하나가 확인되면 A를 재검토한다.

- 외곽 1%가 실제로 unbound이거나, low-density candidate가 외곽 질량의 50% 이상.
- 22.64 km / h_median > 2.
- Collar 오염이 외곽 질량의 10% 이상으로 확인.
- 실제 저해상도 R99 vs Rmax 충돌에서 결과 차이가 0.236%를 크게 초과.
- Potentials가 자기중력만이 아니라 외부 물질/경계 효과를 포함해 boundness 판정이 바뀜.

현재 데이터에서는 위 조건이 관찰되지 않았다.

---

## 11. 과학적 불확실성

1. **Collar 직접 flag 부재.** HDF5에는 SEAGen collar membership이 없다. `ProgenitorParticleIDs`와 `SplitCounts`는 proxy일 뿐이며, collar 부재를 증명하지 않는다.
2. **SEAGen layer metadata 부재.** Radial profile의 빈 구간과 얇은 고밀도 껍질이 설계된 layer인지, 이산 shell 배치의 boundary인지 완전히 구분할 수 없다.
3. **SPH 경계 편향.** 외곽 1%는 h보다 얇은 skin이다. 커널이 경계에서 잘려 밀도가 과소평가될 수 있으므로, 밀도 비 0.71/0.90은 하한으로 본다.
4. **Potentials 범위.** Potentials가 self-gravity만 포함하는지, 주변 물질/주기 경계를 포함하는지 확정할 수 없다. 다만 point-mass 근사와 0.4%/0.1% 이내로 일치하므로 boundness 결론은 robust하다.
5. **압력 지원.** Gravitational boundness는 압력 지원을 포함하지 않는다. 외곽 입자가 bound이면서 압력으로 지지되는 얇은 껍질일 수 있다. “unbound = fluff”로 단정하지 않는다.
6. **구면 근사 겹침.** 22.64 km는 Rmax 구면의 기하학적 상한이다. 실제 3D 입자 분포의 국소 겹침은 더 작거나 클 수 있다. 접촉 방향 전후 대칭성은 강한 비대칭이 없음을 보여주지만, 정확한 3D lens 적분은 수행하지 않았다.
7. **비선형 충돌 결과.** R99 vs Rmax의 초기 조건 차이는 0.236%지만, giant impact는 비선형이다. 저해상도 R99 vs Rmax 충돌 비교 없이 “결과 차이 0”이라고 단정하지 않는다. 이는 T4 v1을 막는 조건이 아니라, 후속 민감도 실험 제안이다.

---

## 12. 추가 검증 제안 (비차단)

| 제안 | 목적 | 필요 조건 |
|---|---|---|
| T10 IC(settling 전)에도 같은 radial profile 감사 | 외곽 껍질이 SEAGen 생성물인지 settling 결과인지 구분 | 읽기 전용, 추가 스크립트 |
| SEAGen layer/shell metadata 확인 | radial gap과 외곽 껍질의 설계 의도 확인 | 생성 로그·스크립트 메타데이터 |
| R99 vs Rmax 저해상도 충돌 비교 | 비선형 결과 차이 정량화 | 별도 SWIFT 실행 승인 |
| `Densities` 필드 단위·커널 정의 확인 | 절대 밀도와 경계 편향 정량화 | SWIFT 출력 규약/SESAME EOS 문헌 |
| 정확한 3D overlap lens 적분 | 구면 상한을 실제 입자 분포로 대체 | 입자 좌표 기반 후처리 |

이 제안들은 T4 v1의 R99 채택을 막지 않는다. 실제 결합 HDF5 생성과 SWIFT 충돌 계산은 사용자 별도 승인 후 수행한다.

---

## 13. 최종 권고

**A. R99 공식 기준 채택 권고.**

- R99 바깥 1%는 bound·고밀도 외곽 껍질이며, 저밀도 fluff나 수치적 collar로 볼 근거가 없다.
- 22.64 km 겹침은 외곽 h의 7.2–7.5%이고, lens 질량 상한도 총질량의 0.0003–0.0015%다.
- Rmax는 겹침을 0으로 만들지만, 동역학 차이가 0.236% 이하이고 단일 입자 민감도를 추가한다.
- R99는 질량 대표성, outlier robustness, SPH 겹침 측면에서 Rmax보다 균형이 좋다.

**T4 상태:** CONDITIONAL PASS 유지. 이 감사는 읽기 전용 분석·권고이며, 실제 결합 HDF5 생성, `--write`, T4 YAML 확정·실행, SWIFT 충돌 계산, T4 완료, T5 이후 착수는 포함하지 않는다.

---

## 14. 연결 문서

- [T4 반경 민감도 감사](T4_RADIUS_SENSITIVITY_AUDIT.md)
- [T4 실제 DRY-RUN](T4_ACTUAL_DRYRUN.md)
- [T4 티켓](../tickets/T4.md)
- [프로젝트 상태](PROJECT_STATUS.md)
- [실행 이력](EXECUTION_LOG.md) — E-052(스크립트·절차 준비), E-053(최종 감사 결과)
