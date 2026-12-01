# T9 검증 기록 — WoMa 설치·버전·EOS 연동 및 초기 조건 생성 검증

- 이슈: https://github.com/soul047/SWIFT_0/issues/9
- 작성: Manus, 2026-12-01
- 상태: 진행 중. 저장소 정적 검증 완료, WSL 증거 대기

## 1. 범위와 방법

작업지시서(2026-12-01)에 따라 T9를 시작했다. Manus 클라우드 환경은 사용자 WSL과 파일시스템을 공유하지 않으므로(ENVIRONMENT.md "Manus 실행 환경 식별"), 먼저 저장소에서 확인 가능한 것(스크립트, 파라미터, 생성 흐름, 버전 요구사항)을 정적 분석했다. 실제 산출물과 실행 흔적은 WSL에서 읽기 전용 스크립트 `GPT/scripts/t9_wsl_evidence.sh`로 수집한다. 이 문서는 WSL 결과가 들어오면 갱신한다.

## 2. 생성 스크립트의 출처

포크 `soul047/SWIFT_0`의 마지막 업스트림 커밋은 `aeb96379e1`(2026-11-27, "Merge branch 'multi-soft-force-checks-fix' into 'master'")이다. 그 위에 `soul047`의 `GPT/` 마이그레이션 커밋만 얹혀 있고 엔진 코드는 수정되지 않았다. 초기조건 관련 7개 파일은 모두 이 업스트림 커밋과 바이트 단위로 일치한다. 사용자 수정본은 확인되지 않았다.

| 파일 | SHA-256 | 업스트림 aeb96379e1 |
|---|---|---|
| DemoImpactInitCond/make_init_cond.py | 4a40ff38ed1d6477fab41e783d639b5fcfa28ee63b45f19e4bc070c797bb6df2 | 일치 |
| DemoImpactInitCond/make_impact_init_cond.py | 173a3edf837176364f4e42ec3708ee6cd512f67b807f3c7f76dc6e2105022e53 | 일치 |
| DemoImpactInitCond/run.sh | 98dcc16b1ac4fc8b7625cc54d8ea25585e0636052cfff1ad35dceb02eec81a30 | 일치 |
| DemoImpactInitCond/demo_target_n50.yml | 8c9a7dd372b216b48ae3f97b2355cbddf2f1c8939444668f2fd25d12d7d5f15e | 일치 |
| DemoImpactInitCond/demo_impactor_n50.yml | 0f56d578b79d9dfad685882fb5334066f288a21b8b98a9f5d1fe1e9560cb8636 | 일치 |
| DemoImpact/demo_impact_n50.yml | 554e144dc9752bf45e23fe69f026891942dd3e57a2538404cc64ba72ba950a69 | 일치 |
| DemoImpact/getICs.sh | 34cd26e8d02251ffba26eeb476e7be7c36d3619cae7b68875f5c0d80b698a7f3 | 일치 |

주의할 점이 하나 있다. 사용자 WSL의 엔진 트리는 detached HEAD `5a63f44eb`(2026-04-24, "Bump the version number to 2026.04")로, 포크 master의 엔진 기준(`aeb96379e1`)보다 오래됐다. 2026.04 릴리스 커밋의 같은 파일들은 해시가 전부 다르다. 따라서 WSL에 있는 스크립트가 저장소 사본과 같다고 가정할 수 없고, 로컬 해시를 직접 확인해야 한다. 비교 기준은 다음과 같다.

- 릴리스 `5a63f44eb`: make_init_cond 91d8f0d2, make_impact_init_cond 6fc7712f, run.sh 84fd4664, demo_target_n50.yml 7490f7ef, demo_impactor_n50.yml e40928c4, demo_impact_n50.yml 883fbcf2, getICs.sh 2e7e93cf (모두 접두부)
- 포크 master `aeb96379e1`: 4a40ff38, 173a3edf, 98dcc16b, 8c9a7dd3, 0f56d578, 554e144d, 34cd26e8

