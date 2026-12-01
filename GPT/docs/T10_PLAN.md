# T10 settling 실행 계획 — 자체 생성 IC (RUN_ID 20261201a)

- 작성: Manus, 2026-12-01
- 상태: **완료(2026-12-02)** — 사용자 승인 기준 적용, 실제 계산·검증·종료 판정 완료
- 입력: `/home/soulm/SWIFT-settling-build/examples/Planetary/IC_run_20261201a/`의 자체 생성 IC 4종
- 빌드: 기존 fixed-entropy settling 바이너리 `/home/soulm/SWIFT-settling-build/swift` 유지, 재빌드 없음

## 1. 실행 설계

| 항목 | 결정 |
|---|---|
| 천체 | 원시지구(target), 테이아(impactor) 순차 실행 |
| 실행 디렉터리 | `examples/Planetary/settling_run_<RUN_ID>_target/`, `..._impactor/` (신규). RUN_ID가 디렉터리를 결정 |
| YAML | 원본을 복사한 뒤 블록 범위 인식 Python 편집기로 `InitialConditions:file_name` 1회 교체, `Restarts` 블록만 enable/onexit/delta_hours 설정 |
| EOS 경로 | 원본 `../EoSTables/...` 유지. 실행 디렉터리가 `examples/Planetary/` 바로 아래라 원본과 동일한 상대관계 |
| 스레드 | `--threads=8` |
| restart | `enable: 1`, `onexit: 1`, `delta_hours: 0.5` (Restarts 블록 내부에만, 실제 파일 `restart/swift_000000.rst`) |
| 로그 | 각 디렉터리 `run.log` |
| 덮어쓰기 | 디렉터리 존재 시 exit 3으로 거부. 기존 HDF5·로그·소스·바이너리 불변 |

## 2. 경로 관계 검증

| 실행 위치 | 상대경로 | 해석 결과 |
|---|---|---|
| `settling_run_20261201a_target/` | `../EoSTables/ANEOS_forsterite_S19.txt` | `examples/Planetary/EoSTables/...` |
| 동일 | `../EoSTables/ANEOS_Fe85Si15_S20.txt` | 동일 |
| 동일 | `../IC_run_20261201a/demo_target_n50.hdf5` | IC 디렉터리 |
| `settling_run_20261201a_impactor/` | `../IC_run_20261201a/demo_impactor_n50.hdf5` | IC 디렉터리 |

사전 검증 스크립트가 이 표의 모든 경로를 `readlink -f`로 확인한다. 실행 디렉터리 검사는 `RUN_ID`를 인자로 받는다(기본값 IC_RUN).

## 3. 검증 계획 (정착 전후 비교)

| 지표 | 정의 | 합격 기준 |
|---|---|---|
| 입자 수 | PartType0 Coordinates | 동일 |
| 총질량 | Σm | 변화 0.1% 이내 |
| R90 | 질량 누적 90% 반경 | 변화 5% 이내 |
| 압력 중앙값 | 질량가중 중앙값 | 기록(절대 기준 없음) |
| 운동에너지 | 0.5 Σm|v−v_com|² | 증가 10% 이내 |
| 축비 b/a, c/a | 관성텐서 고유값 | 변화 0.15 이내 |
| NaN/Inf | 좌표·속도 | 없음 |
| Entropies | 최종 스냅샷 | 존재 |
| 안정화 추세 | 최근 3개 스냅샷 M·R90·KE·hmax | INFO 출력(합격 기준 아님). 제안 기준은 9절 |

검증은 `t10_settling_run.sh`가 SWIFT 종료 직후 자동 수행하며 FAIL 시 exit 1을 반환한다.

## 4. 예상 시간과 자원

| 항목 | 추정 | 근거 |
|---|---|---|
| 천체당 벽시계 시간 | 1~4시간 | 10,000 내부시간(≈10,000 s), 10만/1.7만 입자, 8스레드. 첫 스냅샷(2000) 도달 시간으로 재추정 |
| 메모리 | 2~6 GB | 10만 입자 SPH + EOS 테이블 |
| 디스크 | 스냅샷 6개×~8 MB + restart | 500 MB 이내 |

## 5. 중단과 재개

| 상황 | 절차 |
|---|---|
| Ctrl+C / kill | 같은 디렉터리에 restart 파일(`*.rst`)이 남는다 |
| 재개 | `cd settling_run_... && ../../../swift --hydro --self-gravity --threads=8 --restart demo_<body>_n50.yml` (`--restart`는 인자 없는 플래그, README 103행) |
| restart 실제 경로 | `restart/swift_000000.rst` (target 33,135,839 bytes / impactor 6,276,639 bytes, 2026-12-01 결과) |
| 재개 실패 | 새 RUN_ID로 처음부터 재실행. 기존 디렉터리·로그는 보존 |
| 디스크·OOM 중단 | 로그 마지막 20줄 확인 후 RUN_ID를 바꿔 재시도 |

