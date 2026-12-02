# T4 YAML 생성·SWIFT 실행 준비 장애 보고서

- 작성: Manus
- 작성일: 2026-12-02
- 대상: T4 YAML 실제 생성(15:45 승인)부터 SWIFT 세 번째 실행 명령 제공(16:05)까지
- 상태: **세 번째 실행 명령 제공 완료, 실제 실행 결과 미확인.** T4는 CONDITIONAL PASS 유지.

## 1. 요약

| 항목 | 결과 |
|---|---|
| YAML 실제 생성 | PASS (15:51, PASS=41 FAIL=0) |
| 첫 SWIFT 실행 (15:56) | FAIL, `Error: no parameter file was supplied.` |
| 원인 1 | `-f`는 파라미터 파일이 아니라 `--cpu-frequency` |
| 두 번째 실행 (16:03) | FAIL, `Error: At least one of --hydro, --external-gravity or --self-gravity must be chosen.` |
| 원인 2 | 실행 모드 플래그 누락. T10 성공 명령에는 `--hydro --self-gravity`가 있었다 |
| 수정 | 생성·실행 스크립트와 YAML 머리말을 `--hydro --self-gravity --threads=8` 위치 인자 명령으로 통일 |
| 현재 YAML (WSL) | 2,229 B, SHA-256 `cea49271...` (세 번째 명령 실행 시 재생성 예정) |
| 결합 HDF5 | 5,586,659 B, SHA-256 `af570fdf...` 불변 |
| 계산 산출물 | snapshots 0, restart 0, statistics 없음. 실제 시간 적분은 아직 시작되지 않음 |

두 번의 실패는 모두 **SWIFT를 시작하기 전 CLI 단계**에서 발생했다. YAML 본문 값과 결합 HDF5는 한 번도 변경되지 않았고, 계산 시간은 소비되지 않았다.

## 2. 타임라인

| 시각 | 사건 | 결과 |
|---|---|---|
| 15:42 | 실제 WSL YAML 사전점검 2차 | PASS=62 FAIL=0 |
| 15:45 | 사용자 승인 (86400 s, snapshot 3600 s, statistics 600 s, restart 1 h/onexit, YAML 생성) | — |
| 15:51 | YAML 실제 생성 (SHA `5f8a8d4e...`, 2,202 B) | PASS=41 FAIL=0 |
| 15:56 | 첫 SWIFT 실행 | FAIL, 파라미터 파일 없음 |
| 15:59 | `-f` 원인 확인·수정 (E-057) | 커밋 `83d52f34` |
| 16:02 | 머리말 수정판 재생성 (SHA `ea9efff1...`, 2,199 B) | PASS=41 FAIL=0 |
| 16:03 | 두 번째 SWIFT 실행 | FAIL, 모드 플래그 없음 |
| 16:05 | 플래그 반영 수정 (E-059) | 커밋 `4af4717c` |
| 16:05 | 세 번째 실행 명령 제공 | 실행 결과 미확인 |

## 3. 장애 1 — `-f`를 파라미터 파일로 오인

### 증상

```text
See the file examples/parameter_example.yml for an example of parameter file.
main:
Error: no parameter file was supplied.
SWIFT_EXIT=1
```

### 원인

SWIFT 2026.04 usage 출력에서 확인했다.

```text
Usage: swift [options] [[--] param-file]
    -f, --cpu-frequency=<str>   Overwrite the CPU frequency (Hz) to be
                                used for time measurements.
```

`-f`는 CPU 주파수 옵션이고 파라미터 파일은 **위치 인자**다. `-f t4_impact_r99.yml`은 파일명을 주파수 문자열로 소비해 파라미터 파일이 없는 상태가 됐다.

### 영향

- SWIFT는 YAML을 열지 않았다.
- snapshots·restart·statistics는 생성되지 않았다.
- 결합 HDF5와 YAML SHA-256은 실행 전후 동일했다.
- 실패 로그 8,007 B가 남았다. `swift_run_failed_20261202_155616.log`로 보존.

### 수정과 검증

| 대상 | 수정 |
|---|---|
| `t4_write_yaml.sh` | YAML 머리말 명령을 `swift -t 8 t4_impact_r99.yml`로 교체, 기대 SHA 갱신 |
| `t4_run_swift.sh` | 백그라운드·포그라운드 모두 위치 인자로 변경 |
| 문서 | `T4_YAML_PREFLIGHT.md`, `T4_SWIFT_RUN_PLAN.md`, `T4.md`, `PROJECT_STATUS.md`, `EXECUTION_LOG.md` (E-057) |

가짜 `swift`로 인자 `-t 8 t4_impact_r99.yml`가 전달되는 것을 확인했다. 재생성 결과는 2,199 B, SHA `ea9efff1...`, PASS=41 FAIL=0이었다.

## 4. 장애 2 — 실행 모드 플래그 누락

### 증상

```text
main:
Error: At least one of --hydro, --external-gravity or --self-gravity must be chosen.
SWIFT_EXIT=1
```

### 원인

SWIFT 2026.04는 실행 모드 플래그를 명시해야 한다. 같은 바이너리 계열로 T10 settling을 성공시킨 `GPT/scripts/t10_settling_run.sh` 214행은 다음 명령을 썼다.

```bash
"$SWIFT" --hydro --self-gravity --threads="$THREADS" "demo_${body}_n50.yml"
```