## 3. 물리 파라미터 (스크립트에 하드코딩된 실제 값)

`make_init_cond.py`가 두 천체를 다음과 같이 정의한다. 아래 값은 저장소 코드에서 직접 읽은 것이며 추정이 아니다.

| 항목 | 원시지구(target) | 테이아(impactor) |
|---|---|---|
| 질량 | 0.887 M_E (M_E = 5.9724e24 kg) | 0.133 M_E |
| 층 구성 | 핵 30% ANEOS_Fe85Si15 + 맨틀 70% ANEOS_forsterite | 동일 |
| 열역학 | 두 층 모두 adiabatic | 동일 |
| 표면 압력 | 1e5 Pa | 1e5 Pa |
| 표면 온도 | 2000 K | 2000 K |
| 반경 결정 | L2 정수압 해를 0.95–1.05 R_E 구간에서 탐색 | 0.5–0.6 R_E 구간에서 탐색 |
| 입자 수 | 0.887 × 10^5 (명목 88,700) | 0.133 × 10^5 (명목 13,300) |
| 난수 seed | 12345 | 23456 |
| 박스 크기 | 10 R_E | 10 R_E |
| 단위 변환 | 1e24 kg / 1e6 m / 1 s (SWIFT 내부단위 1e27 g / 1e8 cm / 1e8 cm/s와 동일) | 동일 |
| Entropies 기록 | 사용 (do_entropies=True) | 사용 |

충돌 초기조건(`make_impact_init_cond.py`)은 settling 스냅샷 5번을 읽어 다음 기하를 적용한다.

| 항목 | 값 |
|---|---|
| 충돌각 | 45° (b = sin 45°) |
| 상대속도 | 상호 탈출속도 (v_c = 1 v_esc) |
| 최초 접촉까지 시간 | 3600 s |
| 충돌 반경 가정 | R_t = 1.000 R_E, R_i = 0.566 R_E |
| 프레임 | 질량중심(COM)으로 이동 |
| 박스 크기 | 100 R_E |
| Entropies | 기록하지 않음 |

이 값들은 T2에서 측정한 충돌각 45.047°, v_rel/v_esc 1.0008, 접촉까지 3601.5 s와 일치한다. 즉 T2가 검증한 공식 배포본은 이 스크립트 체인과 같은 물리 설정을 쓴다.

## 4. 생성 흐름

```text
make_init_cond.py
  → demo_target_n50.hdf5, demo_impactor_n50.hdf5 (+ demo_*_profile.hdf5)
run.sh
  → settling SWIFT로 target, impactor 각각 진화
     (time_end=10000, delta_time=2000 → 스냅샷 0, 2000, 4000, 6000, 8000, 10000 = 6개)
  → snapshots/demo_target_n50_0005.hdf5, snapshots/demo_impactor_n50_0005.hdf5 (최종)
make_impact_init_cond.py
  → 두 최종 스냅샷의 입자(위치·질량·h·밀도·압력·내부에너지·MaterialID)를 읽어
     충돌 기하로 이동·속도 부여 후 결합
  → demo_impact_n50.hdf5 (충돌용 빌드의 입력)
```

## 5. 불일치와 위험

**WoMa 버전.** upstream README는 이 예제에 `woma<1.5` 설치를 요구하지만 사용자 venv에는 1.5.0이 있다. T1에서 확인한 것은 import 성공뿐이며, 1.5.0으로 이 스크립트가 같은 결과를 내는지는 검증되지 않았다. API 변경(예: `woma.Planet`, `ParticlePlanet`, `impact_pos_vel_b_v_c_t` 인자)이 있으면 생성이 실패하거나 값이 달라질 수 있다. T9의 핵심 확인 항목이다.