`--restart`는 인자 없는 플래그이며 YAML은 위치 인자로 준다(README 103행). restart 파일명은 `src/restart.c:69`의 `%s/%s_%06d.rst` 규칙을 따르므로 실제 경로는 `<run dir>/restart/swift_000000.rst`로 확인됐다(target 33,135,839 B, impactor 6,276,639 B). 실제 재개 시험은 하지 않았다(NOT TESTED).

## 6. 성공 기준

- 두 천체 모두 SWIFT exit 0, 스냅샷 6개(0000~0005), 검증 FAIL 0.
- 산출물: `settling_run_<RUN_ID>_<body>/snapshots/demo_<body>_n50_0000~0005.hdf5`. 스크립트는 `snapshots/`와 실행 디렉터리 루트를 모두 탐색해 실제 위치를 로그에 남긴다.
- 후속 T4 충돌 IC 조립은 `make_impact_init_cond.py`가 이 스냅샷 0005를 읽는다.

## 7. 스크립트

| 용도 | 파일 | SHA-256 |
|---|---|---|
| 사전 검증(읽기 전용) | `GPT/scripts/t10_settling_preflight.sh` | `7c8d339dcb9f11b9f6784a7b189408b8f4a3be0ac22dcaefa2b17f79b41ed1f5` |
| 실행·검증 | `GPT/scripts/t10_settling_run.sh` | `b194ccacbb54a77a3141725f49ed8b711332150c5719ea3b464d1078fa64d673` |
| 에너지 진단(시간 기준 대응) | `GPT/scripts/t10_energy_diag.sh` | `1eef0d6dec5fb47dd4140b335810752989c939d16de29b5590ad01705fbaa38c` |
| 기존 결과 검증(읽기 전용) | `GPT/scripts/t10_settling_verify.sh` | `001e0922ac783ce9cc3728484effdbd75487c05c0bb8b10696c3fdab45279866` |

배포는 커밋 SHA에 고정된 URL과 SHA-256 검증을 사용한다(EXECUTION_LOG E-035).

## 8. 사전 검증 버그 수정 (2026-12-01, E-036)

첫 실행에서 FAIL 4건이 나왔고 원인은 스크립트 쪽이었다. 아직 없는 실행 디렉터리를 경유하는 `readlink -f "$RUN_DIR/../..."`가 빈 값을 반환해 EOS·IC 상대경로 4건이 FAIL로 오판됐다. 실행 디렉터리는 `$BASE` 바로 아래에 생기므로 `$BASE/...`로 계산하도록 고쳤다. 수정본은 가짜 트리에서 PASS=13, FAIL=0으로 확인했다.

## 9. 실행 스크립트 v2 검토 (2026-12-01, 지시 1~8)

| # | 점검 항목 | v1 문제 | v2 조치 | 검증 |
|---|---|---|---|---|
| 1 | RUN_ID/IC_RUN 분리 | RUN_ID가 로그에만 쓰이고 디렉터리는 IC_RUN 기준이라 새 RUN_ID로 재실행 불가 | 디렉터리 `settling_run_<RUN_ID>_<body>`, IC는 `IC_run_<IC_RUN>` | 가짜 트리에서 RUN_ID 20261201b/c/f가 별도 디렉터리 생성 확인 |
| 2 | IC 경로 1회 변경 | sed 패턴이 빈칸 2개 고정, 미일치 시 조용히 통과 | 블록 범위 Python 편집기 + `file_name` 1개 assert + 교체 1회 assert | PASS yaml 7종, diff 6줄 |
| 3 | Restarts만 변경 | `s#    enable: 0#`가 전역 치환이라 다른 모듈 enable까지 켤 위험 | `Restarts:` 블록 범위 내부만 수정, 다른 블록 원본과 완전 비교 | 가짜 `StructureFinding: enable: 0` 블록을 넣어도 0 유지, diff 6줄 |
| 4 | delta_hours 위치 | `enable: 1` 전역 치환으로 다른 블록에 delta_hours가 들어갈 수 있음 | Restarts 블록 내부 삽입 + `Restarts:delta_hours=0.5` 정규식 검증 | PASS |
| 5 | 스냅샷·restart 경로 | `snapshots/` 고정 glob, restart 미확인 | `find`로 snapshots/와 루트 모두 탐색, `*.rst` 개수·경로 로그 | 가짜 swift로 6스냅샷+restart 1개 탐지 |
| 6 | 덮어쓰기 방지 | 디렉터리 존재 시 exit 3 | 동일 + 사전조건 단계에서 두 디렉터리 모두 검사, YAML 원본 SHA-256 사전·사후 비교 | 재실행 exit 3 확인 |
| 7 | 종료 코드 기록 | SWIFT 코드만 기록, 검증 코드는 미기록 | `swift_exit_code=`, `검증 exit_code=` 로그 명시, 요약 줄에 천체별 상태 | 로그 확인 |
| 8 | 안정화 추세 | IC 대 최종만 비교 | 최근 3개 스냅샷 M·R90·KE·hmax 표와 마지막 쌍 변화율(INFO) | 가짜 데이터에서 출력 확인 |

