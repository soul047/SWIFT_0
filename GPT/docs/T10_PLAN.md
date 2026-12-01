# T10 settling 실행 계획 — 자체 생성 IC (RUN_ID 20261201a)

- 작성: Manus, 2026-12-01
- 상태: v2 검토 반영 완료(2026-12-01), 사용자 승인 대기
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
| restart | `enable: 1`, `onexit: 1`, `delta_hours: 0.5` (Restarts 블록 내부에만, 파일 `restart_000000.rst` 형식) |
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
| 재개 실패 | 새 RUN_ID로 처음부터 재실행. 기존 디렉터리·로그는 보존 |
| 디스크·OOM 중단 | 로그 마지막 20줄 확인 후 RUN_ID를 바꿔 재시도 |

`--restart`는 인자 없는 플래그이며 YAML은 위치 인자로 준다(README 103행). restart 파일명은 `src/restart.c:69`의 `%s/%s_%06d.rst` 규칙을 따르므로 `<run dir>/restart_000000.rst`로 예상한다. 실제 재개 시험은 아직 하지 않았다(NOT TESTED).

## 6. 성공 기준

- 두 천체 모두 SWIFT exit 0, 스냅샷 6개(0000~0005), 검증 FAIL 0.
- 산출물: `settling_run_<RUN_ID>_<body>/snapshots/demo_<body>_n50_0000~0005.hdf5`. 스크립트는 `snapshots/`와 실행 디렉터리 루트를 모두 탐색해 실제 위치를 로그에 남긴다.
- 후속 T4 충돌 IC 조립은 `make_impact_init_cond.py`가 이 스냅샷 0005를 읽는다.

## 7. 스크립트

| 용도 | 파일 | SHA-256 |
|---|---|---|
| 사전 검증(읽기 전용) | `GPT/scripts/t10_settling_preflight.sh` | `7c8d339dcb9f11b9f6784a7b189408b8f4a3be0ac22dcaefa2b17f79b41ed1f5` |
| 실행·검증 | `GPT/scripts/t10_settling_run.sh` | `e0bf53936c5ce857fdbb49fb6c6504be86ec58d7256d9cd7202697f452a5ce50` |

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