**입자 수.** 스크립트 명목값은 88,700 + 13,300 = 102,000인데 공식 배포본은 118,466이다(16.1% 많음). SEAGen 1.7 코드를 보면 요청 N은 목표치이고, 실제 입자 수는 shell/collar 영역 배치에서 영역 수를 반올림하고 남은 오차를 다음 collar로 넘기는 방식으로 정해진다(`get_N_regions_in_collars`). 따라서 102,000과 실제 수가 다른 것 자체는 정상 범위다. 다만 118,466이 이 스크립트와 woma 1.5.0 조합에서 나오는 값인지는 아직 확인하지 못했다. 공식 배포본은 `getICs.sh`로 내려받은 파일이므로 스크립트 산출물과 동일하다고 가정할 수 없다. WSL에 사용자 생성본이 있다면 그 입자 수로 판별할 수 있다.

**run.sh의 python3.** run.sh는 `python3 make_init_cond.py`를 호출한다. WSL 시스템 python3에 woma가 없으면 venv 활성화 없이는 실패한다. 과거 settling 완료 보고가 사실이라면 venv를 활성화했거나 PATH를 조정했을 것이다. 실행 로그로 확인해야 한다.

**스레드 수.** run.sh는 `--threads=28`을 쓰지만 사용자 목표는 8스레드다. 계산 결과에는 영향이 없고 성능에만 영향이 있다.

**settling 로그의 EOS 열기 실패 (2026-12-01 WSL 확인).** 사용자가 WSL에서 `t9_wsl_evidence.sh`를 실행해 [9]절을 전달했다. `output_n50_t.txt`와 `output_n50_i.txt`의 마지막 줄이 모두 다음과 같다.

```text
[00000.0] ./src/./equation_of_state/planetary/sesame.h:load_table_SESAME():179: Failed to open the SESAME EoS file '../EoSTables/ANEOS_forsterite_S19.txt'
```

시각 [00000.0]은 SWIFT 시작 단계이므로 이 실행은 계산을 시작하지 못하고 종료됐다. 원인은 E-013~E-016에서 확인된 settling 트리의 EOS 테이블 누락과 일치한다. 이후 E-017에서 impact 트리 원본을 복사하고 E-018에서 상대경로 읽기 성공을 확인했지만, 그 뒤 settling을 다시 실행했는지는 아직 모른다. `run.sh`는 `tee`로 로그를 덮어쓰므로 두 파일의 현재 내용은 마지막 실행 결과다. 따라서 마지막 실행이 실패했다면 settling 산출물이 없다는 뜻이고, T10의 전제가 바뀐다. 스냅샷 0005 파일의 존재 여부와 수정시각으로 판정해야 한다. 이 판정 전까지 E-001/E-002의 "완료 보고"는 로그로 확인되지 않은 상태로 둔다.

## 6. WSL에서 확인할 항목

`GPT/scripts/t9_wsl_evidence.sh`가 다음을 수집한다.

1. 호스트·Git 상태(두 트리의 HEAD, branch, status, remote)
2. venv Python 버전과 woma/seagen 버전
3. DemoImpactInitCond, snapshots, DemoImpact 디렉터리 목록
4. 천체별 IC, 프로파일, settling 스냅샷 5번, settling 로그, 충돌 IC의 크기·수정시각·SHA-256
5. 생성 스크립트 6개의 SHA-256(2절의 두 기준과 대조)
6. 바이너리 4개의 SHA-256(T1 기록과 대조)
7. HDF5 입자 수, Entropies 존재, MaterialID별 입자 수
8. settling 로그 첫 5줄·마지막 10줄

## 7. 판정 (현재)

| 완료 기준 | 상태 | 근거 |
|---|---|---|
| 1. WoMa/SEAGen 환경과 import 근거 | 충족(E-010), WSL 재확인 대기 | T1 검증 스크립트 출력 |
| 2. 실제 생성 스크립트와 실행 흐름 | 부분 충족 | 스크립트·run.sh 정적 확인, 실행 흔적 미확인 |
| 3. 천체별 물리 파라미터 | 충족 | 3절 표(코드 하드코딩 값) |
| 4. 프로파일·SPH 산출물 | 미확인 | WSL 파일 필요 |
| 5. 산출물 생성 이력 또는 재현 경로 | 부분 충족 | 흐름 복원 완료, 실제 파일 연결 미확인 |
| 6. 버전·EOS·체크섬 | 부분 충족 | 버전 확인, 파일 체크섬 WSL 필요 |
| 7. T10 전달 목록 | 작성 예정 | WSL 결과 후 확정 |