T4 명령에는 이 플래그가 빠져 있었다. 설정 파일이 `--with-hydro=planetary`로 빌드돼 있어도 실행 시 `--hydro`를 요구한다.

### 영향

- SWIFT가 YAML을 읽기 전에 종료됐다.
- snapshots·restart·statistics 없음, 입력 SHA 불변.
- 실패 로그 8,053 B가 남았다. `swift_run_failed_20261202_160353.log`로 보존 예정.

### 수정과 검증

| 대상 | 수정 |
|---|---|
| `t4_write_yaml.sh` | 머리말을 `swift --hydro --self-gravity --threads=8 t4_impact_r99.yml`로 교체, 기대 SHA `cea49271...` (2,229 B) |
| `t4_run_swift.sh` | 백그라운드·포그라운드 명령에 같은 플래그 추가 |
| 문서 | E-059, `T4_SWIFT_RUN_PLAN.md` 11절, `T4_YAML_PREFLIGHT.md` 11.4절 |

가짜 `swift`로 인자 `--hydro --self-gravity --threads=8 t4_impact_r99.yml`가 전달되는 것을 확인했다.

## 5. WSL 산출물과 보존 파일

현재 `DemoImpactRun3/`에는 다음 파일이 있다.

| 파일 | 크기 | 상태 |
|---|---:|---|
| `t4_combined_r99.hdf5` | 5,586,659 B | 불변, SHA `af570fdf...` |
| `t4_impact_r99.yml` | 2,199 B | 두 번째판 (`ea9efff1...`), 세 번째 명령에서 백업 후 재생성 |
| `t4_impact_r99.header_fix.bak_20261202` | 2,202 B | 첫 번째판 (`5f8a8d4e...`) |
| `swift_run_failed_20261202_155616.log` | 8,007 B | 첫 실패 로그 |
| `swift_run.log` | 8,053 B | 두 번째 실패 로그, 세 번째 명령에서 이름 변경 |

삭제된 파일은 없다. 세 번째 명령은 현재 YAML을 `t4_impact_r99.selfgrav_fix.bak_20261202`로, 실패 로그를 `swift_run_failed_20261202_160353.log`로 이름만 바꾼다.

## 6. Git 반영

| 커밋 | 내용 |
|---|---|
| `66ba7cb6` | 사전점검 실제 WSL PASS 기록 (E-055) |
| `7c177118` | YAML 생성 스크립트 |
| `e774e437` | 생성 명령 문서 |
| `97dc4041` | YAML 생성 PASS 기록 (E-056) |
| `20583b32` | 실행 계획·백그라운드 실행 스크립트 |
| `83d52f34` | `-f` 오류 수정 (E-057) |
| `580eacc2` | 머리말 수정판 재생성 PASS 기록 (E-058) |
| `4af4717c` | 모드 플래그 추가 (E-059) |

모두 origin master에 푸시했고, 작업 트리는 깨끗하다.

## 7. 남은 위험

| 위험 | 근거 | 대응 |
|---|---|---|
| YAML 파라미터 키 오류 | 아직 SWIFT가 YAML을 읽은 적이 없다 | 세 번째 실행에서 즉시 확인. 오류 시 키 이름을 소스와 대조 |
| HDF5 필드 불일치 | `SmoothingLength`·`InternalEnergy` 변환은 독립 검증 PASS | 실행 초반 `Error:` 확인. 원인별 수정 |
| EOS 테이블 경로 | `../EoSTables/` 존재 확인 | 실행 초반 로그 확인 |
| 계산 시간 예측 불가 | T10 10,000 s의 8.64배 | 1시간 restart로 중단 가능. 재개 명령은 SWIFT 인자 확인 후 제시 |
| Windows 절전 | WSL2 중단 위험 | 실행 중 절전 해제 권고 |
| 물리적 불안정 | 접촉 후 dt 급감 가능 | statistics·로그로 조기 판단 |

## 8. 다음 단계

1. 세 번째 실행 명령을 WSL에서 실행한다. (이미 승인된 포그라운드 방식)
2. 실행 전 확인과 YAML SHA `cea49271...` 검증을 통과하는지 본다.
3. SWIFT가 YAML을 읽고 시간 적분을 시작하는지 확인한다.
4. 시작되면 두 번째 터미널에서 `--status`로 statistics·스냅샷을 확인한다.
5. 종료 후 `SWIFT_EXIT=0`과 입력 SHA 불변을 확인하고, 스냅샷·통계·restart를 읽기 전용으로 검증한다.
6. 결과를 E-060 이후로 기록하고 T4 완료 여부를 판정한다.

## 9. 교훈

- SWIFT 옵션은 공식 usage 출력으로 확인해야 한다. `-f`를 파라미터 파일로 가정한 것은 근거 없는 추측이었다.
- 같은 버전으로 성공한 기존 명령(T10 settling)을 먼저 대조했어야 했다. 모드 플래그 누락은 그 대조로 바로 잡을 수 있었다.
- YAML 머리말에 실행 명령을 넣으면 그 명령도 검증 대상이다. 머리말이 틀리면 문서가 아니라 함정이 된다.
- 실패 로그와 이전 YAML을 이름만 바꿔 보존한 덕분에 두 번의 실패를 같은 근거로 재분석할 수 있었다.
