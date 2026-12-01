# T10 settling 실행 계획 — 자체 생성 IC (RUN_ID 20261201a)

- 작성: Manus, 2026-12-01
- 상태: 실행 준비 완료, 사용자 승인 대기
- 입력: `/home/soulm/SWIFT-settling-build/examples/Planetary/IC_run_20261201a/`의 자체 생성 IC 4종
- 빌드: 기존 fixed-entropy settling 바이너리 `/home/soulm/SWIFT-settling-build/swift` 유지, 재빌드 없음

## 1. 실행 설계

| 항목 | 결정 |
|---|---|
| 천체 | 원시지구(target), 테이아(impactor) 순차 실행 |
| 실행 디렉터리 | `examples/Planetary/settling_run_20261201a_target/`, `..._impactor/` (신규) |
| YAML | 원본을 복사해 `InitialConditions:file_name`만 `../IC_run_20261201a/...`로 교체 |
| EOS 경로 | 원본 `../EoSTables/...` 유지. 실행 디렉터리가 `examples/Planetary/` 바로 아래라 원본과 동일한 상대관계 |
| 스레드 | `--threads=8` |
| restart | `enable: 1`, `onexit: 1`, `delta_hours: 0.5` (중단 대비, 파일 형식 `*.rst`) |
| 로그 | 각 디렉터리 `run.log` |
| 덮어쓰기 | 디렉터리 존재 시 exit 3으로 거부. 기존 HDF5·로그·소스·바이너리 불변 |

## 2. 경로 관계 검증

| 실행 위치 | 상대경로 | 해석 결과 |
|---|---|---|
| `settling_run_20261201a_target/` | `../EoSTables/ANEOS_forsterite_S19.txt` | `examples/Planetary/EoSTables/...` |
| 동일 | `../EoSTables/ANEOS_Fe85Si15_S20.txt` | 동일 |
| 동일 | `../IC_run_20261201a/demo_target_n50.hdf5` | IC 디렉터리 |
| `settling_run_20261201a_impactor/` | `../IC_run_20261201a/demo_impactor_n50.hdf5` | IC 디렉터리 |

사전 검증 스크립트가 이 표의 모든 경로를 `readlink -f`로 확인한다.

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
| 재개 | `cd settling_run_... && ../../../swift --hydro --self-gravity --threads=8 --restart demo_<body>_n50.yml` |
| 재개 실패 | 새 RUN_ID로 처음부터 재실행. 기존 디렉터리·로그는 보존 |
| 디스크·OOM 중단 | 로그 마지막 20줄 확인 후 RUN_ID를 바꿔 재시도 |

`--restart` 경로는 소스의 `-r, --restart` 옵션과 `.rst` 파일 규칙을 근거로 하며, 실제 재개 시험은 아직 하지 않았다(NOT TESTED).

## 6. 성공 기준

- 두 천체 모두 SWIFT exit 0, 스냅샷 6개(0000~0005), 검증 FAIL 0.
- 산출물: `settling_run_20261201a_<body>/snapshots/demo_<body>_n50_0000~0005.hdf5`.
- 후속 T4 충돌 IC 조립은 `make_impact_init_cond.py`가 이 스냅샷 0005를 읽는다.

## 7. 스크립트

| 용도 | 파일 | SHA-256 |
|---|---|---|
| 사전 검증(읽기 전용) | `GPT/scripts/t10_settling_preflight.sh` | `90276827e7322ac2aa62ec036550314d8237f8b7c1297423cac11f2a6787e7f2` |
| 실행·검증 | `GPT/scripts/t10_settling_run.sh` | `d7a9d8c9d3b72c0f9c166ebb8f49263a52806c1a92182c8083985a53eac8962e` |

배포는 커밋 SHA에 고정된 URL과 SHA-256 검증을 사용한다(EXECUTION_LOG E-035).

## 8. 사전 검증 버그 수정 (2026-12-01, E-036)

첫 실행에서 FAIL 4건이 나왔고 원인은 스크립트 쪽이었다. 아직 없는 실행 디렉터리를 경유하는 `readlink -f "$RUN_DIR/../..."`가 빈 값을 반환해 EOS·IC 상대경로 4건이 FAIL로 오판됐다. 실행 디렉터리는 `$BASE` 바로 아래에 생기므로 `$BASE/...`로 계산하도록 고쳤다. 수정본은 가짜 트리에서 PASS=13, FAIL=0으로 확인했다.