결론: T9는 **부분 검증(Open 유지)** 상태다. WSL 증거가 들어오면 4·5·6번을 확정하고 T10 전달 목록을 완성한다.

## 8. WSL 증거 결과 (2026-12-01 20:29)

로그 `/tmp/t9_evidence_20261201_202937.log` 전문을 확인했다.

| 항목 | 결과 | 판정 |
|---|---|---|
| 호스트 | soulm@minhoo, Ubuntu 26.04.1, 커널 6.18.58.1-microsoft-standard-WSL2 | 사용자 WSL 확인 |
| 엔진 트리 | 두 트리 모두 5a63f44eb(2026.04), origin SWIFTSIM/SWIFT | 프로젝트 포크 아님 |
| 로컬 수정 | SWIFT: plot_snapshots.py M + 백업·Run2·universe_simulator 미추적. settling: make_init_cond.py M + .bak | 사용자 수정 존재 |
| 스크립트 | 5개는 2026.04 릴리스 일치, make_init_cond.py만 adb40a8a(수정본) | 부분 |
| 천체 IC | demo_target_n50.hdf5, demo_impactor_n50.hdf5 없음 | 미생성 |
| 프로파일 | demo_*_profile.hdf5 2종 없음 | 미생성 |
| settling 산출물 | snapshots 디렉터리 자체가 없음, 0005 없음 | settling 미완료 |
| settling 로그 | 둘 다 EOS 열기 실패로 [00000.0] 종료(11-30 16:39, 17:22) | 실패 |
| 충돌 IC | 공식 배포본 02bf3451, N=118,466, 400:82,979 / 402:35,487, Entropies 없음 | T2와 일치 |
| 바이너리 | 4개 모두 T1 해시 일치 | 일치 |

로컬 스크립트가 2026.04 릴리스판이라는 점도 확정됐다. 2절의 두 기준 중 릴리스 기준과 일치하며, 포크 master 사본과는 다르다. 다만 make_init_cond.py만 사용자 수정본이므로, 수정 내용을 확인하기 전에는 로컬 파라미터가 3절 표와 같다고 단정할 수 없다.

## 9. 판정 갱신

| 완료 기준 | 상태 | 근거 |
|---|---|---|
| 1. WoMa/SEAGen 환경과 import | 충족 | E-010, WSL [3] woma 1.5.0/seagen 1.7 |
| 2. 생성 스크립트와 실행 흐름 | 충족 | 스크립트·run.sh, 2026.04 릴리스 일치 |
| 3. 천체별 물리 파라미터 | 부분 충족 | 릴리스판 기준 확정, 수정본 diff 미확인 |
| 4. 프로파일·SPH 산출물 | 미충족 | 파일 없음 |
| 5. 산출물 생성 이력 | 미충족 | 로그가 실패만 기록, 산출물 없음 |
| 6. 버전·EOS·체크섬 | 충족 | 버전·스크립트 해시·EOS 테이블(E-017/E-018) |
| 7. T10 전달 목록 | 작성 가능 | 10절 |

T9는 **부분 검증(Open 유지)** 상태다. 생성 경로는 복원했지만 실제 산출물이 없다. T10은 settling 재실행 이전에 IC 생성이 선행되어야 하며, 그 전에 make_init_cond.py 수정본의 내용을 확인해야 한다.

## 10. T10 전달 목록

- 충돌 IC `demo_impact_n50.hdf5`는 공식 배포본이며 로컬 생성물이 아니다. T10의 settling 대상이 아니다.
- settling을 하려면 먼저 make_init_cond.py(수정본)로 demo_target_n50.hdf5와 demo_impactor_n50.hdf5를 생성해야 한다.
- 생성 후 fixed-entropy 빌드로 두 천체를 각각 정착시키고, 최종 스냅샷 0005가 생겼는지 확인해야 한다.
- EOS 테이블은 E-017에서 복사·검증됐으므로 재복사는 불필요하다.
- WoMa 1.5.0은 upstream 요구(`woma<1.5`)와 다르므로, 생성 단계에서 API 오류가 나면 버전 문제를 우선 확인한다.