- 합격 임계값(입자 수 동일, 질량 0.1%, R90 5%, KE 증가 10%, 축비 0.15, NaN 없음, Entropies 존재)은 변경하지 않았다.
- 추세 기준은 아직 합격 조건이 아니다. 제안: 마지막 두 스냅샷 사이 R90 변화 1% 미만, KE 증가 5% 미만. 실제 settling 로그를 본 뒤 적용 여부를 결정한다.
- 남은 위험: ①`--restart` 실제 재개 미시험(NOT TESTED), ②restart basename 기본값("restart")은 소스 형식에서 추정, ③가짜 트리 테스트는 실제 SWIFT 물리·EOS를 포함하지 않는다.

## 10. 실제 T10 결과 기반 검증 수정 (2026-12-01, E-041)

사용자 결과: 원시지구·테이아 모두 SWIFT exit 0, 스냅샷 6개. restart는 `restart/swift_000000.rst`(target 33,135,839 bytes, impactor 6,276,639 bytes).

| 문제 | 원인 | v3 조치 |
|---|---|---|
| restart 0개 오집계 | `find -maxdepth 1`이 `restart/` 하위 파일을 못 봄 | `find "$DIR" -name "*.rst"` 재귀, 경로·크기 출력. 실제 경로를 5절 표에 기록 |
| KE 10% 검증 무조건 FAIL | IC 속도가 0이라 KE=0, 상대 증가율 정의 불가 | IC KE=0이면 N/A(판정 보류)로 출력. 기존 10% 기준은 삭제·완화하지 않음. IC KE>0이면 종전대로 적용(회귀 시험 PASS) |

추가 출력: 6개 스냅샷 KE 전부, 마지막 두 스냅샷 R90/KE/hmax 변화율과 ΔKE, HDF5 PartType0 필드 목록, E_int(Σm·u)·E_grav(0.5Σm·Φ) 가능 여부.

### 통계 기반 에너지 (소스 근거)

- 파일: 실행 디렉터리 `statistics.txt` (기본 이름 `statistics`, engine.h:124; `.txt` 부착 engine_config.c:514).
- 컬럼: (13) Kin. Energy, (14) Int. Energy, (15) Pot. energy, (16) Rad. energy (statistics.c:889). 헤더상 physical 단위.
- 정의: E_kin=0.5Σm v², E_int=Σm u, E_pot=0.5ΣmΦ_self+E_pot_ext (statistics.c:233-240).
- 보존량: E_tot=E_kin+E_int+E_pot. 방사 E_rad는 누적 손실로 E_tot에 더하지 않는다.

### 제안 기준 (미적용, 승인 필요)

1. `|ΔE_tot|/|E_tot0| < 1%` (통계 기반 전체 에너지 보존).
2. `KE/|E_tot| < 1%` (정착 중 운동에너지가 총에너지에 비해 작을 것).
3. 마지막 두 스냅샷 R90 변화 <1%, KE 증가 <5% (기존 제안 유지).

세 기준 모두 스크립트는 출력만 하고 FAIL로 집계하지 않는다.

### 아직 해결되지 않은 물리적 검증 사항

- IC KE=0인 settling에서 KE를 어떻게 판정할지 공식 기준 미정.
- E_tot 보존율은 statistics.txt가 있어야 계산 가능. 파일이 없으면 INFO만 남는다.
- HDF5 `Potentials`·`InternalEnergies` 필드 존재 여부는 실제 스냅샷에서 확인해야 한다(스크립트가 필드 목록을 출력).
- statistics.txt가 restart 재개 시 append 모드로 열리므로(engine_config.c:502) 재개 실행에서는 헤더가 중복될 수 있다. 현재 파서는 `#` 주석을 모두 건너뛰어 데이터 행만 읽는다.
- `--restart` 실제 재개는 여전히 NOT TESTED.