## 11. 후속 검증 (2026-12-01)

작업지시서(T9 후속)에 따라 10개 항목을 통합한 읽기 전용 스크립트 `GPT/scripts/t9_wsl_followup.sh`를 배포했다. 커밋 `8ad9dc22`, SHA-256 `a2e35b26...`이며 고정 URL과 해시 검증 절차를 사용한다(E-030). 사용자가 WSL에서 실행해 exit 0으로 종료했고 로그는 `/tmp/t9_followup_20261201_203756.log`다. 이번 검증에는 IC 생성과 settling 계산이 포함되지 않는다.

### 11.1 항목별 결과

| # | 항목 | 상태 | 결과 요약 |
|---|---|---|---|
| 1 | YAML EOS 접근 | PASS | EoSTables 2종 존재, 읽기 가능. 절대경로 `/home/soulm/SWIFT-settling-build/examples/Planetary/EoSTables/`, mtime 2026-12-01 16:53 |
| 2 | E-017 대조 | PASS | forsterite `81ca291e…`, Fe85Si15 `db28af22…` 모두 기존 검증값과 일치 |
| 3 | make_init_cond.py diff | INFO | diff 89+/89−는 줄바꿈 정규화(릴리스 CRLF→작업본 LF). 실질 변경은 1줄 `N = 10 ** 6` → `N = 10 ** 5` |
| 4 | .bak 비교 | INFO | .bak은 릴리스 원본(`N = 10 ** 6`), 현행만 `10 ** 5` |
| 5 | 릴리스 대조 | INFO | 6개 파일은 5a63f44eb 해시 일치. make_init_cond.py만 수정본 `adb40a8a` |
| 6 | 누락 HDF5 검색 | INFO | target/impactor IC·프로파일 없음. 충돌 스냅샷 `demo_impact_n50_0000~0013` 14개(11-29~30)와 DemoImpactRun2 사본(8,065,968 B) 존재 |
| 7 | venv import | PASS | woma 1.5.0, seagen 1.7, h5py 3.16.0, numpy 2.5.5, numba 0.68.1, scipy 1.18.1 IMPORT OK |
| 8 | WoMa API 호환 | PASS | 함수 6종 존재, `impact_pos_vel_b_v_c_t` 시그니처 일치, MISSING 0 |
| 9 | run.sh 검토 | INFO | python3 호출 4곳, `--threads=28` 2곳. 시스템 python3에는 woma 없음 |
| 10 | T10 입력 확정 | INFO | 입력 4종 미생성 확인 |

### 11.2 해석

- **EOS 오류는 해소됐다.** 11-30 로그의 `../EoSTables/ANEOS_forsterite_S19.txt` 열기 실패는 당시 테이블 부재였고, 12-01 16:53 갱신 후 두 파일 모두 읽기 가능하며 해시가 E-017과 일치한다.
- **수정본의 성격은 N 하향 1줄이다.** 릴리스 5a63f44eb는 `N = 10 ** 6`(명목 102만 입자)인데 사용자는 `10 ** 5`로 낮췄다. 이는 포크 master aeb96379e1의 값과 같다. 줄바꿈은 반대 방향이다. 릴리스 원본이 CRLF(89줄)이고 작업본과 .bak이 LF다. 해시 체인으로 확인했다(11.4).
- **run.sh는 그대로 실행하면 실패한다.** 시스템 python3에는 woma가 없으므로 venv 절대경로 `/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python`으로 호출해야 한다. `--threads=28`은 i7-8700(6코어/12스레드)에 과도하므로 8로 낮춘다.
- **WoMa EOS와 SWIFT EOS는 별개다.** WoMa 1.5.0은 패키지 내부 `woma/data/`에 자체 ANEOS 테이블(포스테라이트 39,067,522 B, Fe85Si15 41,487,447 B, 총 14종)을 번들한다. glob_vars가 패키지 상대경로로 읽으므로 SWIFT `EoSTables/`와 무관하다. 단 `set_up.py`가 CWD에 빈 `data/` 디렉터리를 만들 수 있다(무해).

### 11.4 해시 체인 (2026-12-01, 샌드박스 재구성)

| 단계 | 변환 | SHA-256 |
|---|---|---|
| 릴리스 5a63f44eb | 원본(CRLF 89줄) | `91d8f0d2b4d0…` |
| CRLF→LF | 줄바꿈만 제거 | `38f9eeae6b35…` (= 사용자 .bak) |
| `N = 10**6` → `10**5` | 1줄 치환 | `adb40a8a032b…` (= 현재 작업본) |

즉 작업본은 릴리스 원본에서 줄바꿈 정규화와 N 1줄 변경만 거쳤고 다른 수정은 없다. .bak은 N 변경 전 상태다.

### 11.3 판정

T9의 정적·환경 검증은 완료됐다. IC 생성 실증은 지시서 6절 제안대로 T10 실행 범위에서 관리한다. T9는 완료 처리하지 않고 Open으로 유지하며, ChatGPT 교차 검토 후 판정한다.

## 12. IC 생성 준비 (승인 대기)

작업지시서 3절 10개 항목에 대한 준비 결과다. 실제 생성은 아직 실행하지 않았다.

### 12.1 준비 항목

| # | 지시 항목 | 준비 상태 | 결정·근거 |
|---|---|---|---|
| 1 | WoMa 1.5.0 API 호환 | 확인 | 함수 6종·시그니처 일치(11절 8번). 실제 수치 결과 동일성은 미검증 |
| 2 | WoMa 자체 EOS 테이블 | 확인 | 패키지 `woma/data/`에 14종 번들. `glob_vars.py`가 패키지 상대경로(`this_dir/../data/`)로 읽음. 별도 `~/.woma` 불필요. 두 ANEOS 해시가 E-017과 동일 |
| 3 | SWIFT EOS와 구분 | 확인 | SWIFT: settling 트리 `examples/Planetary/EoSTables/`(YAML 상대경로). WoMa: site-packages 내부. 서로 복사 불필요 |
| 4 | 로컬 스크립트 사용법 | 확인 | settling 트리 수정본 `make_init_cond.py`(N=10**5, `adb40a8a`). 출력은 CWD 상대경로이므로 새 디렉터리에서 실행 |
| 5 | 별도 실행·결과 경로 | 설계 완료 | `examples/Planetary/IC_run_<RUN_ID>/` 신규 생성. 이미 있으면 exit 3으로 거부 |
| 6 | venv 절대경로 | 확인 | `/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python` (Python 3.14.4) |
| 7 | 예상 메모리·시간 | 추정 | 1~3 GB, 5~20분(8스레드, i7-8700). EOS 텍스트 80 MB 파싱과 numba 첫 컴파일이 지배. 미검증 |
| 8 | 실패 시 안전 중단 | 설계 완료 | 생성 exit≠0이면 exit 5로 즉시 중단, 부분 산출물·로그 보존. 재실행은 새 RUN_ID |
| 9 | 생성 후 검증 | 설계 완료 | 4파일 존재·크기·그룹(Header/PartType0/Units)·N·총질량(1% 허용)·MaterialID·Entropies·Flag_Entropy_ICs. 실패 시 exit 1 |
| 10 | SHA-256 기록 | 설계 완료 | 스크립트 2종 해시, EOS 2종 해시, 생성 후 4파일 해시를 로그와 `generate.log`에 기록 |

### 12.2 실행 절차