## 11. 실제 검증 수치와 기준 제안 (2026-12-01, impactor)

| 지표 | 측정값 | 제안 기준 | 판정(제안 적용 시) |
|---|---|---|---|
| KE/\|E_tot\| (전 스냅샷 최대) | 3.99e-4 (0.04%) | < 1% | 통과 |
| \|ΔE_tot\|/\|E_tot0\| | 0.880% | < 1% | 통과(여유 작음) |
| 마지막 쌍 \|ΔKE\|/\|E_tot\| | 1.58e-5 | < 0.1% | 통과 |
| 마지막 쌍 R90 변화 | -0.131% | < 1% | 통과 |

- IC KE=0일 때 KE 상대 증가율 대신 쓸 기준은 `KE/|E_tot|`와 `|ΔKE|/|E_tot|`다. 이유: KE가 0 근처에서는 상대 변화율의 조건수가 무한대가 되어 +49%가 실제 불안정으로 보인다.
- statistics 11행은 Snapshots delta_time 2000, Statistics delta_time 1000 때문이며 정상이다.
- 위 기준은 사용자 승인 전까지 적용하지 않는다.

## 12. 두 천체 실제 수치 비교 (2026-12-01)

| 지표 | target (101,131) | impactor (17,196) | 제안 기준 |
|---|---|---|---|
| \|ΔE_tot\|/\|E_tot0\| | 0.262% | 0.880% | < 1% |
| KE/\|E_tot\| 최대 | 1.5e-5 | 4.0e-4 | < 1% |
| 마지막 쌍 \|ΔKE\|/\|E_tot\| | 2.5e-6 | 1.6e-5 | < 0.1% |
| 마지막 쌍 R90 | -0.091% | -0.131% | < 1% |
| HDF5 E_int vs statistics | 일치 | 일치 | — |
| HDF5 E_grav vs statistics | 일치 | 일치 | — |

- 두 천체 모두 제안 기준을 통과한다. 다만 impactor E_tot 0.880%는 1% 여유가 0.12%p뿐이므로 재개·재실행 시 감시한다.
- 기준 적용은 사용자 승인 후 v4에서 한다.

## 13. T10 종료 판정 — 승인 기준 적용 (2026-12-02)

사용자가 승인한 판정 기준과 실제 결과다. 이 예외는 T10에만 적용한다.

| # | 기준 | 판정 |
|---|---|---|
| 1 | 기존 KE 상대 증가 10% 기준 유지 | 유지(삭제·완화 없음) |
| 2 | IC KE=0이면 상대 증가율 N/A | 적용 — 두 천체 모두 N/A |
| 3 | 이 경우 `\|ΔE_tot\|/\|E_tot0\| < 1%`가 대체 에너지 합격 기준 | target 0.2619% PASS, impactor 0.8800% PASS |
| 4 | `KE/\|E_tot\|`은 보조 진단, 독립 합격 기준 아님 | 기록만 함 |
| 5 | 나머지 기존 항목·Restart 파일 존재 조건 유지 | 7개 기본 검증 모두 PASS, restart 존재 |
| 6 | 예외는 T10에만 | 명시 |

| 항목 | 원시지구(target) | 테이아(impactor) |
|---|---:|---:|
| 입자 수 | 101,131 | 17,196 |
| SWIFT exit | 0 | 0 |
| 스냅샷 | 6 | 6 |
| E_tot 변화율 | 0.2619% | 0.8800% |
| 최종 KE/\|E_tot\| | 1.209e-05 | 4.853e-05 |
| 마지막 R90 변화 | -0.091% | -0.131% |
| Restart | `restart/swift_000000.rst` 33,135,839 B | `restart/swift_000000.rst` 6,276,639 B |
| 기본 검증 7항목 | PASS | PASS |

첫 출력의 KE: WoMa IC는 모든 속도가 0(KE=0)이지만 snapshot 0000의 KE는 target 2.57212e-09, impactor 5.74613e-10이며 statistics t=0과 정확히 일치한다. 질량중심 속도는 내부 상대속도 RMS보다 매우 작으므로 균일 병진이 아닌 내부 속도 발생으로 판정한다. 첫 출력은 IC 원본 시점이 아니라 SWIFT의 첫 출력 이벤트다.

마지막 두 스냅샷의 R90 1%·KE 5% 기준은 승인되지 않았으므로 **제안 사항으로만** 남긴다. `t10_energy_diag.sh`는 statistics 행을 인덱스가 아니라 시간(`Header/Time`, 없으면 `k*2000`)으로 스냅샷에 대응하도록 수정했고, 11행 가짜 통계로 회귀 테스트했다.