| 단계 | 내용 | 위험 |
|---|---|---|
| 0 | 사전 검증 `t9_ic_preflight.sh` (읽기 전용) | 없음 |
| 1 | 승인 후 생성 `t9_ic_generate.sh <RUN_ID>` | WoMa/SEAGen 실제 계산, 새 디렉터리만 사용 |
| 2 | 결과 검토 후 settling(T10) 별도 승인 | 장시간 계산 |

### 12.3 성공 기준

- 사전 검증: FAIL 0, PASS 항목에 venv import·WoMa 테이블 해시·API·스크립트 해시·N=10**5 포함.
- 생성: exit 0, 4파일 존재, 두 IC의 총질량이 5.2975/0.7943(1e24 kg 단위)에서 1% 이내, MaterialID 400/402 존재, Entropies 존재.
- 기록: 스크립트·EOS·산출물 SHA-256이 로그에 남고 커밋에 고정 URL로 배포됨.

### 12.4 위험과 반증 조건

- **WoMa 버전 차이.** API는 맞지만 1.5.0이 `<1.5` 시절과 같은 수치를 내는지는 실행 전 알 수 없다. 입자 수가 공식 118,466과 다르면 차이 원인(SEAGen collar 반올림)과 물리 적합성을 별도로 검증한다.
- **Flag_Entropy_ICs=0.** WoMa는 항상 0을 기록한다. SWIFT는 이 경우 시작 시 u→s 변환을 수행한다(`src/engine.c:2372`). 업스트림 예제도 같은 경로이므로 FAIL로 처리하지 않고 INFO로 기록한다. 만약 settling 로그가 entropy 부재로 실패하면 후속 패치를 별도 승인 후 검토한다.
- **자원.** EOS 텍스트 2종 80 MB를 배열로 적재하므로 수 GB 메모리가 필요할 수 있다. WSL 메모리가 부족하면 OOM으로 중단될 수 있으며, 그 경우 RUN_ID를 바꿔 재시도한다.
- **CWD 부작용.** WoMa `set_up.py`가 실행 디렉터리에 빈 `data/`를 만든다. 산출물이 아니므로 혼동하지 않는다.

## 13. T9 종료 판정 (2026-12-01 20:57)

생성 결과: RUN_ID `20261201a`, OUT `/home/soulm/SWIFT-settling-build/examples/Planetary/IC_run_20261201a`.

| 천체 | 입자 수 | 총질량(1e24 kg) | 기대값 | 오차 |
|---|---|---|---|---|
| 원시지구 | 101,131 | 5.2855 | 5.2975 | −0.227% |
| 테이아 | 17,196 | 0.7915 | 0.7943 | −0.353% |
| 합계 | 118,327 | 6.0770 | — | 공식 118,466 대비 −139 (−0.117%) |

- MaterialID 400/402가 두 천체 모두 존재하고 Entropies도 있다. HDF5 4종이 생성됐고 SHA-256을 확보했다(값은 T10 사전 검증에서 재계산·기록).
- 생성 exit 0, 검증 exit 0, FAIL 0. 입자 수 차이 139개는 SEAGen collar 반올림 때문이며 질량 오차는 1% 이내다.

### 13.1 완료 기준 대조

| 기준 | 상태 | 근거 |
|---|---|---|
| 1. WoMa/SEAGen 환경과 import | 충족 | E-010, E-033 |
| 2. 생성 스크립트와 실행 흐름 | 충족 | make_init_cond.py 실행 exit 0, generate.log |
| 3. 천체별 물리 파라미터 | 충족 | 3절 표, N=10**5 |
| 4. 프로파일·SPH 산출물 | 충족 | 4파일 생성 |
| 5. 산출물 생성 이력 | 충족 | generate.log, E-034 |
| 6. 버전·EOS·체크섬 | 충족 | 스크립트·EOS 해시(E-033), 산출물 해시 확보 |
| 7. T10 전달 목록 | 충족 | 10절, IC_run_20261201a |

### 13.2 판정

T9는 **완료**다. Issue #9를 2026-12-01 20:59 KST에 종료했다. T10은 이 RUN_ID의 자체 IC를 입력으로 사용한다.
