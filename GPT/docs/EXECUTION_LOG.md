# 실행 기록 및 재실행 장부

이 문서는 계산을 반복한 이유, 당시 상태, 변경 사항을 기록한다. 확인되지 않은 성공은 성공으로 기록하지 않는다.

## E-001 — 원시지구 settling

- 상태: 사용자 완료 보고
- 작업 폴더: /home/soulm/SWIFT-settling-build/examples/Planetary/DemoImpactInitCond
- 목적: 테이아와 충돌하기 전 원시지구 입자 집합의 동역학적 정착
- 사용 빌드: settling용 fixed entropy 활성화
- 최종 로그/HDF5 검증: 미첨부

## E-002 — 테이아 settling

- 상태: 사용자 완료 보고
- 작업 폴더: 위와 동일한 settling 작업 영역
- 목적: 원시지구와 충돌할 테이아 입자 집합의 동역학적 정착
- 사용 빌드: settling용 fixed entropy 활성화
- 최종 로그/HDF5 검증: 미첨부

## E-003 — impact 초기조건 생성

- 상태: 사용자가 초기 조건 준비 완료 보고
- 기대 파일: demo_impact_n50.hdf5
- 나중에 확인된 원본 위치: /home/soulm/SWIFT/examples/Planetary/DemoImpact/demo_impact_n50.hdf5
- WoMa 설치/버전 및 생성 provenance: 현재 미검증

## E-004 — 첫 충돌 실행 시도

- 실행 폴더: /home/soulm/SWIFT/examples/Planetary/DemoImpactRun2
- YAML: demo_impact_n50.yml
- 입력 파일 설정: demo_impact_n50.hdf5
- 결과: 실패
- 로그 핵심 오류: errno = 2, No such file or directory
- 원인: 상대경로 입력 파일이 실행 폴더에 존재하지 않았음
- 계산은 입력 파일을 읽는 단계에서 중단. 정상 충돌 실행으로 간주하지 않음.

## E-005 — 입력 HDF5 복사 및 검사

- 원본: /home/soulm/SWIFT/examples/Planetary/DemoImpact/demo_impact_n50.hdf5
- 대상: /home/soulm/SWIFT/examples/Planetary/DemoImpactRun2/demo_impact_n50.hdf5
- 복사 결과: 성공, 7.7 MB
- h5py 검사: 성공
- 확인 그룹: Header, PartType0, RuntimePars, Units
- Header 입자 수: 118,466
- 물리량 전체 검증: 미완료

## E-006 — 잘못된/미확인 venv 경로 활성화 시도

- 시도한 경로: /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/activate
- 결과: 파일 없음 오류
- 주의: 이는 해당 경로를 활성화하지 못했다는 뜻이다. 모든 .venv 또는 모든 가상환경에 WoMa가 없다는 뜻은 아니다.

## E-007 — 시스템 Python 패키지 진단

- Python: /usr/bin/python3
- 버전: 3.14.4
- woma, seagen, numba, scipy: 시스템 Python에서 찾을 수 없음
- numpy: 2.3.5
- h5py: 3.15.1
- 이 결과를 .venv 상태로 일반화하지 않는다.

## E-008 — Flask 뷰어 연결 실패 (과거)

- 대상 앱: /home/soulm/SWIFT/universe_simulator
- 포트: 8765
- 관찰: 포트 미수신, Flask 프로세스 없음, 브라우저 ERR_CONNECTION_REFUSED
- 상태: 미해결
- 이는 초기조건 입력 누락과 별개의 문제다.

## 재실행 정책

충돌 계산 전에 반드시 기록:
- RUN_ID
- 시작/종료 시각 및 exit code
- 바이너리 절대경로와 configure 옵션
- YAML 및 입력 HDF5 SHA256
- Python/WoMa/SEAGen 버전과 venv 경로
- EOS 모델·테이블
- 출력 디렉터리, 로그 이름
- 생성 스냅샷 수와 파일 크기

기존 결과를 덮어쓰지 말고 고유 RUN_ID별 출력 폴더를 사용한다.


## E-009 — 기존 프로젝트 .venv 및 WoMa 패키지 확인 (2026-12-01)

사용자가 GPT/scripts/diagnose_python_envs.sh를 실행해 기존 가상환경을 발견했다.

- venv: `/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv`
- interpreter: `.../.venv/bin/python`
- Python: 3.14.4
- WoMa: 1.5.0
- SEAGen: 1.7
- NumPy: 2.5.5
- Numba: 0.68.1
- h5py: 3.16.0
- SciPy: 1.18.1
- Matplotlib: 3.11.2
- Flask: 3.1.3

모듈 경로와 배포판 버전 메타데이터가 venv의 site-packages 아래에서 확인됐다. 이 스크립트는 모듈을 실제 import하지 않았으므로 import 및 초기조건 생성 코드의 실행 검증은 다음 단계다.

중요: 이전 시스템 Python 검사(/usr/bin/python3)에서 WoMa가 보이지 않았던 것은 별도 환경이기 때문이다. 프로젝트 .venv에 WoMa가 설치되어 있으므로 재설치하지 않는다.


## E-010 — 기존 .venv Python 패키지 실제 import 검사 통과 (2026-12-01)

- 실행 interpreter: `/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python`
- 검사 스크립트: `/tmp/verify_python_stack.py` (새 정본 `GPT/scripts/verify_python_stack.py`에서 다운로드)
- 사용자 실행 결과: WoMa, SEAGen, NumPy, Numba, h5py, SciPy, Matplotlib, Flask 전체 `IMPORT OK`
- 최종 출력: `All requested imports succeeded.`
- 판정: 기존 프로젝트 .venv에서 8개 모듈의 실제 import 성공
- 범위 제한: WoMa/SEAGen 초기조건 생성 기능, SWIFT 바이너리 빌드 옵션, EOS 테이블의 실제 연동은 아직 검증하지 않음


## E-011 — SWIFT 실행 파일 존재·실행 권한 확인 (2026-12-01)

사용자가 Ubuntu Bash에서 확인:
- `/home/soulm/SWIFT/swift`: 존재, 실행 권한 있음 (`-rwxr-xr-x`), 1.7 MB, 수정 시각 Nov 29 20:09
- `/home/soulm/SWIFT-settling-build/swift`: 존재, 실행 권한 있음 (`-rwxr-xr-x`), 1.7 MB, 수정 시각 Nov 30 16:29

판정: 두 바이너리 경로 및 실행 권한 확인 완료. 빌드 옵션과 planetary hydro/EOS/fixed-entropy 설정은 아직 미검증.


## E-012 — SWIFT Planetary 및 fixed-entropy configure 설정 확인 (2026-12-01)

사용자 제공 `config.log`, `config.status`, `config.h` 출력 확인.

### 충돌용 `/home/soulm/SWIFT`
- configure 옵션: `--with-hydro=planetary --with-equation-of-state=planetary --with-hdf5 --with-gsl --with-metis`
- config.status의 ac_cs_config에도 같은 옵션 기록
- config.h: `#define EOS_PLANETARY 1`
- fixed-entropy 옵션은 없음

### 정착용 `/home/soulm/SWIFT-settling-build`
- configure 옵션: 위 옵션에 `--enable-planetary-fixed-entropy` 추가
- config.status의 ac_cs_config에도 같은 옵션 기록
- config.h: `#define EOS_PLANETARY 1`

판정: 두 configure 설정은 목표 역할 구분(impact fixed-entropy 비활성, settling fixed-entropy 활성)과 일치한다. 실제 바이너리의 관련 전처리 매크로/코드 포함은 추가 확인 대상으로 남긴다.


## E-013 — 두 SWIFT 빌드의 EOS 디렉터리 및 대표 테이블 확인 (2026-12-01)

사용자가 Ubuntu Bash에서 확인:
- Impact `/home/soulm/SWIFT/examples/Planetary/EoSTables`: 디렉터리 존재. `ANEOS_forsterite_S19.txt` (38 MB), `ANEOS_Fe85Si15_S20.txt` (40 MB) 모두 존재.
- Settling `/home/soulm/SWIFT-settling-build/examples/Planetary/EoSTables`: 디렉터리는 존재하지만 위 두 파일은 해당 경로에서 누락.

판정: EOS 테이블 확인은 부분 완료. Settling YAML의 EOS 경로가 실제로 이 폴더를 가리키는지, 또는 공유/대체 테이블 경로를 참조하는지 확인하기 전에는 파일을 복사하거나 링크하지 않는다.


## E-014 — Settling YAML의 EOS 상대경로 추적 (2026-12-01)

사용자가 제공한 검색 결과:
- `demo_target_n50.yml` 및 `demo_impactor_n50.yml`은 `../EoSTables/ANEOS_forsterite_S19.txt`, `../EoSTables/ANEOS_Fe85Si15_S20.txt`를 참조한다.
- settling tree 아래 `examples/Planetary/EoSTables`에는 해당 파일이 검색되지 않았다.
- impact tree `/home/soulm/SWIFT/examples/Planetary/EoSTables`에는 두 테이블이 존재한다.

판정: settling YAML의 상대경로가 일반적인 `DemoImpactInitCond` 실행 위치를 기준으로 해석될 경우 대상 파일이 없다. 실제 이전 실행 working directory 및 로그를 확인하기 전에는 과거 settling이 실패했다고 단정하지 않는다. 파일 복사나 링크 변경은 하지 않았다.

별도 관찰: `DemoImpact/demo_impact_n50.yml`의 forsterite 설정 키가 다른 YAML 및 `used_parameters.yml`의 키와 다르게 보인다. T3에서 키 이름과 실제 파서 인식 여부를 확인한다.


## E-014 보완 — Settling YAML의 EOS 상대경로 실제 접근 실패 (2026-12-01)

사용자가 정착 계산 디렉터리 `/home/soulm/SWIFT-settling-build/examples/Planetary/DemoImpactInitCond`에서 아래 두 파일을 검사했다.
- `../EoSTables/ANEOS_forsterite_S19.txt`: `READABLE: NO`
- `../EoSTables/ANEOS_Fe85Si15_S20.txt`: `READABLE: NO`

해석된 경로는 `/home/soulm/SWIFT-settling-build/examples/Planetary/EoSTables/` 아래다. 현재 이 위치에서 정착용 YAML의 두 EOS 참조를 읽을 수 없다.

아직 원인을 확정하지 않았다. 빈 디렉터리인지, broken symlink인지, Git 추적 파일 누락인지, 과거 실행 당시 다른 working directory/테이블 위치를 사용했는지 추가 조사한다. 파일 복사나 링크 변경은 수행하지 않았다. 과거 settling 완료 보고는 유지하며 현재 상태만으로 과거 실행 결과를 부정하지 않는다.


## E-015 — EOS 폴더 파일 유형 및 내용 비교 (2026-12-01)

사용자가 두 EoSTables 폴더의 `ls -lah` 및 `find` 결과를 제공했다.

Impact tree `/home/soulm/SWIFT/examples/Planetary/EoSTables`에는 총 약 154 MB의 테이블 데이터가 있으며, ANEOS forsterite 38 MB 및 ANEOS Fe85Si15 40 MB를 포함한 다수의 EOS 일반 파일(`f`)이 존재한다.

Settling tree `/home/soulm/SWIFT-settling-build/examples/Planetary/EoSTables`에는 약 12 KB의 디렉터리 엔트리와 실행 권한이 있는 `get_eos_tables.sh`만 존재한다. EOS 테이블 파일과 심볼릭 링크는 없다.

다음 단계: 두 `get_eos_tables.sh`의 내용을 읽고 원본 URL, 다운로드 파일명/경로, 체크섬 검증 여부를 검토한다. 스크립트는 아직 실행하지 않았다.


## E-016 — EOS 다운로드 스크립트 비교 (2026-12-01)

사용자가 두 `get_eos_tables.sh` 파일을 비교했다.
- Impact SHA256: `aa84863e12a682da477570665ccf1aea8ec092ae37b9aa021ec8766499f7a362`
- Settling SHA256: `aa84863e12a682da477570665ccf1aea8ec092ae37b9aa021ec8766499f7a362`
- 본문 동일. 공식 `virgodb.cosma.dur.ac.uk/swift-webstorage/EoS/`의 14개 테이블을 wget으로 현재 working directory에 저장.
- 체크섬 검증 또는 `set -e` 기반 실패 중단은 스크립트에 없음.

실행은 보류했다. 이미 impact EOS 폴더에 필요한 ANEOS 테이블 두 개가 있으므로, settling EOS 폴더에 두 파일만 비덮어쓰기 복사한 뒤 source/destination SHA256 비교로 byte-identical 여부를 검증한다.


## E-017 — ANEOS EOS 파일 복구 및 SHA256 일치 확인 (2026-12-01)

사용자가 Impact EoSTables에서 Settling EoSTables로 아래 파일을 복사한 뒤 SHA256과 `cmp`를 비교했다.

- `ANEOS_forsterite_S19.txt`: 양쪽 SHA256 `81ca291e96262aea8f1006233a01764f96bac703d37533c65b27d7ed4013f1c7`; `IDENTICAL`.
- `ANEOS_Fe85Si15_S20.txt`: 양쪽 SHA256 `db28af227d7f9f8be58dac5f55581122966a8a05ee7caee035a2a02c91cf44a4`; `IDENTICAL`.

최종 출력 `EOS COPY AND VERIFICATION COMPLETE`. 따라서 두 settling EOS 파일은 impact 원본과 바이트 단위로 동일하다. YAML 기준 상대경로에서 실제 읽기 테스트는 다음 단계다.


## E-018 — Settling YAML 상대경로 EOS 읽기 검사 통과 (2026-12-01)

사용자가 `/home/soulm/SWIFT-settling-build/examples/Planetary/DemoImpactInitCond`에서 YAML이 지정한 상대경로를 검사했다.

- `../EoSTables/ANEOS_forsterite_S19.txt`: `READABLE: YES`, 실제 경로 확인, 약 38 MB
- `../EoSTables/ANEOS_Fe85Si15_S20.txt`: `READABLE: YES`, 실제 경로 확인, 약 40 MB
- 최종 결과: `EOS YAML PATH VERIFICATION PASSED`

E-017의 source/destination SHA256 일치 결과와 결합해 두 EOS 파일의 복사 무결성과 정착 YAML 상대경로 접근성이 모두 확인됐다.


## E-019 — Flask/h5py import 및 snapshot HDF5 확인 (2026-12-01)

사용자가 기존 .venv에서 `universe_simulator/app.py` 진단 코드를 실행했다.
- h5py 3.16.0, NumPy 2.5.5, Flask 3.1.3 import 성공
- Flask app module import 성공
- 활성 DATA_DIR: `/home/soulm/SWIFT/examples/Planetary/DemoImpact/snapshots`
- 매칭 스냅샷: 14개
- DemoImpact input과 DemoImpactRun2 input 모두 HDF5 open 및 `PartType0/Coordinates (118466, 3)` 확인
- DemoImpact snapshot 0000 및 0001 모두 HDF5 open 및 Coordinates 존재 확인
- DemoImpactRun2/snapshots 패턴 일치 파일은 0개

판정: 현재 증거상 Python/h5py 설치 및 app import 문제는 재현되지 않았다. 기본 viewer 경로는 기존 DemoImpact의 14개 snapshots를 가리킨다. Run2 snapshots는 비어 있다. Flask route HTTP status/read_snapshot 결과 검사는 다음 단계다.


## E-020 — Flask test client HTTP 응답 검사 통과 (2026-12-01)

사용자가 프로젝트 .venv Python으로 Flask test client를 실행했다.
- `/` → HTTP 200
- `/health` → HTTP 200, status=ok, data_dir_exists=true
- `/api/snapshots` → HTTP 200, 기존 DemoImpact snapshots 14개
- `/api/snapshot/0` → HTTP 200, 파일 `demo_impact_n50_0000.hdf5`, particle count 118,466, total 118,466, positions array length 355,398

판정: 현재 활성 DATA_DIR의 기존 snapshots에 대한 Flask route 및 HDF5 snapshot parsing이 test client에서 성공했다. 실제 TCP 서버 프로세스의 port 8765 LISTEN 여부는 별도 검증이므로 완료로 처리하지 않는다.


## E-021 — 실제 Flask 서버·TCP 포트·실제 HTTP 경로 통과 (2026-12-01)

사용자가 로컬 WSL 터미널에서 기존 프로젝트 venv Python으로 Flask 서버를 백그라운드 실행했다.
- 실행 파일: `/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python`
- 앱: `/home/soulm/SWIFT/universe_simulator`
- PID: `54501`
- 로그: `/tmp/swift-viewer-8765.log`
- PID 기록: `/tmp/swift-viewer-8765.pid`
- TCP: `127.0.0.1:8765 LISTEN`
- `/health`: HTTP 200, data_dir_exists=true

실제 HTTP 클라이언트(urllib) 결과:
- `/` → HTTP 200, HTML 3052 bytes
- `/health` → HTTP 200, status=ok, data_dir_exists=true
- `/api/snapshots` → HTTP 200, snapshot count 14, 첫 파일 `demo_impact_n50_0000.hdf5`
- `/api/snapshot/0` → HTTP 200, particle count 118,466, position values 355,398

최종 출력: `ALL LIVE HTTP ROUTES PASSED`.

브라우저 화면에서도 `http://127.0.0.1:8765/` 접속, SWIFT 데이터 연결됨 표시, 첫 스냅샷 1/14 및 118,466개 표시가 확인됐다. 시간 재생·프레임 이동 및 장면 변화는 아직 검증하지 않았다.

판정: Flask 프로세스 시작, TCP LISTEN, 실제 HTTP 네 라우트, 첫 스냅샷 HDF5 API 응답까지 성공. 외부 공개는 검증하지 않았다.

## E-022 — Impact SWIFT 재빌드 성공 (2026-12-01)

기존 바이너리 네 개를 `/home/soulm/SWIFT-build-backups/20261201-172524`에 백업하고 모두 `cmp`로 검증했다.
- SWIFT/swift: BACKUP VERIFIED
- SWIFT/swift_mpi: BACKUP VERIFIED
- SWIFT-settling-build/swift: BACKUP VERIFIED
- SWIFT-settling-build/swift_mpi: BACKUP VERIFIED

Impact 디렉터리에서 `make -j8` 실행 성공.
- 결과: `BUILD SUCCESS`
- `swift`: 2026-12-01 17:27:17, 1,712,160 bytes
- `swift_mpi`: 2026-12-01 17:27:24, 2,401,816 bytes
- 빌드 옵션 의도: EOS_PLANETARY 활성, PLANETARY_FIXED_ENTROPY 비활성

후속 확인 사항: `make -q`로 최신 여부 재검증 및 실행 파일의 버전/빌드 기능 확인. Settling build는 별도 단계로 미실행.

## E-023 — Codex Impact 재빌드 및 Make 최신 상태 검증 (2026-12-01)

사용자가 전달한 Codex 실행 보고서 기준:
- `/home/soulm/SWIFT`, detached HEAD `5a63f44eb`, 공식 origin 유지.
- `make -j1 V=1` 종료 코드 0, `make -q` 전 1 → 후 0. config.h의 앞선 touch에 따른 정상 재컴파일 요구 해소. 소스 수정 불필요.
- swift 1,712,160 bytes (17:54:20 KST), swift_mpi 2,401,816 bytes (17:54:59 KST), 실행 권한 755. EOS_PLANETARY=1, PLANETARY_FIXED_ENTROPY 비활성화 설정 재확인.
- 빌드 산출물 850개 갱신; LTO 직렬 처리 경고 2건, 빌드 성공. 기존 추적 파일 diff, 미추적 파일 크기·시각 및 설정 파일 체크섬 전후 일치 보고. Settling 바이너리 2개는 기존 백업과 일치.
- 원래 4개 백업 보존. 직전 Impact 바이너리 추가 백업 및 cmp 검증 위치: `/tmp/SWIFT-impact-codex.yeVuG9Ho/` (임시 경로). build.log, build.exit, changed-files.txt, make-query.exit도 이 위치에 있다고 보고됨.
- 판정: Impact 컴파일·링크·Make 최신 상태 통과. 원본 WSL 로그는 ChatGPT에서 직접 열지 못했으므로 사용자 전달 보고서에 근거한다. 실행 바이너리의 실제 기능 출력 및 Settling 최종 빌드 검증은 남아 있다. 물리 계산은 아직 승인하지 않는다. 임시 로그/백업은 지속 보관 위치에 복사·검증할 필요가 있다.


## E-024 — Settling 및 양쪽 바이너리 기능 검증 (2026-12-01)

사용자 전달 Codex 보고서 기준: 양쪽 detached HEAD 5a63f44eb, 공식 origin 유지. PLANETARY_SPH=1, EOS_PLANETARY=1, HDF5/GSL/METIS 활성. Settling만 PLANETARY_FIXED_ENTROPY=1. 네 바이너리 --help 종료 0, SWIFT 2026.04, GCC 15.2.0, HDF5 1.14.6, GSL 2.8; MPI Open MPI 5.0.10 및 METIS 5.1.0. Settling 배너 fixed-entropy 옵션 및 전처리 s_fixed/필수 Entropies 확인. 실제 settling 물리 동작은 미검증.

Settling make -j1 V=1 종료 0, 컴파일/링크 0건. 일반 make -q 전후 1. stamp-h1이 config.h보다 약 2.2ms 최신; 헤더 존재 확인 규칙이 실제 파일을 갱신하지 않음. src 최신 검사와 config.h를 오래된 것으로 간주한 개별 진단 쿼리는 0. 일반 make -q 1은 실제 컴파일 실패 증거가 아님. 기존 파일 변경 0개 보고. T1 최신 상태 기준 부분 충족, open 유지. 생성 헤더 규칙 변경이나 재빌드는 별도 승인 후 판단.

바이너리 SHA256 접두부: Impact swift 0b6c02127ae3, swift_mpi c69873fb3d11; Settling swift d1b6e353e361, swift_mpi d3c3dbd557b1. 모두 755. 영구 보관 및 SHA256 검증 보고: /home/soulm/SWIFT-build-backups/T1-impact-codex.OS54oAjU 및 /home/soulm/SWIFT-build-backups/T1-settling-codex.doB0iwve. 원본 로컬 로그는 ChatGPT가 직접 열지 못했으며 사용자 전달 보고서에 근거한다.


## E-025 — Automake 생성 헤더 의존성 감사 (2026-12-01)

사용자 전달 Codex 보고서 기준: Automake 1.18.1 기본 AC_CONFIG_HEADERS([config.h]) 생성 규칙에서 config.h: stamp-h1 의존성이 발생한다. config.status는 동일 내용 헤더를 보존하고 stamp를 기록한다. Settling stamp가 약 2.2ms 최신이어서 일반 make -q=1이지만 실제 make -j1 V=1은 두 차례 모두 0, 컴파일·링크 각각 0건. Impact와 Settling 규칙 동일. 임시 환경의 order-only 의존성 실험은 실제 헤더 변경 시 동일 실행에서 오브젝트 갱신 누락을 보여 적용하지 않았다. 생성 파일 및 소스 수정 없음. 양쪽 Git 상태, 설정, 바이너리 체크섬 전후 일치. Settling swift/swift_mpi --help=0, SWIFT 2026.04 및 fixed-entropy 옵션 재확인. 감사 증거: /home/soulm/SWIFT-build-backups/T1-settling-header-audit.Iu6x6WjF (SHA256 검증 보고). 원본 로컬 로그는 ChatGPT 직접 확인 불가.

권장 완료 기준 보완: 일반 make -q=0 또는 원인이 확인된 헤더 존재 확인 규칙에 한하여 실제 반복 make=0, 컴파일·링크 0건, 설정 및 바이너리 체크섬 일치, 실행 정보 검증을 함께 만족하면 증분 빌드 검증 통과로 인정. make -q=1 일반화 금지. 기존 엄격 기준 변경은 사용자 승인 대기; T1 open 유지. 실제 물리 계산은 T10/T4에서 별도 검증.
## E-026 — T2 충돌 초기조건 물리량 검증 (2026-12-01)
대상: demo_impact_n50.hdf5 8,065,968 B, SHA-256 02bf3451c0979661f7562083aa7970d79eefa472ce74775e4c6d47ca9e2a0f39 (공식 배포본). 읽기 전용 분석. 입자 118,466개를 x좌표 점프(1.73→22.68) 기준으로 표적 101,340 / 충돌체 17,126으로 분리.
질량 0.885516 / 0.132783 M⊕ (목표 0.887/0.133, −0.17%). 상대속도 5.2196 km/s 대 분리거리 탈출속도 5.2153 km/s(비 1.0008). RK4 상대운동 적분으로 접촉까지 3601.5 s. 접촉 충돌변수 7,060.6 km, b/(R_t+R_i)=0.70768, 충돌각 45.047°, 접촉속도 9.0205 km/s = 탈출속도. 근점 4,996.7 km < 접촉반경 9,976 km로 충돌 성립.
MaterialID 400/402, 층 질량비 70.05/29.95 및 70.00/30.00(입력 0.7/0.3). SWIFT sesame.h 이중선형 보간 재현으로 전 입자 압력 재계산: forsterite 중앙오차 5.7e-5·최대 3.3e-3, Fe85Si15 8.9e-6·최대 4.1e-4.
Entropies 데이터셋 부재, Flag_Entropy_ICs=0. 충돌 빌드에는 영향 없음, T10 fixed-entropy 입력으로는 부적합. 현재 생성 스크립트의 명목 입자 수 약 102,000과 달라 공식 배포본으로 판단. 사용자 사본 해시 일치 확인(2026-12-01). settling provenance는 미확인. T2 판정: 통과.

## E-027 — T1 종료 판정: 대체 기준 승인 (2026-12-01)
사용자 승인으로 T1을 대체 기준으로 종료한다. 엄격 기준(Settling 일반 make -q=0)은 Automake 1.18.1의 `config.h: stamp-h1` 규칙 때문에 config.status 실행마다 재발하여 재현 가능한 통과가 불가능하다. order-only 의존성 실험은 실제 헤더 변경이 같은 실행의 오브젝트 갱신에 반영되지 않아 폐기했다(E-025).
승인 기준: 실제 `make -j1 V=1` 종료 0(Settling 2회), 컴파일·링크 0건, 실행 전후 바이너리 SHA-256 일치, `--help` 종료 0과 SWIFT 2026.04·fixed-entropy 배너 확인. 근거는 E-024, E-025이며 증거 보관은 /home/soulm/SWIFT-build-backups/T1-settling-header-audit.Iu6x6WjF(SHA256SUMS 포함)다.
`make -q=1`을 일반화하지 않는다. 이 면제는 원인이 확인된 config.h/stamp-h1 규칙에만 한정한다. 이슈 #1을 종료하고 다음 단계 T3로 넘어간다. T2는 사용자 WSL 사본 해시 일치 확인으로 확정됐다(E-026 갱신).

## E-028 — Manus CLI 환경 식별 및 로컬 연동 기능 조사 (2026-12-01, Manus)

T9 선행 작업으로 작업지시서(추가 작업지시)에 따라 Manus 터미널 환경을 읽기 전용으로 식별했다.

- 호스트명 2754a50f3150, Ubuntu 24.04.5, 커널 6.18.38+, 사용자 ubuntu, CPU Xeon 2.50 GHz 6코어, 메모리 약 11 GiB, 루트 48 GiB.
- WSL 표지 없음(/proc/version에 Microsoft 없음, WSLInterop 없음, /mnt/c 없음). /proc/1/cgroup은 /init.scope로 컨테이너임을 보여준다.
- /home/soulm, /home/soulm/SWIFT, /home/soulm/SWIFT-settling-build 모두 접근 불가(존재하지 않음).
- 판정: 작업지시서 분류 B(Manus 클라우드 컨테이너). 사용자 WSL과 파일시스템을 공유하지 않는다.

연동 기능 조사(공식 문서 manus.im/docs/features/desktop, help.manus.im My Computer 문서):

- Manus Studio(구 Manus Desktop)는 Windows 10·11과 macOS Apple Silicon만 지원하고 Linux는 지원하지 않는다. My Computer는 터미널 실행, 지정 폴더 접근, 권한 모드(Ask/Approve for me/Full access)를 제공한다.
- My Computer는 웹(manus.im)에서 사용할 수 없고 데스크톱 앱에서만 동작한다.
- WSL 전용 지원은 문서에 없다. wsl.exe 호출이나 \\wsl$ 경로 접근은 가능성이 있으나 미검증이다.
- manus-device list_devices 결과 등록된 기기는 Manus Sandbox 한 대뿐이며 로컬 데스크톱 기기는 없다. 현재 세션은 웹 클라이언트다.

결론: 이번 세션에서는 WSL 직접 접근이 불가능하다. 작업지시서 5절 방식 B(GitHub 스크립트 전달·로컬 실행)를 채택하고, 읽기 전용 WSL 증거 수집 스크립트 GPT/scripts/t9_wsl_evidence.sh를 작성해 커밋했다. 방식 A(Manus Studio)는 사용자가 데스크톱 앱에서 새 작업을 시작해야 하므로 별도 승인 사안으로 남긴다. 방식 C(SSH 등)는 설치하지 않았다.

증거: 진단 출력은 대화 세션에 있으며, 요약은 ENVIRONMENT.md "Manus 실행 환경 식별" 절에 기록했다. 공식 문서 URL은 EXECUTION_LOG E-028과 T9_VALIDATION.md에 남긴다.

## E-029 — T9 WSL 증거 수집 결과 (2026-12-01, Manus)

사용자가 WSL에서 `GPT/scripts/t9_wsl_evidence.sh`를 실행해 로그 전체(`/tmp/t9_evidence_20261201_202937.log`)를 전달했다.

- 호스트: soulm@minhoo, Ubuntu 26.04.1 LTS, 커널 6.18.58.1-microsoft-standard-WSL2. 사용자 WSL임이 확인됐다.
- Git: /home/soulm/SWIFT와 /home/soulm/SWIFT-settling-build 모두 detached HEAD `5a63f44eb`(2026.04 릴리스)이고 origin은 SWIFTSIM/SWIFT(업스트림)다. SWIFT에는 plot_snapshots.py 수정과 백업·DemoImpactRun2·universe_simulator 미추적 파일이, settling에는 make_init_cond.py 수정과 .bak 파일이 있다.
- 스크립트 해시: make_impact_init_cond.py `6fc7712f`, run.sh `84fd4664`, demo_target_n50.yml `7490f7ef`, demo_impactor_n50.yml `e40928c4`, demo_impact_n50.yml `883fbcf2`로 모두 2026.04 릴리스와 일치한다. make_init_cond.py만 `adb40a8a`로 릴리스(`91d8f0d2`)·포크 master(`4a40ff38`) 어느 쪽과도 다르다. 사용자 수정본이다.
- 산출물: demo_target_n50.hdf5, demo_impactor_n50.hdf5, 프로파일 2종, snapshots 디렉터리와 0005 스냅샷 두 개가 모두 없다.
- settling 로그: output_n50_t.txt(11-30 16:39), output_n50_i.txt(11-30 17:22) 둘 다 EOS 테이블 열기 실패로 [00000.0]에서 종료됐다.
- 충돌 IC: 공식 배포본(2024-08-07, 8,065,968 B, `02bf3451...`)이며 N=118,466, MaterialID 400:82,979 / 402:35,487(70.05/29.95%), Entropies 없음. T2 기록과 일치한다.
- 바이너리 4개는 T1 기록과 일치한다(`0b6c02127ae3`, `c69873fb3d11`, `d1b6e353e361`, `d3c3dbd557b1`).

판정: 이 WSL에서 WoMa 생성과 settling은 성공한 적이 없다. 충돌 IC는 `getICs.sh`로 받은 공식 배포본이다. T10의 "정착 완료" 전제는 성립하지 않는다. T9는 부분 검증으로 유지한다.

## E-030 — T9 후속 검증 스크립트 고정 배포 (2026-12-01, Manus)

작업지시서(T9 후속) 3절의 10개 항목을 하나의 읽기 전용 스크립트로 통합했다. 5절 개선안에 따라 master의 가변 URL을 쓰지 않고 커밋 SHA에 고정된 URL로 배포하며, 실행 전에 SHA-256을 검증한다.

- 파일: `GPT/scripts/t9_wsl_followup.sh`
- 커밋: `8ad9dc2298a11a95b2c3a626992797c8949faf01`
- 파일 SHA-256: `a2e35b26f7618fbf0ff58360eb7e2d8b6689b52fb4ebe3140cddacce3c3a5376`
- 배포 명령: 고정 URL 다운로드 → `sha256sum -c` → `bash`. 한 줄로 실행한다.
- 출력 설계: 항목별 상세는 화면과 `/tmp/t9_followup_<시각>.log`에 남기고, 마지막에 PASS/FAIL/MISSING/NOT TESTED 요약표를 다시 출력한다.
- 검증 항목: (1) YAML EOS 접근·절대경로·해시 (2) E-017 대조 (3) make_init_cond.py diff (4) .bak 비교 (5) 릴리스/마스터 해시 대조 (6) 누락 HDF5 검색 (7) venv import (8) WoMa 1.5.0 함수·시그니처 (9) run.sh 검토 (10) T10 입력·순서.
- 사전 시험: 샌드박스의 가짜 트리에서 문법 검사와 전체 실행을 수행했고 exit 0, bash 오류 없음. 각 항목이 의도한 상태(가짜 EOS 해시 불일치 → FAIL, 모듈 부재 → FAIL)로 출력되는 것을 확인했다.
- 주의: 스크립트가 정상 종료했다는 사실은 검증 항목 통과를 뜻하지 않는다. 결과 판정은 출력의 항목별 상태로 한다.
- 범위: IC 생성과 settling 계산은 이번 검증에서 제외한다. T9는 완료 처리하지 않고 후속 결과에 대한 교차 검토 후 판정한다.
## E-031 — T9 후속 검증 결과 접수 (2026-12-01, Manus)
사용자가 WSL Ubuntu에서 `t9_wsl_followup.sh`를 실행했고 exit 0으로 종료했다. 로그는 `/tmp/t9_followup_20261201_203756.log`다. 상세 표는 T9_VALIDATION.md 11절에 기록했다.
- 1 PASS: EOS 2종 읽기 가능, 절대경로와 mtime 12-01 16:53 확인.
- 2 PASS: EOS 해시 2건이 E-017과 일치.
- 3 INFO: diff 전체 변경은 CRLF 때문이고 실질 변경은 `N = 10 ** 6` → `10 ** 5` 1줄.
- 4 INFO: .bak은 `10 ** 6` 원본, 현행은 `10 ** 5`.
- 5 INFO: make_init_cond.py만 수정(`adb40a8a`), 나머지 6개는 릴리스 일치.
- 6 INFO: target/impactor IC·프로파일 없음. 충돌 스냅샷 14개와 Run2 사본 존재.
- 7 PASS: venv import 6종 OK.
- 8 PASS: WoMa 1.5.0 함수·시그니처 호환, MISSING 0.
- 9 INFO: run.sh가 시스템 python3 사용(venv 아님), threads 28.
- 10 INFO: T10 입력 4종 미생성.
- 추가 확인(샌드박스): WoMa는 패키지 `woma/data/`에 자체 ANEOS 테이블 14종을 번들하며 SWIFT EoSTables와 별개다. `set_up.py`는 CWD에 빈 `data/`를 만들 수 있다.
- 판정: T9는 Open 유지. 다음은 IC 생성 준비 보고(승인 대기)이며 생성 자체는 T10 범위다.
## E-032 — T9 IC 생성 사전검증·실행 스크립트 고정 배포 (2026-12-01, Manus)
작업지시서 3절 10개 항목의 준비를 완료하고 스크립트 2종을 배포했다. 실제 생성은 실행하지 않았으며 사용자 승인 대기다.
- 파일: `GPT/scripts/t9_ic_preflight.sh`(읽기 전용), `GPT/scripts/t9_ic_generate.sh`(실행)
- 커밋: `c065e23ac5f67dbc51b1264b5a48b1e4ef6ceda8`
- SHA-256: preflight `db576db16ab99dc53cf46f04f6cc53709ae030d8268639613f704eaf54bbcdb7`, generate `6b47b3fdd64da652c78026dfe3b1d55b72136cba737271f8ef153d7108a4b854`
- 사전 검증 항목: venv Python, 6모듈 import, `woma/data` 테이블 14+6종과 ANEOS 해시 2종, WoMa API 시그니처, 스크립트 해시·N·CRLF, 출력 경로·덮어쓰기 방지, CPU·메모리·디스크, 시스템 python3 참고.
- 생성 스크립트: RUN_ID 인자, `IC_run_<RUN_ID>` 신규 생성(존재 시 exit 3), 스레드 8, `generate.log`, 생성 실패 exit 5, 검증 실패 exit 1, 통과 0. 검증은 4파일 그룹·N·총질량 1%·MaterialID·Entropies·Flag_Entropy_ICs.
- 모의 시험: 가짜 트리에서 성공 0, 거부 3, 생성 실패 5, 잘못된 RUN_ID 2를 확인. 사전 검증 스크립트는 FAIL 환경에서 exit 1로 정상 종료.
- Flag_Entropy_ICs=0은 WoMa 고정 동작이며 SWIFT는 `src/engine.c:2372`에서 u→s 변환을 수행한다. FAIL이 아니라 INFO로 기록한다.
- 다음: 사용자 승인 후 사전 검증 → 생성(T10 범위).
## E-033 — T9 IC 생성 사전 검증 통과 (2026-12-01, Manus)
사용자가 WSL에서 `t9_ic_preflight.sh`(커밋 c065e23ac, SHA-256 db576db1…)를 실행했고 exit 0으로 종료했다. 로그는 `/tmp/t9_ic_preflight_20261201_205402.log`.
- PASS 7 / FAIL 0 / INFO 9.
- venv Python 3.14.4. import 6종 OK: woma 1.5.0, seagen 1.7, h5py 3.16.0, numpy 2.5.5, numba 0.68.1, scipy 1.18.1.
- woma/data: txt 14개, npy 6개. ANEOS 2종 해시가 E-017과 일치.
- API 시그니처: `impact_pos_vel_b_v_c_t(b, v_c, t, R_t, R_i, M_t, M_i, units_b='b', units_v_c='m/s', r_max_factor=100)`.
- 스크립트: `adb40a8a032b…`, 89줄, CR 0, N=10**5(26행). .bak `38f9eeae6b35…`.
- 시스템: nproc 12, MemTotal 32,064 MB, 여유 디스크 973 GB, 기존 IC_run_* 0개.
- 해시 체인 확정: 릴리스 `91d8f0d2`(CRLF 89줄) → CRLF→LF `38f9eeae`(사용자 .bak) → N 1줄 변경 `adb40a8a`(작업본). 숨은 수정 없음.
- 추정 보정: 메모리 32 GB로 OOM 위험 낮음. 생성 시간 3~15분 추정(미검증).
- 다음: 생성 승인 대기. 제안 RUN_ID 20261201a.
## E-034 — T9 IC 생성 성공 및 T9 종료 (2026-12-01, Manus)
사용자가 `t9_ic_generate.sh 20261201a`를 WSL에서 실행했고 생성 exit 0, 검증 exit 0, FAIL 0이었다. 출력은 `/home/soulm/SWIFT-settling-build/examples/Planetary/IC_run_20261201a`다.
- 원시지구 101,131 입자, 질량 5.2855(오차 −0.227%). 테이아 17,196 입자, 질량 0.7915(오차 −0.353%). 합계 118,327.
- 공식 배포본 118,466 대비 −139(−0.117%). SEAGen collar 반올림에 따른 차이이며 물리적 동일성은 주장하지 않는다.
- 두 천체 모두 MaterialID 400/402와 Entropies가 있다. HDF5 4종 생성, SHA-256 확보(값은 T10 사전 검증에서 재계산).
- T9 완료 기준 7항목 충족. 판정: 완료. GitHub Issue #9 종료(gh issue close 성공, 20:59 KST).
## E-035 — T10 settling 준비·뷰어 IC 확장 배포 (2026-12-01, Manus)
원격 master에 T11 커밋(481b12338)이 먼저 올라와 푸시가 거부됐다. 충돌이 없어 리베이스로 통합했고, 기록 커밋은 0144dad29다.
- T10 계획 문서: `GPT/docs/T10_PLAN.md`. 입력은 IC_run_20261201a, 실행 디렉터리는 `settling_run_<IC_RUN>_<body>` 2개, YAML 사본에서 IC 경로만 상대경로로 교체, threads 8, restarts enable=1·onexit=1·delta_hours=0.5, 검증 지표 8종(입자 수·질량·R90·압력 중앙값·운동에너지·축비·NaN·Entropies).
- 스크립트: `t10_settling_preflight.sh`(a85877f1…, 읽기 전용), `t10_settling_run.sh`(d7a9d8c9…). bash -n 통과, 검증 블록은 가짜 HDF5로 PASS/FAIL 경로를 시험했다.
- 뷰어 확장: `viewer_ic_extension.sh`(9d33c8a7…). 기존 app.py의 `__main__` 가드 앞에 /ic 페이지와 /api/ic/list, /api/ic/particles/<body>를 삽입한다. 원본 HDF5는 읽기 전용. 백업·자동 복구·py_compile·import 검증 포함. 가짜 app.py로 삽입과 복구를 시험했고, 실제 앱에서는 Flask import 성공 여부를 스크립트가 확인한다.
- 예상 시간: 천체당 1~4시간(8스레드, 미검증). 재개는 `--restart`(NOT TESTED).
- 다음: T10 사전 검증(읽기 전용)과 뷰어 패치(독립) 실행. T10 실제 계산은 별도 승인 후.
## E-036 — T10 사전 검증 FAIL 4건 원인 규명·수정, T11 연계 (2026-12-01, Manus)
사용자가 `t10_settling_preflight.sh`(a85877f1…)를 실행해 PASS=9 FAIL=4 INFO=5를 받았다. 로그 전문은 전달되지 않았으나 FAIL 항목은 경로 검사 4건(EOS·IC 상대경로 ×2 천체)으로 판정했다.
- 원인: 스크립트가 `readlink -f "$RUN_DIR/../EoSTables/..."`를 썼는데, 실행 디렉터리는 아직 존재하지 않아 `readlink -f`가 빈 값을 반환했다. 샌드박스에서 `readlink -f /tmp/readlink_test/nonexistent_dir/../somefile.txt`가 rc=1, 빈 출력임을 재현했다.
- 수정: 실행 디렉터리는 `$BASE` 바로 아래에 생기므로 `$BASE/EoSTables/...`, `$BASE/IC_run_.../...`로 계산하도록 변경. 나머지 검사는 그대로.
- 재시험: 가짜 트리(가짜 swift, IC HDF5, generate.log, YAML)에서 PASS=13 FAIL=0 INFO=5, exit 0.
- 새 스크립트 SHA-256: 90276827e7322ac2aa62ec036550314d8237f8b7c1297423cac11f2a6787e7f2
- T11 연계: ENVIRONMENT.md, PATH_POLICY.md, WORKFLOW.md에 T11 원칙(PC별 환경 분리, 경로 명시, 기존 환경 보존, 중복 티켓 금지)을 추가했다. Issue #11은 GPT가 생성했고 별도 티켓은 만들지 않는다.
- 다음: 수정본 재실행으로 FAIL 0 확인.
## E-037 — T10 사전 검증 최종 통과, 뷰어 패치 적용 (2026-12-01, Manus)
- 사용자가 수정본 `t10_settling_preflight.sh`(90276827…)를 재실행: PASS=13 FAIL=0 INFO=5, exit 0. 로그 `/tmp/t10_settling_preflight_20261201_210633.log`. T10 실행 준비 완료(승인 대기).
- 뷰어 패치 `viewer_ic_extension.sh`(9d33c8a7…)를 WSL에서 실행: 백업 `app.py.bak_ICVIEWER_20261201_210644`, 삽입 완료, IMPORT OK routes=8.
- 경고 1건: `__main__ 가드를 찾지 못해 파일 끝에 추가했다`. app.py의 실행 방식(가드 유무, `python app.py`인지 flask CLI인지)을 확인해야 한다. 가드가 단일 인용부호로 되어 있으면 `python app.py` 실행 시 추가 블록이 `app.run()` 뒤에 놓여 라우트가 등록되지 않는다. flask CLI(`python -m flask --app app run`)로 시작하면 import 시점에 등록되어 문제없다.
- 다음: 서버 재시작 후 `/ic` 200과 `/api/ic/list` 응답 확인. 실패 시 블록 위치를 가드 앞으로 재배치.
## E-038 — 뷰어 /ic 404 원인 수정 (2026-12-01, Manus)
사용자가 WSL app.py 구조를 확인했다: 46행 `if __name__=='__main__':`, 48행 `app.run()`, 신규 라우트는 77~101행으로 그 뒤에 있었다. 가드에 공백이 없어 E-037 패치가 못 찾고 파일 끝에 추가한 것이 원인이다.
- 조치: `viewer_ic_fix_main.sh`(a6492848…)가 가드를 정규식 `^\s*if\s+__name__\s*==\s*['\"]__main__['\"]\s*:`로 찾아 파일 끝으로 이동한다. 백업, py_compile, import, 서버 재기동, / /health /ic /api/ic/list /api/ic/particles/target /api/ic/particles/impactor HTTP 200 검증 포함.
- 정본 `viewer_ic_extension.sh`의 가드 탐지도 정규식으로 수정했다(eee60b04…). 기존 커밋의 9d33c8a7 판은 이력으로 남긴다.
- 로컬 시험: 가짜 app.py에서 이동·멱등성(ALREADY_LAST)·py_compile 통과.
- 기록: tickets/T5.md, T6.md, WORKFLOW.md T11 절.
- 상태: WSL 검증 대기. HDF5·엔진은 수정하지 않았다.

## E-039 — IC 뷰어 검은 화면 원인·수정 (2026-12-01, Manus)
사용자 보고: `/ic` UI와 HUD(원시지구 101131, 0.8850 M⊕, 400:70792/402:30339)는 표시되나 중앙 3D 영역이 검은 화면.
- 원인: WoMa `misc/io.py`의 `save_particle_data`가 287행에서 `A2_pos += boxsize / 2.0`로 좌표를 박스 중심으로 이동한다. `make_init_cond.py`가 `boxsize=10*R_E`로 저장하므로 행성 중심은 약 (31.855, 31.855, 31.855) 단위(1e8 cm), 반경 약 6.4다. v1 뷰어는 카메라 (18,12,22)가 원점을 보고, clipping 평면 normal (1,0,0)·constant −8이 x<8을 잘라 전 입자가 화면 밖·잘림 상태가 됐다. HUD가 보인 것은 JS·fetch가 정상이라는 뜻이며 좌표계 가정이 틀린 것이다.
- 수정: `viewer_ic_fix_render.sh`가 마커 블록 전체를 v2로 교체한다. 클라이언트에서 무게중심 제거 후 반경 R 계산, 카메라 (1.8R, 1.2R, 2.1R), near R/1000·far 100R, 단면 슬라이더 범위 [−1.05R, +1.05R]·기본값 전체, `plane.constant=−v`, 점 크기 0.006R, canvas 고정 배치.
- 정본: `viewer_ic_extension.sh`의 블록도 v2로 갱신. `%s` 포맷은 CSS `100%`와 충돌(TypeError)하므로 `__IC_DIR__` 치환 방식으로 바꿨다.
- 스모크 테스트(클라우드 샌드박스): 가짜 HDF5 2개(각 5,000입자, 중심 31.855, R 6.4)로 Flask 8899 기동, 클라우드 브라우저로 /ic 확인. 행성 표시, 단면 0.0에서 절반 절단, 테이아 전환, 휠 확대, 콘솔 오류 없음. 가짜 환경에서 extension 스크립트 삽입 → routes 5, v2 True.
- 상태: WSL 배포·실제 화면 검증 대기. HDF5·SWIFT 엔진은 수정하지 않았다.

## E-040 — T10 실행 스크립트 v2 검토, IC 뷰어 최종 확인 (2026-12-01, Manus)
사용자가 WSL에서 IC 뷰어(원시지구 101,131입자·0.8850 M⊕, 테이아 17,196입자) 렌더링을 확인했다. 검은 화면은 E-039에서 해결됐고, 서버 재기동 문제는 app.py에 `if __name__ == "__main__": app.run(host="127.0.0.1", port=8765, debug=False)`가 없어서였으며 사용자가 추가해 정상 동작했다.
T10 실행 스크립트 검토 결과 v1의 문제: ①디렉터리가 IC_RUN 기준이라 RUN_ID 재실행 불가, ②`enable: 0`·`enable: 1` 전역 sed 치환이 다른 모듈 설정을 건드릴 위험, ③`onexit` 줄이 원본 YAML에 없어 조용히 미적용, ④restart·스냅샷 경로 미확인, ⑤검증 exit code 미기록, ⑥최종 스냅샷 단일 비교.
v2(`t10_settling_run.sh` e0bf5393…, `t10_settling_preflight.sh` 7c8d339d…)가 위 6가지를 고쳤다. 블록 범위 Python 편집기, YAML 원본 SHA 사전·사후 비교, 7종 YAML assert, 6줄 diff 제한, snapshots/·루트 find 탐색, `*.rst` 보고, `swift_exit_code=`/`검증 exit_code=` 기록, 최근 3개 스냅샷 추세(INFO).
가짜 트리 테스트: RUN_ID 20261201b/c/f 별도 디렉터리, YAML PASS 7종·diff 6줄, 가짜 `StructureFinding: enable: 0` 블록이 0으로 유지, 재실행 exit 3, 정상 경로 exit 0(두 천체 7게이트 PASS).
합격 임계값은 변경하지 않았다. 추세 기준(R90 1%, KE 5%)은 제안 상태로 남긴다. 실제 SWIFT 실행은 승인 전까지 하지 않는다.

## E-041 — T10 결과 검증 수정: restart 재귀 탐색·KE=0 처리·통계 에너지 (2026-12-01, Manus)
사용자가 실제 T10을 수행했다: 원시지구·테이아 모두 SWIFT exit 0, 스냅샷 6개. restart는 두 천체 모두 `restart/swift_000000.rst`(target 33,135,839 bytes, impactor 6,276,639 bytes)에 존재한다.
- 문제 1: v2가 `find -maxdepth 1`로 restart를 찾아 0개로 오집계했다. v3는 실행 디렉터리 전체를 재귀 탐색하고 경로·크기를 출력한다. T10_PLAN 5절에 실제 경로를 기록했다.
- 문제 2: IC 속도가 0이라 KE=0이므로 `b["KE"] <= a["KE"]*1.1`이 항상 FAIL이었다. v3는 IC KE=0이면 N/A(판정 보류)로 출력하고 기존 10% 기준은 유지한다. IC KE>0이면 종전대로 적용된다(가짜 데이터 회귀 시험 PASS).
- 추가: 6개 스냅샷 KE 전부, 마지막 두 스냅샷 변화율(ΔKE 포함), HDF5 PartType0 필드 목록, E_int·E_grav 가능 여부, `statistics.txt`의 Kin/Int/Pot/Rad 컬럼과 E_tot 보존율.
- 소스 근거: statistics 파일 `statistics.txt`(engine.h:124, engine_config.c:514), 컬럼 (13)Kin/(14)Int/(15)Pot/(16)Rad(statistics.c:889), E_kin·E_int·E_pot 정의(statistics.c:233-240).
- 신규 `t10_settling_verify.sh`: 기존 결과를 재계산 없이 읽기 전용으로 검증.
- 제안 기준(E_tot 1%, KE/|E_tot| 1%, 마지막 쌍 R90 1%·KE 5%)은 출력만 하고 적용하지 않았다.
- 시험: 가짜 트리에서 restart/ 하위 1000 bytes 탐지, 6스냅샷 KE 표, N/A, statistics 6행·E_tot 0.0000% 드리프트, exit 0. IC KE>0 회귀 exit 0.

## E-042 — T10 실제 결과 검증 수치 기록: 테이아 (2026-12-01, Manus)
사용자가 WSL에서 `t10_settling_verify.sh 20261201a 20261201a`를 실행했다. 요약은 `target(ok) impactor(ok)`, 검증 exit 0. 사용자가 붙인 것은 impactor 구간이다.
- impactor(17,196입자): 스냅샷 KE 5.74613e-10 → 2.25658e-09 → 9.48105e-10 → 1.72395e-10 → 1.84309e-10 → 2.74530e-10, IC KE=0.
- 마지막 쌍: R90 -0.131%, hmax -0.046%, ΔKE +9.022e-11 (KE +48.951%는 KE가 0 근처라 조건수 문제).
- E_tot: -5.65708e-06 → -5.70686e-06, -0.8800% (11행, t=0..1e4).
- KE/|E_tot|: 초기 1.016e-4, 최대 3.99e-4(0001), 최종 4.85e-5. ΔKE/|E_tot| = 1.58e-5.
- HDF5: E_int=1.8624e-06, E_grav=-7.56954e-06 → statistics 최종 행 E_int 1.8624e-06, E_pot -7.56954e-06와 일치. 스냅샷 0000 KE=5.74613e-10 = statistics t=0 E_kin과 일치.
- 해석: KE는 |E_tot|의 0.04% 이하로 수치 노이즈 수준. E_tot 드리프트 -0.88%는 제안 1% 이내지만 여유가 작다. 물리적 불안정성 근거는 없다.
- target 수치 구간은 사용자 출력에 포함되지 않아 기록 보류(요청).

## E-043 — T10 target 검증 수치 기록 및 두 천체 비교 (2026-12-01, Manus)
사용자가 target 구간을 제공했다. target(101,131입자)도 검증 exit 0.
- E_tot: -0.00017372 → -0.000174175 (-0.2619%, 11행).
- KE/|E_tot|: 초기 1.481e-05, 최종 1.209e-05 (최대 0.0015%).
- 마지막 쌍: R90 -0.091%, hmax -0.048%, ΔKE -4.372e-10, |ΔKE|/|E_tot|=2.52e-6.
- HDF5 E_int 2.19731e-05, E_grav -0.00019615 = statistics 최종행과 일치.
비교: E_tot 드리프트 target 0.262%, impactor 0.880%. 둘 다 제안 1% 이내. KE는 둘 다 |E_tot|의 0.04% 이하.
물리 판정: 두 천체 모두 정착 중 뚜렷한 불안정성 없음. impactor의 0.88%는 여유가 작아 1% 기준은 유지하되 재개·재실행 시 감시 항목으로 둔다.
## E-044 — T10 승인 기준 적용 및 종료 처리 (2026-12-02, Manus)
사용자가 2026-12-02 T10 대체 검증 기준을 승인했고, 이를 정본에 반영하고 Issue #10 종료를 시도했다. 첫 코멘트 시도는 gh 기본 저장소가 SWIFTSIM/SWIFT로 잡혀 실패했고, `-R soul047/SWIFT_0`으로 재시도해 코멘트(7315530806)와 Close를 완료했다. 이슈 상태 CLOSED 확인.
- 공식 기준: 1) 기존 KE 상대 증가 10% 유지 2) IC KE=0이면 N/A 3) 이 경우 `|ΔE_tot|/|E_tot0| < 1%`를 대체 에너지 합격 기준 4) `KE/|E_tot|`은 보조 진단(독립 합격 기준 아님) 5) 나머지 기존 항목·Restart 파일 존재 조건 유지 6) 예외는 T10에만.
- target: 101,131입자, E_tot -0.00017372 → -0.000174175(0.2619%), 최종 KE/|E_tot| 1.209e-05, 마지막 R90 -0.091%, 기본 7항목 PASS, restart/swift_000000.rst 33,135,839 B.
- impactor: 17,196입자, E_tot -5.65708e-06 → -5.70686e-06(0.8800%), 최종 KE/|E_tot| 4.853e-05, 마지막 R90 -0.131%, 기본 7항목 PASS, restart/swift_000000.rst 6,276,639 B.
- IC KE=0: WoMa가 모든 속도를 0으로 생성. snapshot 0000 KE는 target 2.57212e-09, impactor 5.74613e-10이며 statistics t=0과 일치. 질량중심 속도가 내부 상대속도 RMS보다 매우 작아 균일 병진이 아닌 내부 속도 발생으로 판정. 첫 출력은 IC 원본 시점이 아닌 SWIFT 첫 출력 이벤트다.
- `GPT/scripts/t10_energy_diag.sh`: statistics 행을 인덱스 대신 시간(`Header/Time`, 없으면 `k*2000`)으로 스냅샷에 대응하도록 수정. 11행 가짜 통계·6스냅샷 회귀 테스트에서 snapshot 3 → t=6000 대응 확인. SHA-256 `1eef0d6dec5fb47dd4140b335810752989c939d16de29b5590ad01705fbaa38c`.
- 문서: T10_PLAN 13절(승인 기준·결과·restart 경로 정리), T10 티켓 체크·종료 판정, PROJECT_STATUS T10 완료 반영.
- 마지막 두 스냅샷 R90 1%·KE 5% 기준은 제안으로만 남김. 재개 시험은 NOT TESTED.

## E-045 — T3 impact YAML·EOS 실제 WSL 사전검증 통과 및 종료 (2026-12-02, Manus)
T3 스크립트 수정본(SHA-256 a4fa8f02…, 커밋 f9161eb0…)을 WSL에서 실행했다. 로그 `/tmp/t3_impact_preflight_20261202_003709.log`.
- 결과: PASS=34 FAIL=0 WARN=1 INFO=23 exit 0. WARN은 사용자가 보존 중인 추적 변경 6개(plot_snapshots.py 계열, DemoImpactRun2/, universe_simulator/) 때문이며 검증 실패가 아니다.
- Git: HEAD 5a63f44eb581a1b43e40f382c96ffe441867c435, detached HEAD.
- YAML: DemoImpactRun2/demo_impact_n50.yml, 33키. time_end=54000, basename=demo_impact_n50, time_first=0, delta_time=2000, subdir=snapshots → 스냅샷 28개 예상. Statistics delta_time=1000. Restarts enable=0.
- HDF5: demo_impact_n50.hdf5 8,065,968 B, 118,466입자. 필수 단수 데이터셋 7종 존재(복수형 Density/Densities, SmoothingLengths, InternalEnergies는 추가 필드로 무시). MaterialID 400 x 82,979, 402 x 35,487.
- EOS: forsterite 39,067,522 B sha256 81ca291e96262aea8f1006233a01764f96bac703d37533c65b27d7ed4013f1c7; Fe85Si15 41,487,447 B sha256 db28af227d7f9f8be58dac5f55581122966a8a05ee7caee035a2a02c91cf44a4. 둘 다 version_date=20220714, 격자 860x744/836x813, 토큰 수 2,560,967/2,720,324로 구조 충족. 두 YAML EOS 키 모두 파서 소스에서 인식.
- 바이너리: /home/soulm/SWIFT/swift 1,712,160 B sha256 0b6c02127ae3bd52d7e129c6b0d3e290565fcff574ba08fae9d61d404869e19d, 실행 권한 있음. config.h: EOS_PLANETARY=1, PLANETARY_FIXED_ENTROPY 미정의. 바이너리에 ANEOS forsterite EoS 문자열 존재.
- 출력: snapshots/ 존재·쓰기 가능, statistics.txt 미생성·부모 쓰기 가능, restart 출력 없음 예상.
- 판정: T3 완료 기준 충족, Issue #3 Closed. T4는 별도 승인 전까지 실행 금지. 기존 snapshots 내용은 미확인이며 T4는 새 출력 디렉터리 사용 권장.
## E-046 — T4 사전검증 CONDITIONAL PASS 및 충돌 IC 변환 설계 (2026-12-02, Manus)
사용자가 WSL에서 `t4_ic_preflight.sh`를 실행한 결과(사용자 보고): PASS=30, FAIL=0, WARN=9, INFO=55, exit 2, 판정 CONDITIONAL PASS. 전체 로그 원문은 저장소에 없으므로 WARN 9건의 1:1 원문 대조는 보류다. T4 완료는 아니다.
- 원인 범주: T10 출력 필드 `SmoothingLengths`/`InternalEnergies`(단수 입력 필드와 불일치), 두 천체 ParticleID 교집합 17,196개, T4 전용 YAML 부재, B/v_c/t/R99 미확정.
- 변환 초안 `GPT/scripts/t4_build_combined_ic.py`: 기본 dry-run. `--write`는 `--accept-unconfirmed`와 새 출력 경로가 모두 필요하다. 입력은 읽기 전용, 출력 덮어쓰기 금지.
- 필드: `SmoothingLengths→SmoothingLength`, `InternalEnergies→InternalEnergy`, `Densities→Density`. `Pressures`, `Potentials`, `ProgenitorParticleIDs`, `SplitCounts`, `SplitTrees`는 passthrough.
- ID: target 보존, impactor `max(target)+1`부터 결정론적 재부여. target 최대 ID는 실제 dry-run에서 확인할 값이며 임의 가정하지 않는다.
- 좌표: 각 천체 질량가중 COM 위치·속도 제거 → WoMa `impact_pos_vel_b_v_c_t` → COM 계 변환 → `+BoxSize/2`. 내부 속도장(스핀) 보존.
- Header/Units: target Units 복사(두 입력 일치 요구), `NumPart_Total[0]=N`, `Time=0`, `BoxSize=2*(max|x_com|+0.05Rmax)`와 입력 BoxSize 중 최대, `Flag_Entropy_ICs` 일치 요구, periodic=0 요구.
- YAML 초안 `GPT/docs/T4_YAML_DRAFT.yml.txt`: 86400 s, 3600 s 스냅샷, 600 s 통계, restart 1/1 h는 **제안**이며 승인 전 공식 조건 아님. EOS는 T3 검증 경로 `../EoSTables/...`.
- 가짜 HDF5 회귀 `GPT/scripts/t4_conversion_regress.sh`: target 6 + impactor 4, ID 교집합 4. PASS=17, FAIL=0. dry-run 무출력, write 성공, 필드·ID·질량·MaterialID·Header·COM·BoxSize·결정론, 오류 8종 거부.
- 실제 T10 HDF5 변환·결합 파일 생성·SWIFT 실행은 하지 않았다. 다음: 실제 T10 dry-run(출력 없음) → 보고서 검토 → 물리조건 승인 → 결합 파일 생성 승인 → T4 전용 사전검증 → 실행 승인.
## E-047 — T4 실제 T10 DRY-RUN 검증 래퍼 준비 (2026-12-02, Manus)
사용자 지시에 따라 실제 T10 settling 최종 스냅샷을 읽기 전용으로 검사하고 변환 스크립트를 DRY-RUN으로 실행하는 래퍼 `GPT/scripts/t4_actual_dryrun.py`를 추가했다. Manus 클라우드는 WSL 파일에 접근할 수 없어 실제 실행은 WSL에서 사용자가 수행해야 한다.
- 고정 변환 스크립트: 커밋 884bd4c9…, SHA-256 98786ff5….
- 래퍼: `Header/Time`으로 최종 스냅샷 확인, 입력 SHA-256 사전·사후 비교, target/impactor N·ID·MaterialID·COM·v_com·내부 속도 RMS·R50/R90/R99/Rmax, 결합 기하(분리·b·B·v_esc·접촉속도·접촉시간·근점·중첩), 구조(필드·Units·Header·BoxSize·좌표 범위), 에너지(내부/궤도/상호 PE), 예상 파일 크기를 산출한다.
- 안전: `--write`를 절대 전달하지 않고, 실행 전후 `/tmp/T4_COMBINED_DRYRUN.hdf5` 부재를 확인한다. T10 원본과 Git 작업 트리는 수정하지 않는다.
- 가짜 HDF5 시험: PASS=31, FAIL=0, WARN=3, exit 0, 출력 HDF5 미생성. WARN은 SciPy 부재로 접촉 시간 미계산·미승인 물리조건 등이다.
- 실제 T10 결과는 아직 없다. WSL 실행 명령과 판정 규칙은 `GPT/docs/T4_ACTUAL_DRYRUN.md`에 기록했다. 래퍼 고정 커밋은 252a7ded…이다. 이 단계는 T4 완료나 SWIFT 실행 승인이 아니다.
## E-048 — T4 실제 DRY-RUN FAIL 원인 분석 및 속도·기하 수정 (2026-12-02, Manus)
사용자가 WSL에서 1차 실제 T10 DRY-RUN을 실행한 결과(사용자 보고): PASS=34, FAIL=1, WARN=2. 실제 결합 HDF5는 생성되지 않았고 T10 원본 SHA-256은 사전·사후 동일했다. FAIL은 충돌 기하(`impact_parameter_normalized=1.242591`, `impact_angle_deg=None`, `time_to_contact=8033.494 s`)였다. T4는 CONDITIONAL PASS를 유지하며 실제 결합 파일 생성·SWIFT 실행은 하지 않았다.
- 원인 1(확정): WoMa `impact_pos_vel_b_v_c_t`는 SI m/s를 반환한다. SWIFT 코드 속도 단위는 `U_L/U_t` cm/s이므로 `v_code = v_SI * 100[cm/m] * U_t / U_L`이어야 한다. 기존 `vel_i_rel/(U_L/U_t)`는 100 cm/m 인자를 빠뜨려 정확히 100배 작았다. T3 단위 `U_L=1e8 cm`, `U_t=1 s`에서 수정 전 계수는 1e-8, 수정 후는 1e-6이다.
- 수정 전 실제 보고: target `[6.345617031e-6, -2.470563138e-6, 0]`, impactor `[-4.237381010e-5, 1.649755615e-5, 0]` 코드. 수정 후 기대: target `[6.345617031e-4, -2.470563138e-4, 0]`, impactor `[-4.237381010e-3, 1.649755615e-3, 0]` 코드. 상대속도 크기는 52.28 m/s에서 5228.17 m/s로 바뀐다.
- 원인 2(확정): WoMa `b=sin(B)`는 접촉 시점 `y_c=b*r_c`의 값이다. 초기 위치의 `h/(v*r_c)=1.242591`은 중력 집속 때문에 1보다 클 수 있으며 오류가 아니다. 기존 래퍼가 초기 b를 접촉 b로 오판해 `B=None`으로 만들고 FAIL 처리했다. 수정 후 래퍼는 초기 b와 접촉 b를 분리하고, 접촉 b·접촉 B·`rp<=r_c`로 판정한다.
- 원인 3(확정): `time_to_contact=8033.494 s`는 속도 100배 오류의 결과다. 샌드박스 독립 적분에서 수정 속도 3600.5 s, 100배 작은 속도 8051.5 s를 재현했다. 수정 래퍼는 SciPy가 있으면 `solve_ivp`, 없으면 자체 적응형 RK4를 쓴다. SciPy 부재는 더 이상 WARN 사유가 아니다.
- 원인 4(확정): `1.231435602e37 J`는 before(각 입력의 원래 COM 위치·속도)와 after(설계 충돌 배치)가 동일 물리 상태가 아니어서 생긴 차이다. 에너지 보존 실패가 아니다. 수정 래퍼는 내부 KE 변화(강체 이동·균일 부스트 불변)와 궤도 KE·상호 PE 변화(설계 변경)를 분리한다.
- 수정 파일: `GPT/scripts/t4_build_combined_ic.py`에 `si_velocity_to_code()`와 `velocity_conversion` 보고 추가; `GPT/scripts/t4_actual_dryrun.py`에 접촉 b/B 판정, RK4 폴백, 에너지 분리, 설계값 비교, 시험용 `--expected-conversion-sha` 추가; `GPT/scripts/t4_conversion_regress.sh`의 가짜 HDF5를 `U_t=1 s`로 바꾸고 독립 WoMa 호출 기반 속도 회귀 추가.
- 코드 커밋: `5ec26b6476f5177d33fb718269066f5b2029be90`. 변환 스크립트 SHA-256 `198db80fc6f4b55674b2e865d6b8d75881a4fa50d1282cf608d8f88b1b53f082`, 래퍼 SHA-256 `bdee7bfe1e1cddb64be129acbbf71ce35020c5399c8226baa649a6cb35810062`, 회귀 스크립트 SHA-256 `3484d5c146c855372b09cbe7dbd9f347b7d9c3a24f7c52f1d75a384171cf8240`.
- 가짜 회귀: 변환 18종 PASS=18, FAIL=0. 래퍼 PASS=37, FAIL=0, WARN=2, exit 0. 가짜 시험에서 초기 b/rc=1.2419465, 접촉 b/rc=0.7070989, 접촉 B=44.99936°, 접촉 시간 3599.97 s, 출력 HDF5 미생성.
- 문서: `GPT/docs/T4_ACTUAL_DRYRUN.md`에 실제 1차 결과·원인·수정 후 기대값·WSL 재실행 명령·성공 기준을 갱신. `GPT/docs/T4_CONVERSION_PLAN.md`에 속도 변환식·접촉 b 정의·회귀 21번을 반영.
- 남은 일: 사용자가 수정 커밋 `5ec26b64…`의 고정 URL로 WSL 재실행 → PASS/FAIL/WARN과 `/tmp/t4_dryrun.json`, `/tmp/t4_actual_dryrun_report.json` 제출 → Manus 검토. 그 전에는 실제 결합 HDF5 생성·SWIFT 실행·물리조건 승인을 하지 않는다.
## E-049 — T4 수정본 실제 WSL DRY-RUN 통과 (2026-12-02, Manus)
사용자가 수정 코드 커밋 `5ec26b6476f5177d33fb718269066f5b2029be90`의 고정 URL로 WSL에서 재실행했다. 로그 `/tmp/t4_actual_dryrun_20261202_113320.log`, 감사 JSON `/tmp/t4_actual_dryrun_report.json`, 변환 JSON `/tmp/t4_dryrun.json`.
- 결과: PASS=38, FAIL=0, WARN=3, exit 0. `/tmp/T4_COMBINED_DRYRUN.hdf5` 미생성. T10 target/impactor SHA-256 사전·사후 동일. 실제 결합 HDF5 생성·SWIFT 실행 없음.
- 기하: r0=29,676,788.45 m, rc=9,610,152.13 m, rp=4,804,943.32 m, 초기 b/rc=1.2425913367, 접촉 b/rc=0.7070989012, 접촉 B=44.9993615°, 접촉 시간=3,599.9694 s(solve_ivp), contact_possible=True.
- 포물선 검증: v_rel=5,228.1662 m/s, v_esc=9,187.5530 m/s, v_esc*sqrt(rc/r0)=5,228.25 m/s로 0.0016% 이내 일치. 접촉 시 v_c=1.0 v_esc 조건과 일치.
- 속도: WoMa SI 상대속도 `[-4871.942713, 1896.811928, 0] m/s`, SI→코드 인자 1e-6, target `[6.345617031e-4, -2.470563138e-4, 0]`, impactor `[-4.237381010e-3, 1.649755615e-3, 0]` 코드. E-048 수정 전 값의 정확히 100배이며 예상값과 일치.
- 에너지: 내부 KE before=after=`2.374816860067266e27 J`. 궤도 KE `5.311980041e18 → 9.408709360e30 J`, 상호 PE `-1.231436543e37 → -9.409019501e30 J`. 차이는 설계 배치 변경이며 보존 실패가 아니다. after의 궤도 KE+PE 잔차 `3.1e26 J`는 G=6.67430e-11과 WoMa G=6.67408e-11의 상대차 3.3e-5와 일치.
- WARN 3건: 입력 총 운동량 `1.636791e22 kg m/s`(상대 5.15e-7), 결합 후 총 운동량 `2.985958e17 kg m/s`(등가 4.9e-8 m/s, 상대 9.4e-12), 미승인 기하(B/v_c/t/R99). 앞의 두 WARN은 물리적 실패가 아니라 절대값 임계값의 한계다. 상대 기준 `|p|/(M_total*v_rel)<1e-6`을 제안했지만 적용하지 않았다.
- 판정: DRY-RUN 기술 검증 통과. T4 전체는 CONDITIONAL PASS 유지. 실제 결합 HDF5 생성·SWIFT 충돌 계산은 별도 승인 전까지 금지.
- 문서: `GPT/docs/T4_ACTUAL_DRYRUN.md` 11절에 실제 결과·WARN 판정·제안 기준 기록. `PROJECT_STATUS.md`, `T4.md`에도 반영.
## E-050 — T4 반경 민감도 분석 도구·절차 준비 (2026-12-02, Manus)
사용자가 WSL에서 R50/R90/R99/Rmax DRY-RUN을 실행했고, 출력 디렉터리는 `/tmp/T4_RADIUS_COMPARE.sc1gw5`다. r50.json·r90.json·r99.json·rmax.json과 모드별 stdout/stderr, `input.before.sha256`·`input.after.sha256`이 생성됐다. 사용자 보고 기준 원본 SHA-256 사전·사후 동일, 결합 HDF5 미생성. 다만 모드별 stdout이 헤더만 표시되어 실제 수치는 Manus에 아직 전달되지 않았다.
- 추가 파일 1: `GPT/scripts/t4_radius_report.py` — JSON 4개를 읽기 전용으로 파싱해 target/impactor 반경, 접촉거리, 탈출속도, 초기 분리거리, 접촉 예상시간, 충돌각, `b_c/r_c`·`v_contact/v_esc`·`rp<=rc` 일관성, Rmax 대비 R99 차이를 표로 출력한다. `--write` 없음, HDF5·SWIFT 실행 없음. SciPy가 있으면 `solve_ivp`, 없으면 자체 RK4.
- 추가 파일 2: `GPT/docs/T4_RADIUS_SENSITIVITY.md` — 실행 절차, 계산식, 해석 규칙, T2 설계값(45.05°/1.0008 v_esc/3601.5 s) 비교 방법, 실제 수치 미확보 시 추정 금지 원칙.
- 도구 커밋: `3eeeafca9d49ce8077de727052e257d282bbf15a`. 스크립트 SHA-256 `ab9f9a1f4bc9a335a73542d3463bdb3b39b454554184d9c964e27e37d84c97d0`.
- 가짜 4모드 JSON 시험: 접촉 B=44.9994°, t=3,599.969 s, b0/rc 열 포함 정상 출력. 실제 WSL JSON에는 미적용.
- 판정: 분석 도구 준비 완료. 실제 수치 회수 전에는 반경 비교표를 채우지 않는다. T4는 CONDITIONAL PASS 유지, 결합 HDF5 생성·SWIFT 실행·T5 이후 착수 금지.
## E-051 — T4 R50/R90/R99/Rmax 반경 민감도 감사 (2026-12-02, Manus)
사용자가 WSL에서 R50/R90/R99/Rmax DRY-RUN을 완료하고 실제 JSON 요약을 제공했다. 원본 SHA-256 사전·사후 동일, 결합 HDF5 미생성. 이번 작업은 읽기 전용 분석이며 실제 결합 HDF5 생성·SWIFT 실행을 하지 않았다.
- 반경 계산 방식 확인: `radius_enclosing()`은 질량 가중 COM 기준, 입자 질량 누적 99%에 해당하는 첫 입자의 반경을 반환한다. 입자 개수 백분위가 아니며, Rmax는 단일 최외곽 입자다.
- 사용자 표: target/impactor 반경 R50 4,433.31/2,608.42 km, R90 5,949.90/3,425.26 km, R99 6,178.42/3,431.73 km, Rmax 6,187.98/3,444.81 km. 접촉거리 7,041.73/9,375.16/9,610.15/9,632.79 km. 초기 중심거리 28,802.11/29,584.28/29,676.79/29,685.85 km. 초기 상대속도 5.3070/5.2363/5.2282/5.2274 km/s. 접촉 탈출속도 10.7329/9.3018/9.1874/9.1766 km/s.
- 독립 적분: T9/T10 질량 5.2855e24/0.7915e24 kg, 동일 WoMa `impact_pos_vel_b_v_c_t(b=sin45, v_c=1 v_esc, t=3600)`로 초기 위치·속도를 재구성하고 DOP853 2체 적분. 재구성 r0/v_rel은 표와 0.12 km/0.07 m/s 이내.
- 결과(G=6.67430): 접촉시간 3,599.9706/3,599.9686/3,599.9713/3,599.9713 s, 접촉각 44.999287/44.999355/44.999361/44.999362°, v_c/v_esc 0.9999960/0.9999948/0.9999947/0.9999947, 근점 3,520.763/4,687.450/4,804.942/4,816.262 km, `r_p/r_c=0.499986`(포물선·45° 해석값 0.5).
- 교차검증: 표의 r0/v_rel/rc/mu만으로 `r(3600)=rc`가 되는 b0를 풀어 B=45.0006–45.0010°, v/ve=1.000002–1.000003을 얻었다. 재구성 적분과 0.002° 이내.
- E-049 R99 대조: 접촉시간 3,599.9694 vs 3,599.9713 s(+0.0019 s), 접촉각 44.9993615° vs 44.999361°, 접촉속도 9,187.553 vs 9,187.452 m/s(−0.101 m/s), 근점 4,804.943 vs 4,804.942 km.
- G 민감도: WoMa G=6.67408에서 네 모드 모두 B=45.000000°, v/ve=1.0000000, t=3,600.0000 s. E-049 G=6.67430에서는 B=44.999361°, v/ve=0.9999947, t=3,599.9713 s. G 차이(0.029초, 0.000639°)가 Rmax/R99 차이(0.000001°, 0.0000초)보다 약 600배 크다.
- Rmax/R99: 접촉거리 +22.64 km(+0.236%), 초기 분리거리 +9.036 km(+0.030%), 초기 상대속도 −0.796 m/s(−0.015%), 초기 충돌변수 +15.878 km(+0.133%), 접촉시간·각도·속도비는 사실상 0. 모든 입자가 두 모드에 동일하게 포함되므로 반경 모드는 배치 스케일만 바꾼다.
- 외곽 중첩 상한(Rmax 합 − rc): R50 2,591.06 km(36.80%), R90 257.63 km(2.748%), R99 22.64 km(0.2356%), Rmax 0. R50/R90은 최초 접촉 초기조건으로 부적합.
- T2 비교: T2 45.05°/1.0008 v_esc/3,601.5 s vs R99 44.999361°/0.9999947/3,599.9713 s. 차이 −0.050639°/−0.0008053/−1.5287 s(상대 −0.1124%/−0.0805%/−0.0424%). 차이 원인은 이번 감사에서 추적하지 않았다.
- 판정: **R99 권고 확정 가능(조건부).** 외곽 1% 입자의 boundness와 22.64 km 중첩 대 SmoothingLength 비교가 남은 조건. T4는 CONDITIONAL PASS 유지.
- 문서: `GPT/docs/T4_RADIUS_SENSITIVITY_AUDIT.md` 신규, `T4_RADIUS_SENSITIVITY.md` 8절에 연결. T4 티켓·PROJECT_STATUS 반영.
## E-052 — T4 R99 외곽 1%·SmoothingLength 감사 스크립트 준비 (2026-12-02, Manus)
R99를 T4 공식 반경으로 확정하기 전의 마지막 읽기 전용 감사를 준비했다. 실제 T10 HDF5는 Manus 클라우드에서 접근할 수 없으므로, 사용자가 WSL에서 실행할 스크립트와 절차를 먼저 작성했다.
- 스크립트: `GPT/scripts/t4_r99_boundary_audit.py`. 커밋 `35a119073`, SHA-256 `517b8d234a9fb3dab19e3513da627b0f02a7b1ee18a754ff03470afb2654fc62`.
  - 최초 WSL 실행에서 SWIFT Header `Code`가 bytes여서 JSON 저장이 실패했다. `bytes`/`np.bytes_` 및 bytes 배열을 UTF-8 문자열로 변환하는 `clean()`/`py_scalar()` 수정 후 합성 HDF5(Header bytes 포함) 회귀 테스트 통과. 스크립트 버전 `2026-12-02.2`.
  - 2차 WSL 실행은 JSON 저장까지 성공했으나, point-mass boundness가 `r_km`를 m로 환산하지 않아 E_pm이 1000배 과대 계산되는 단위 버그를 발견했다. `r_m = r_km*1000`으로 수정. Bound fraction 1.0과 A/B/C 판정은 변하지 않지만, 최종 표의 절대 E_pm 값은 수정본으로 재산출한다. 스크립트 버전 `2026-12-02.3`.
- 입력: T10 target `settling_run_20261201a_target/snapshots/demo_target_n50_0005.hdf5`, impactor `settling_run_20261201a_impactor/snapshots/demo_impactor_n50_0005.hdf5`. 읽기 전용, 실행 전후 SHA-256 비교.
- 조사 항목: 질량 가중 R50/R90/R99/Rmax, `r>R99` 외곽 1%의 입자 수·질량·밀도·MaterialID·ParticleID·속도, Potentials 기반 boundness(보조: 구형 M_enc 근사), `ProgenitorParticleIDs`/`SplitCounts`/`SplitTrees` proxy, low-density heuristic, 0.9 R99–Rmax 20-bin radial profile, SmoothingLengths min/median/p90/p95/p99/max, 22.64 km 및 천체별 9.56/13.08 km 대 h 비율, cKDTree 최근접 이웃 h/nn, E-049 접촉 방향 forward/backward 분석.
- collar 직접 flag는 HDF5에 없으므로 `NOT_AVAILABLE`로 남기고, `ProgenitorParticleIDs`·`SplitCounts`·저밀도 heuristic을 구분해 보고하도록 설계했다.
- 문서: `GPT/docs/T4_R99_BOUNDARY_AUDIT.md`. 조사 방법, PENDING 표, 제안 판정 기준(A/B/C), 과학적 불확실성, 실행 후 기록 절차를 포함한다.
- 가짜 HDF5 시험: 정상 500/200입자 합성 데이터에서 외곽 8/4입자, bound fraction, h 통계, cKDTree h/nn, radial profile, directional 분석 정상. 6/4입자 경계 데이터(외곽 0)와 Potentials/SmoothingLengths/Densities 결측 데이터도 정상 종료.
- 다음: 사용자가 고정 URL로 WSL 실행 → stdout + `/tmp/t4_r99_boundary_audit.json` 제출 → Manus가 실제 값으로 PENDING 표를 채우고 A/B/C 판정(E-053).
- 현재 T4는 CONDITIONAL PASS 유지. 실제 결합 HDF5 생성·SWIFT 실행 없음.
## E-053 — T4 R99 외곽 1%·SmoothingLength 최종 감사 (2026-12-02, Manus)
R99 확정 전 마지막 읽기 전용 감사를 WSL에서 완료하고 실제 JSON 값으로 판정했다. 스크립트 버전 `2026-12-02.3`, 커밋 `35a119073ec66779fed3146ed7e001dd0b93be70`, SHA-256 `517b8d234a9fb3dab19e3513da627b0f02a7b1ee18a754ff03470afb2654fc62`.
- 입력 SHA-256: target `594d18919ea0cae8e5809b5ea18517a693f4377b479c5901b16ec3e5a29306ae`, impactor `cc6c255ecdedc26827d4e15fe2a264ed06891822f19ad0713894e1e6f7062080`. 실행 전후 동일, `inputs_sha_unchanged: true`.
- Target: N=101,131, M=5.285543e24 kg, R99=6,178.419 km, Rmax=6,187.977 km, 외곽 `r>R99` 1,011입자(0.9997%), 질량 5.284058e22 kg(0.9997%), 외곽 두께 9.558 km, 외곽/전체 밀도 중앙값 3,148.53/4,435.06 kg/m³=0.710, bound(Potentials/point-mass)=1.000/1.000, `SplitCounts` nonzero 0, `ProgenitorParticleIDs=ParticleIDs` 1.000, low-density candidate 0.
- Impactor: N=17,196, M=7.915274e23 kg, R99=3,431.733 km, Rmax=3,444.813 km, 외곽 171입자(0.9944%), 질량 7.872094e21 kg(0.9945%), 외곽 두께 13.080 km, 외곽/전체 밀도 중앙값 3,089.75/3,424.84 kg/m³=0.902, bound=1.000/1.000, `SplitCounts` nonzero 0, `ProgenitorParticleIDs=ParticleIDs` 1.000, low-density candidate 0.
- SmoothingLength: target 전체 median 280.994 km, 외곽 median 314.992 km, p90 315.218, p99 315.453, max 315.589 km. Impactor 전체 median 293.555 km, 외곽 median 303.835 km, p90 303.964, p99 304.089, max 304.103 km.
- 22.64 km/h_outer: target 0.0719(median)/0.0718(p90)/0.0718(p99)/0.0717(max), impactor 0.0745/0.0745/0.0745/0.0744. 천체별 `Rmax−R99`/h_body median은 target 0.0340, impactor 0.0446. 외곽 h median/외곽 두께는 target 32.96, impactor 23.23.
- h/nn 외곽 median: target 2.174, impactor 1.362. p90/max는 target 6.396/47.305, impactor 5.248/10.044. 외곽 입자 간격은 불균일하지만 22.64 km가 h의 7% 수준이라 충돌 초기조건을 지배하지 않는다.
- 접촉 방향: target forward/backward 202입자(19.98%)/192입자(18.99%), impactor 63입자(36.84%)/65입자(38.01%). 양쪽 모두 h·밀도·bound fraction이 대칭이며 특정 방향 collar에 몰리지 않았다.
- Radial profile: target은 6,031–6,125 km가 비고 6,125–6,188 km에 고밀도 외곽 껍질, impactor는 3,249–3,391 km가 거의 비고 3,409–3,445 km에 고밀도 외곽 껍질. SEAGen의 nested shell 배치와 일치하며, SEAGen collar는 위도 영역이지 radial boundary가 아니다.
- 22.64 km 겹침: R99 접촉거리 9,610.152 km에서 Rmax 구면 lens 부피 3.5589e15 m³, 질량 상한 target 1.1–1.6e19 kg(총질량의 2–3e−6), impactor 1.1–1.2e19 kg(1.4–1.5e−5). 각 외곽 1% 질량의 0.02%/0.14% 이하.
- R99 vs Rmax: 접촉거리 +22.638 km(+0.2356%), 초기 분리 +9.036 km(+0.0305%), 초기 상대속도 −0.796 m/s(−0.0152%), 접촉시간 +0.0019 s, 접촉각 ≈0, 접촉속도비 +1.3e−6. Rmax의 겹침 0 이점보다 단일 최외곽 입자 민감도가 더 큰 비용.
- 판정: **A. R99 공식 기준 채택 권고.** 사전 제안 A 기준 6개(외곽 질량 비, bound fraction, density ratio, overlap/h, collar proxy, h/nn) 모두 충족. T4는 CONDITIONAL PASS 유지.
- 불확실성: collar 직접 flag 부재, SEAGen layer metadata 부재, SPH 경계 밀도 편향, Potentials 범위, 압력 지원 미포함, 구면 근사 겹침, 비선형 결과 미검증. 모두 비차단이며 추가 검증 제안으로 기록.
- 문서: `GPT/docs/T4_R99_BOUNDARY_AUDIT.md`를 실제 값으로 완성. `T4_RADIUS_SENSITIVITY_AUDIT.md`, `T4_ACTUAL_DRYRUN.md`, `T4.md`, `PROJECT_STATUS.md`에 연결.
- 실제 결합 HDF5 생성, `--write`, T4 YAML 확정·실행, SWIFT 충돌 계산, T4 완료, T5 이후 착수는 사용자 별도 승인 전 금지.

## E-054 — T4 R99 실제 결합 HDF5 생성·독립 검증 (2026-12-02, Manus)
사용자가 2026-12-02 14:54에 R99를 T4 공식 반경 기준으로 채택하고 실제 결합 HDF5 생성까지 승인했다. 적용 조건은 R99, B=45°, v_c=1.0 v_esc, t=3600 s, T10 final settling 입력이다. T4 YAML 확정·SWIFT 실행·T4 완료·T5 이후 착수는 승인 범위 밖이며 `swift`를 실행하지 않았다.
- STEP 1 스크립트 `GPT/scripts/t4_write_preflight.py`, 커밋 `dd5e8aa6f9e6d04251bfc4b6cd7fec6796d02fbe`, SHA-256 `99da0c2e6bcbd822712e1614a98b17080f131e87dda378695bf40e97d9c09807`. 실제 WSL 결과 **PASS=19 FAIL=0 WARN=4 INFO=7, status=PASS**. `/home/soulm/SWIFT` HEAD `5a63f44eb5` 변경 6개, settling HEAD 동일 변경 4개를 보존. venv Python 3.14.4·numpy 2.5.5·h5py 3.16.0·woma import 성공. 입력 SHA-256·입자 수·필수 필드·Entropies 확인. `DemoImpactRun3`가 없어 그대로 선택.
- 입력: target N=101,131, 10,079,959 B, SHA-256 `594d18919ea0cae8e5809b5ea18517a693f4377b479c5901b16ec3e5a29306ae`; impactor N=17,196, 2,459,890 B, SHA-256 `cc6c255ecdedc26827d4e15fe2a264ed06891822f19ad0713894e1e6f7062080`. 둘 다 Header Time=10000.0, BoxSize=63.71 code. MaterialID target 400:70792/402:30339, impactor 400:12051/402:5145. Impactor 분포는 사전점검의 초기 기대값(`400:17196`)과 달랐지만 원본 보존에는 문제 없음.
- STEP 2 `GPT/scripts/t4_actual_dryrun.py`(커밋 `5ec26b6476f5177d33fb718269066f5b2029be90`, SHA-256 `bdee7bfe1e1cddb64be129acbbf71ce35020c5399c8226baa649a6cb35810062`)와 변환 스크립트(`198db80f…`)로 실제 DRY-RUN. **PASS=38 FAIL=0 WARN=3**, output absent, input SHA before==after. 접촉 b/rc=0.707098901, B=44.999361497°, t=3599.969436 s, r0=29,676,788.451 m, rc=9,610,152.128 m, v_rel=5,228.166 m/s, v_esc=9,187.553 m/s, 근점 4,804,943.324 m. WARN은 입력/결합 총 운동량과 미승인 기하 표시이며 물리 실패 아님.
- STEP 3 변환 스크립트 `GPT/scripts/t4_build_combined_ic.py`, 커밋 `5ec26b6476f5177d33fb718269066f5b2029be90`, SHA-256 `198db80fc6f4b55674b2e865d6b8d75881a4fa50d1282cf608d8f88b1b53f082`. `--write --accept-unconfirmed --radius-mode r99 --impact-angle-deg 45 --v-contact-vesc 1.0 --time-to-contact-s 3600`로 실제 생성. 출력 `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_combined_r99.hdf5`, **5,586,659 B**, SHA-256 `af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28`, status `WRITTEN`, 생성 2026-12-02 15:03:15 +0900.
- STEP 3 결과: N=118,327, 총질량 6.07707027991637 code(6.07707027991637e24 kg), target 5.28554289675958, impactor 0.7915273831567902. COM `[31.855,31.855,31.855]`, COM-box centre `[-1.42e-14,-1.63e-13,-3.06e-13]`, momentum norm `2.58e-13`. ParticleID target 0..101130 보존, impactor 101131..118326 재부여, 원본 교집합 17,196, 전역 중복 0. MaterialID 400:82,843/402:35,484. BoxSize 63.71, Header `NumPart_Total=[118327,0,...]`, `Flag_Entropy_ICs=0`, Units U_L=1e8 cm/U_M=1e27 g/U_t=1 s. 필드 14종(`Coordinates`, `Density`, `Entropies`, `InternalEnergy`, `Masses`, `MaterialIDs`, `ParticleIDs`, `Potentials`, `Pressures`, `ProgenitorParticleIDs`, `SmoothingLength`, `SplitCounts`, `SplitTrees`, `Velocities`). 입력 SHA-256 전후 동일.
- STEP 4 독립 검증 스크립트 `GPT/scripts/t4_validate_combined.py`, 커밋 `f15d2f8fdd5ad04602d2b5fcc837ad07caebc6aa`, SHA-256 `013bd99e4df7df625651ef8bdc083ab1acc555d95be445eb61c4e5c9e6dbb5c8`. 실제 WSL 결과 **PASS=42 FAIL=0 WARN=2 INFO=4, status=PASS**. 10개 항목 모두 PASS: 입자 수·질량·전역 ID·MaterialID·필수/추가 데이터셋·Header/Units·BoxSize/좌표 범위·COM/운동량·입력 SHA 불변. COM-box centre `3.468e-13`, momentum norm `1.570e-12` code, 내부 KE output `2.374816875e-09` vs input `2.374816860e-09` (rel `6.329e-09`).
- STEP 4 WARN 2건: (1) `RuntimePars/PeriodicBoundariesOn` 없음 — T4 YAML에서 `periodic: 0`을 명시하고 실제 실행 로그로 확인 필요. (2) `ProgenitorParticleIDs` 전역 중복 17,196개 — target 0..101130과 impactor 원본 0..17195를 보존한 설계 결과, FAIL 아님. SWIFT가 고유 키로 요구하지 않는지 실행 전 확인 필요.
- 잔여 위험: `Flag_Entropy_ICs=0`과 `Entropies` 공존 시 SWIFT Planetary IC 리더의 우선순위, RuntimePars 부재, Progenitor ID 중복, `--accept-unconfirmed` legacy 문구, 실제 SWIFT 미실행. 모두 T4 YAML 확정·실행 전 확인 항목.
- 재현 명령·상세 표·위험: `GPT/docs/T4_COMBINED_IC_BUILD.md` 신규. `T4.md`, `PROJECT_STATUS.md`, `T4_ACTUAL_DRYRUN.md`에 연결.
- 판정: **STEP 3·4 PASS, T4는 CONDITIONAL PASS 유지.** T4 YAML 최종 확정, SWIFT 충돌 계산, T4 완료, T5 이후 착수는 별도 승인 전 금지. HDF5는 Git에 추가하지 않았다.

## E-055 — T4 YAML 확정 전 읽기 전용 사전점검 도구 (2026-12-02, Manus)
사용자 요청 "그 다음 명령어"에 대해 T4 YAML 확정 전 단계로 읽기 전용 대조 점검을 준비했다. 이번 작업은 YAML 파일 생성·수정, 결합 HDF5 수정, `swift` 실행을 포함하지 않는다. T4는 CONDITIONAL PASS를 유지한다.
- 스크립트 `GPT/scripts/t4_yaml_preflight.py`, 커밋 `9371d21144c3b6dbe412dfb7b1e3aae318f69a6c`, SHA-256 `5f520c6e82f7f13b908af9ea6c88864fbe4844a390b344477f15cac3079b6f73`. YAML 초안을 메모리에서만 `r99`로 치환하며, 임시 YAML 파일도 만들지 않는다. JSON 보고서 외에는 쓰지 않는다.
- 검사 범위: YAML 구문·중복 키·공식 Demo YAML 대비 키/값 차이, `InitialConditions.file_name`과 실제 결합 HDF5 일치, `periodic: 0`, Units 5종과 `U_t=U_L/UnitVelocity` 유도, HDF5 크기·SHA-256·N·총질량·Header·필수 필드·ParticleID/MaterialID, EOS 두 파일 SHA-256, `swift`/`config.h`의 impact 빌드 여부, SWIFT 소스의 periodic·entropy·Progenitor 처리, 출력 경로 충돌.
- SWIFT 소스 확인: `swift.c` 1106–1107행이 `InitialConditions:periodic`을 YAML에서 직접 읽으므로 HDF5 `RuntimePars` 부재는 문제가 아니다. `src/hydro/Planetary/hydro_io.h`는 `PLANETARY_FIXED_ENTROPY` 미정의 시 `Entropies`를 읽지 않고 `InternalEnergy`를 필수로 읽는다. `src/engine.c` 2372행은 `Flag_Entropy_ICs=0`일 때 `space_convert_quantities()`로 InternalEnergy→entropy 변환을 수행한다. `src/particle_splitting.h`의 `ProgenitorParticleIDs`는 출력 전용이므로 입력 전역 중복을 요구하지 않는다.
- 가짜 합성 HDF5 회귀(실제 T4 결과 아님): N=118,327, 총질량 6.07707 code, BoxSize 63.71, Units 1e8/1e27/1 s, MaterialID 400:82,843/402:35,484, ParticleID 0..118,326, Progenitor 중복 17,196. 정상 **PASS=62 FAIL=0 WARN=5 INFO=6, status=PASS, exit 0**. WARN 5건은 제안 값 4건(time_end 86400, snapshot 3600 s, statistics 600 s, restart 1/1 h/onexit)과 Progenitor 중복이다. YAML 파일은 생성되지 않았다.
- 부정 회귀: 잘못된 `file_name`, 기존 `snapshots/dummy.hdf5`, `statistics.txt`, 제안 YAML을 넣어 **FAIL=4, status=FAIL, exit 1**을 확인했다. 검사기가 충돌을 검출하고 YAML을 만들지 않았다.
- 실제 WSL 실행은 아직 하지 않았다. 이 기록의 PASS 수치는 검사기 회귀 결과이며 실제 T4 WSL PASS 수치가 아니다.
- 문서 `GPT/docs/T4_YAML_PREFLIGHT.md`에 입력·검사표·소스 근거·회귀 결과·WSL 명령·성공 기준·실패 대응을 기록했다. WSL 명령은 커밋 `9371d2114`의 고정 URL과 초안/스크립트 SHA-256 검증을 포함한다.
- 다음 승인: (1) `t4_impact_r99.yml` 실제 생성, (2) `time_end=86400`·snapshot 3600 s·statistics 600 s·restart 1/1 h/onexit 제안 값 채택, (3) `/home/soulm/SWIFT/swift -t 8 -f t4_impact_r99.yml` 실행, (4) T4 완료·T5 이후 착수. `swift`는 이번 단계에서 실행하지 않았다.

## E-055 보완 — 실제 WSL 사전점검 결과와 `SPH.delta_neighbours` 오탐 수정 (2026-12-02, Manus)
사용자가 2026-12-02 15:30에 `T4_YAML_PREFLIGHT.md` 7절의 1차 명령을 실제 WSL에서 실행했다. 결과는 **PASS=61 FAIL=1 WARN=5 INFO=6, status=FAIL, exit 1**이었다.
- 유일한 FAIL: `YAML missing keys | SPH.delta_neighbours`. 나머지 검사는 모두 PASS였다. 실제 WSL에서 결합 HDF5 크기 5,586,659 B·SHA-256 `af570fdf...`·N=118,327·총질량 6.07707027991637·`Flag_Entropy_ICs=0`·MaterialID 400:82,843/402:35,484·EOS 두 파일 SHA-256·`swift` 1,712,160 B·`config.h` impact 설정·제안 YAML 부재가 확인됐다.
- 원인: WSL 공식 YAML은 스칼라 키 33개이며 저장소 사본(32개)에 없는 `SPH.delta_neighbours`를 포함한다. 그러나 `src/hydro_properties.c`는 이 값을 YAML에서 읽지 않고 `SPH:resolution_eta`와 `SPH:h_tolerance`에서 파생 계산한다. T4 초안에 이 키가 없는 것은 결함이 아니므로 검사기의 필수 키 비교가 오탐이었다.
- 수정: `GPT/scripts/t4_yaml_preflight.py`에 `DERIVED_KEYS={"SPH.delta_neighbours"}`를 추가하고, 이 키의 누락은 `YAML derived keys` INFO로 분리했다. 버전 `2026-12-02.2`. 수정 스크립트 커밋 `6e021c6f6faf941468d9222a9f896353b6012ef3`, SHA-256 `0debee1a041b2f6ebac9bac9f50f1345f1a07383130ce24c9a07ccc0bdd17a9a`.
- 수정 후 합성 회귀(공식 YAML에 `SPH.delta_neighbours`를 추가한 조건): **PASS=62 FAIL=0 WARN=5 INFO=7, status=PASS, exit 0**. 부정 회귀(잘못된 파일명·기존 snapshots/statistics/YAML): **FAIL=4, status=FAIL, exit 1** 유지.
- 1차 수정 직후에는 실제 WSL 재실행 전이었다. 재실행 명령은 `GPT/docs/T4_YAML_PREFLIGHT.md` 7절을 수정 스크립트 커밋 `6e021c6f...`와 SHA `0debee1a...`로 갱신했다. YAML 파일은 여전히 생성하지 않았고 `swift`도 실행하지 않았다.
- **T4는 CONDITIONAL PASS 유지.** YAML 최종 확정·SWIFT 충돌 계산·T4 완료·T5 이후 착수는 별도 승인 전 금지.
- 2026-12-02 15:42 실제 WSL 2차 실행: **PASS=62 FAIL=0 WARN=5 INFO=7, status=PASS, exit 0**. `YAML missing keys` PASS, `YAML derived keys` INFO, `IC file_name`·`combined SHA-256`·`proposed YAML absent` 모두 PASS. 결합 HDF5 5,586,659 B, SHA-256 `af570fdf...`, N=118,327, 총질량 6.07707027991637, `Flag_Entropy_ICs=0`, EOS 두 파일 SHA-256, `swift` 1,712,160 B, `config.h` impact 설정 확인. YAML 파일은 생성되지 않았고 `swift`도 실행하지 않았다.
- 판정: **T4 YAML 확정 전 읽기 전용 사전점검 PASS.** 다음은 T4 YAML 실제 생성 승인, 그다음 SWIFT 충돌 계산 별도 승인이다. T4는 CONDITIONAL PASS 유지.

## E-056 — T4 YAML 실제 생성 PASS (2026-12-02, Manus)

사용자가 2026-12-02 15:45에 `time_end=86400`, snapshot 3600 s, statistics 600 s, restart 1 h/onexit 값과 `t4_impact_r99.yml` 실제 생성을 승인했다. `swift` 실행은 승인하지 않았다.

- 생성 스크립트 `GPT/scripts/t4_write_yaml.sh`, 커밋 `7c17711859858a21f21fe83666b20355851c99c0`, SHA-256 `c9685cba7a913ceb8efa16e25f339a234fe4fc2088a080ed5cf45354fef6ed64`. 고정 커밋 `66ba7cb649489514d0ba209e6f12ad4f34295f98`의 초안(SHA-256 `1a7d006d...`)을 받아 검증했다.
- 변환: 초안 DRAFT 머리말을 승인 사실·입력 SHA·실행 명령 머리말로 교체, `<RUN_ID>` 5곳을 `r99`로 치환, `# PROPOSAL` 주석 제거. 키 이름과 값은 초안 그대로.
- 실제 WSL 실행(15:51:09–15:51:10): **PASS=41 FAIL=0, STATUS=PASS, exit 0**. `yaml_written=True`, `swift_not_run=True`.
- 출력: `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/t4_impact_r99.yml`, 2,202 B, SHA-256 `5f8a8d4edd2a2d9d51ddccf0d0878c4029cefcff1fd2b918bc151424b74b9581`. 리프 키 34개, `<RUN_ID>`·PROPOSAL 잔존 0.
- 결합 HDF5 SHA-256은 실행 전후 `af570fdf...`로 동일했다. EOS 두 파일 경로도 확인했다.
- 샌드박스 사전 시험: 가짜 결합 HDF5로 PASS=41, 부정 회귀 3건(기존 YAML 존재, 결합 SHA 불일치, 초안 변조)은 모두 exit 1로 중단하고 YAML을 만들지 않았다.
- 판정: **T4 YAML 실제 생성 PASS.** 다음 승인은 `/home/soulm/SWIFT/swift -t 8 -f t4_impact_r99.yml` 실행이다. T4는 **CONDITIONAL PASS** 유지.

## E-057 — SWIFT CLI `-f` 오류 발견과 실행 명령 수정 (2026-12-02, Manus)

사용자가 15:56 포그라운드 실행을 승인해 `t4_run_swift.sh --foreground`를 실행했으나 **SWIFT_EXIT=1**로 즉시 종료됐다. 로그 마지막은 `Error: no parameter file was supplied.`였다.

- 원인: SWIFT 2026.04 usage 출력에서 `-f, --cpu-frequency=<str>`임을 확인했다. 파라미터 파일은 `Usage: swift [options] param-file`의 **위치 인자**다. `-f t4_impact_r99.yml`은 파일명을 CPU 주파수 값으로 해석해 파라미터 파일이 없는 상태가 됐다.
- 영향: YAML 머리말(초안 12행에서 복사)과 실행 스크립트가 같은 오류를 갖고 있었다. YAML 본문 값에는 영향이 없다. SWIFT는 YAML을 열지 않았고 snapshots·restart·statistics는 생성되지 않았다. 결합 HDF5와 YAML SHA-256은 그대로였다.
- 수정: `t4_write_yaml.sh` 머리말을 `/home/soulm/SWIFT/swift -t 8 t4_impact_r99.yml`로 바꾸고 기대 최종 SHA를 `ea9efff17a08caef4ae30b75b0703f4a87a6eddfe9bd050472bfb5eb221f9326`으로 갱신했다. `t4_run_swift.sh`의 백그라운드·포그라운드 명령도 위치 인자로 바꿨다. 가짜 swift로 인자 `-t 8 t4_impact_r99.yml`가 전달되는 것을 확인했다.
- WSL 처리: 기존 YAML(SHA `5f8a8d4e...`)과 실패 로그는 삭제하지 않고 `t4_impact_r99.header_fix.bak_20261202`, `swift_run_failed_20261202_155616.log`로 이름을 바꿔 보존한다. 재생성 후 새 YAML SHA `ea9efff1...`을 확인한 뒤 실행한다.
- 교훈: SWIFT 옵션은 공식 usage 출력으로 확인해야 한다. `-f`를 파라미터 파일로 가정한 것은 오류였다.

## E-058 — YAML 머리말 수정판 재생성 PASS (2026-12-02, Manus)

사용자가 16:02에 수정 생성 스크립트(커밋 `83d52f34507157b75ff06a8727fef2f12ca2d467`, SHA `1e1f1be7...`)로 재생성했다.

- 기존 `t4_impact_r99.yml`(2,202 B, SHA `5f8a8d4e...`)은 `t4_impact_r99.header_fix.bak_20261202`로, 실패 로그 8,007 B는 `swift_run_failed_20261202_155616.log`로 이름을 바꿔 보존했다. 삭제하지 않았다.
- 결과: **PASS=41 FAIL=0, STATUS=PASS, exit 0**. `yaml_written=True`, `swift_not_run=True`.
- 새 YAML: 2,199 B, SHA-256 `ea9efff17a08caef4ae30b75b0703f4a87a6eddfe9bd050472bfb5eb221f9326`. 머리말 실행 명령이 `swift -t 8 t4_impact_r99.yml`로 수정됐고, 본문 34키 값은 그대로다.
- 결합 HDF5 SHA-256 `af570fdf...` 불변. 디렉터리에는 결합 HDF5, 새 YAML, 기존 YAML 백업, 실패 로그 4개 파일이 있다.
- 다음: 수정 실행 스크립트(커밋 `83d52f34...`, SHA `3319d21d...`)로 포그라운드 재실행. T4는 CONDITIONAL PASS 유지.

## E-059 — SWIFT 실행 모드 플래그 누락과 수정 (2026-12-02, Manus)

16:03 두 번째 실행은 `SWIFT_EXIT=1`, `Error: At least one of --hydro, --external-gravity or --self-gravity must be chosen.`으로 즉시 종료됐다.

- 원인: SWIFT 2026.04는 실행 모드 플래그를 명시해야 한다. 우리 T10 settling 스크립트(`GPT/scripts/t10_settling_run.sh` 214행)는 `--hydro --self-gravity --threads=8`으로 실행해 성공했는데, T4 명령에는 이 플래그가 빠져 있었다.
- 영향: SWIFT가 YAML을 읽기 전에 종료됐다. snapshots·restart·statistics는 생성되지 않았고 입력 SHA는 그대로였다. 실패 로그 8,053 B가 남았다.
- 수정: 생성·실행 스크립트 명령을 `swift --hydro --self-gravity --threads=8 t4_impact_r99.yml`로 바꿨다. YAML 머리말도 같은 명령으로 바꾸므로 새 SHA는 `cea49271295e7c195daa0c41836e7324a4266dd69bf72042976c12007ef6e7a2`(2,229 B)다. 가짜 swift로 인자 전달을 확인했다.
- WSL 처리: 현재 YAML(`ea9efff1...`)과 실패 로그는 삭제하지 않고 `t4_impact_r99.selfgrav_fix.bak_20261202`, `swift_run_failed_20261202_160353.log`로 보존한 뒤 재생성·재실행한다.

## E-060 — T4 R99 충돌 계산 완료: Engineering PASS / Scientific FAIL (2026-12-02, Manus)
16:25:51부터 정본 스크립트(커밋 `4af4717c`, SHA `84fa544a...`)와 YAML v3(2,229 B, SHA `cea49271...`)로 포그라운드 실행했다. `/tmp`에 남아 있던 구버전 실행 스크립트(커밋 `83d52f34`, SHA `3319d21d...`, 모드 플래그 없음)는 정본으로 교체했고, YAML v2는 `selfgrav_fix.bak_20261202`, 16:03 실패 로그는 `swift_run_failed_20261202_160353.log`로 보존했다.
- 결과: **SWIFT_EXIT=0**, `main: done. Bye.`, 최종 step 18,103, t=86,400 s, 벽시계 2시간 31분 59초. 스냅샷 25개(0000–0024, 3,600초), restart `swift_000000.rst` 37,984,159 B(+`.prev`), statistics 145행, 로그 3,881,370 B.
- 검증: `GPT/scripts/t4_final_verify.py`(커밋 `80424c19`, SHA `f6c04f79...`)로 **PASS=22 FAIL=0 WARN=1**. `Header/Time` 1원소 배열 TypeError를 수정한 판이다.
- 질량 수지: 118,327 = 116,282 + 2,045; 6.077070280 = 5.979987 + 0.097083763 code, 잔차 -1.18e-9(상대 -1.94e-10). MaterialID 400: 82,843 = 81,208 + 1,635, 402: 35,484 = 35,074 + 410, 잔차 0.
- 제거 입자: 2,045개(중복 0), 1.5975% 질량. 이탈면 x_min 1,300 / y_max 661 / y_min 52 / x_max 23 / z_max 6 / z_min 3, 시각 6,747–86,152 s. 운동량 [-3.3214e-4, +4.2624e-5, +1.0212e-6] code(크기 3.349e-4), KE 9.906e-7, E_int 7.154e-7, E_pot(근사) -9.975e-7.
- 탈출 판정: 외향 98.66%, 비결합 43.10%(전체의 0.6885%), 결합 56.90%(전체의 **0.9091%**). 결합 물질이 박스(63,710 km) 때문에 인위적으로 제거됐다.
- 에너지: E_tot -1.798739e-4 → -1.803922e-4 code(-0.288%), 제거 에너지 7.085e-7, 잔차 -1.901e-7 code = **-0.106%**.
- 판정: **Engineering PASS, Scientific Validation FAIL(엄격)/CONDITIONAL PASS(v1.0)**. 최종 잔존 5.979987 code(초기 98.40%), 결합 물질 귀환 시 6.035232 code(99.31%)로 약 0.9% 과소. T4는 완료 처리하지 않는다.
- 보고서: `GPT/docs/T4_FINAL_REPORT.md`. T4-2 권고: BoxSize 4배(254,840 km), 별도 RUN_DIR, 별도 승인.

## E-061 — T4-2 준비: BoxSize 4배 빌더 옵션·감사·사전검증 스크립트 (2026-12-02, Manus)
T4-1 산출물은 건드리지 않고 T4-2 준비물만 추가했다. 실제 결합 HDF5 생성과 SWIFT 실행은 하지 않았다.
- 빌더 `GPT/scripts/t4_build_combined_ic.py`에 `--box-size-code` 최소값 옵션 추가. 기본값(None)에서는 T4-1과 동일하게 `max(입자 범위, 입력 Header BoxSize)`를 쓰고, 지정 시 그 값보다 작아지지 않는다. `shift=box/2`로 COM을 새 박스 중심에 두는 기존 로직을 그대로 사용한다. SHA-256 `6c059cac24343185f19f34c838fef3e0c77d30e716584d92e0754b926b07ef52`.
- 리포트에 `box_size_km`, `box_size_override_code`, `domain_check`(좌표 min/max, 전체 포함, COM 중심거리, shift 전 max|x|), `geometry_code.r0_code`·`v_rel_code` 추가. 기존 키는 유지.
- 합성 HDF5 회귀 `GPT/scripts/t4_conversion_regress.sh`: **PASS=23 FAIL=0**. 기존 18항목 + BoxSize 20 확대(COM 10, 전체 포함) + 음수 거부 + 5 지정 시 10 유지. 클라우드에는 woma가 없어 스텁으로 시험했고, WSL 실제 woma 시험은 사전검증에서 확인한다.
- 독립 감사 `GPT/scripts/t4b_audit.py`(SHA `21757f3a089f160443f7e5869b1fc526dc97daa13e9516d51e6fbf4c1b1acec4`) 추가: T4-2 DRY-RUN 리포트와 T4-1 결합 HDF5를 비교해 BoxSize 254.84, COM 중심, 운동량 0, 전체 포함, 입자·질량·MaterialID 보존, target/impactor COM·bulk velocity·r0·v_rel 불변을 검사한다. 합성 시험 24/24 PASS, 기대 BoxSize 불일치 시 exit 2.
- 읽기 전용 사전검증 `GPT/scripts/t4b_preflight.sh` 추가: T4-1 combined/YAML/binary SHA, T10 입력 SHA, snapshot 25개, 새 RUN_DIR 부재를 확인하고 빌더 DRY-RUN과 감사를 실행한 뒤 모든 SHA를 재확인한다. `--write`·`swift` 없음. 합성 환경 시험 **PASS=21 FAIL=0**.
- 계획 `GPT/docs/T4B_PLAN.md`: 고정 조건, BoxSize 확대 방식, 산출물 경로, 검증 항목, 예상 비용(2.5–3.0시간), 잠정 목표(bound loss ≤0.2%, 미승인), 매니페스트 템플릿.
- 다음: 사용자가 WSL에서 `t4b_preflight.sh`를 실행해 실제 T10 입력의 DRY-RUN 결과를 보고하면, 결합 HDF5 생성·YAML·실행 승인 여부를 판단한다. T4는 계속 미완료.

## E-062 — T4-2 빌드·YAML·실행·최종검증 도구 준비 (2026-12-02, Manus)
사전검증 PASS(21/21) 이후 실제 실행에 쓸 도구 4개를 추가했다. 실제 결합 HDF5 생성과 SWIFT 실행은 아직 하지 않았다.
- `t4b_build_combined.sh`: 새 `DemoImpactRun4` 생성, `--box-size-code 254.84`로 결합 HDF5 작성, `t4_validate_combined.py`로 독립 검증, 입력·T4-1 SHA 재확인, `t4b_manifest.json` 작성. 합성 시험 **PASS=15 FAIL=0**.
- `t4b_write_yaml.sh`: 고정 초안(66ba7cb6, SHA `1a7d006d...`)에서 RUN_ID `r99_box4` YAML 생성, 34키·28개 라인·EOS 경로·결합 SHA 검증, `t4b_yaml_manifest.json` 작성. 합성 시험 **PASS=39 FAIL=0**, YAML 2,291 B.
- `t4b_run_swift.sh`: 매니페스트 SHA 확인 후 `swift --hydro --self-gravity --threads=8 t4_impact_r99_box4.yml` 실행. 시작 전 snapshots/restart/log/PID/statistics 부재와 디스크 5 GB 확인, 시작 후 입력 SHA 재확인. 가짜 swift로 **PASS=16 FAIL=0**.
- `t4_final_verify.py`: `--tag`, `--yaml-sha`, `--combined-sha`, `--binary`, `--binary-sha` 인자 추가. 기본 tag `r99`이면 T4-1 동작 그대로. T4-2는 `--tag r99_box4`로 실행.
- 실제 T4-2 산출물은 아직 없다. 다음은 사용자가 `t4b_build_combined.sh`를 실행해 결합 HDF5를 생성하는 단계다.

## E-063 — T4-2 결합 HDF5 생성 PASS (2026-12-02, Manus)
사용자가 19:48:29 WSL에서 `t4b_build_combined.sh`를 실행했다. 결과는 **PASS=15 FAIL=0, STATUS=PASS, swift_not_run=True**.
- RUN_DIR: `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4`
- 결합 HDF5: `t4_combined_r99_box4.hdf5`, SHA-256 `a2b87984b175c2ed38d7c94a1da092f3af6f21e275580c44604256dd2f9cda02`
- 빌더: `--box-size-code 254.84`, `--radius-mode r99`, B=45°, v_c=1.0 v_esc, t=3,600 s, `--write --accept-unconfirmed`
- STEP 4 독립 검증 PASS(FAIL=0), 매니페스트 `DemoImpactRun4/t4b_manifest.json` 작성
- T4-1 combined/YAML/binary SHA, T10 target/impactor SHA 모두 불변. `swift` 미실행.
- 다음: `t4b_write_yaml.sh`로 `t4_impact_r99_box4.yml` 생성.

## E-064 — T4-2 YAML 생성 PASS (2026-12-02, Manus)
사용자가 19:49:31 WSL에서 `t4b_write_yaml.sh`를 실행했다. 결과는 **PASS=39 FAIL=0, STATUS=PASS, swift_not_run=True**.
- YAML: `DemoImpactRun4/t4_impact_r99_box4.yml`, SHA-256 `115534657cae2218d33af79615449efd5e978ff52ffc01058cc6717b45146c70`
- RUN_ID `r99_box4`, 34개 리프 키, 28개 핵심 라인, EOS 두 경로, 결합 HDF5 SHA(`a2b87984...`) 일치 확인.
- 매니페스트: `DemoImpactRun4/t4b_yaml_manifest.json`.
- 다음: `t4b_run_swift.sh --foreground`로 실제 충돌 계산 시작. 예상 2.5–3.0시간.

## E-065 — T4-2 SWIFT 충돌 계산 완료 (2026-12-02, Manus)
사용자가 19:50경 시작한 `t4b_run_swift.sh --foreground`가 22:53:49 종료했다. **SWIFT_EXIT=0, swift_exit_code=0, STATUS=PASS, PASS=16 FAIL=0**.
- 최종 step 18,161, t=86,400 s, 벽시계 약 3시간 03분.
- 최종 입자 117,418개(초기 118,327), 경계 제거 909개. T4-1은 제거 2,045개였으므로 **55.6% 감소**.
- `main: done. Bye.`, `engine_dump_restarts: Writing restart files` 확인.
- 시작 후 combined SHA(`a2b87984...`)·YAML SHA(`11553465...`) 불변.
- 다음: `t4_final_verify.py --tag r99_box4`로 질량·에너지·bound/unbound·최종 잔존을 계산하고 T4-1과 비교.

## E-066 — T4-2 최종 검증 판정: Engineering PASS / Scientific CONDITIONAL (2026-12-03, Manus)
사용자가 `t4b_final_verify.py --tag r99_box4`를 실행했다. 결과는 **Engineering PASS, Scientific CONDITIONAL, PASS=23 FAIL=0 WARN=0**. JSON: `/tmp/t4b_final_verify.json`.
- T4-1은 Scientific FAIL(제거 질량의 결합 비율 56.9%, 전체의 0.9091%)이었고, T4-2는 CONDITIONAL로 개선됐다.
- Scientific CONDITIONAL의 판정 규칙: unbound fraction 0.5–0.9, 또는 제거 질량 비율 1% 초과. 정확한 제거 질량·bound 비율·에너지 잔차는 JSON에서 추출해 최종 보고서에 기록한다.
- 잠정 목표 bound loss ≤0.2% 달성 여부는 아직 단정하지 않는다.

## E-067 — T4-2 최종 보고서 및 상세 수치 기록 (2026-12-03, Manus)
- JSON 추출: 제거 909개, 질량 0.04304634978 code(전체의 0.7083%), MaterialID 400:902 / 402:7, 비결합 89.0511%, 결합 10.9489%, 외향 100%.
- 전체 대비 결합 손실 **0.077555%** → 잠정 목표 0.2% 이하 달성(2.58배 여유). 이 목표는 공식 승인 기준이 아니다.
- 최종 117,418개, 질량 6.034023886 code(99.29%). T4-1은 98.40%.
- 에너지: E0 -1.79873896e-4 → -1.80280869e-4(변화 -0.2263%), 제거 에너지 4.939143e-7, 잔차 -8.69413e-8(**-0.0483%**). 질량 수지 dn=0, dm=1.124e-10(상대 1.85e-11).
- Scientific CONDITIONAL 원인: 비결합 89.051% < 90% (0.9489%p 미달). 제거 질량 0.7083% < 1%이므로 질량 조건은 해당 없음.
- T4-1 대비: 제거 2,045→909개(-55.6%), 결합 손실 0.9090%→0.07756%(11.7배 감소), 최종 질량 98.40%→99.29%, 에너지 잔차 -0.106%→-0.0483%.
- T4-1 결합 손실 보정 최종 질량 99.31%와 T4-2 실제 99.29%는 0.02%p 이내로 일치. 4배 박스가 손실을 거의 포화시켰음을 시사.
- 보고서 `GPT/docs/T4B_FINAL_REPORT.md`. T4 완료 처리 없음, 사용자 승인 대기.

## E-068 — T4 CONDITIONAL PASS 마감 및 T5 준비 (2026-12-03, Manus)
- 사용자 A안 승인(00:25): T4-2를 SWIFT_0 v1.0 기준 충돌 결과로 채택.
- 공식 기록: T4-1 **Engineering PASS / Scientific FAIL**, T4-2 **Engineering PASS / Scientific CONDITIONAL PASS**, T4 전체 **CONDITIONAL PASS**.
- 90% 비결합 기준은 완화하지 않는다. T4-2는 비결합 89.051%로 90%에 0.949%p 미달이며, 엄격 Scientific 판정은 CONDITIONAL로 유지한다.
- 핵심 결과 보존: bound loss **0.07756%**, 에너지 잔차 **-0.0483%**, 최종 질량 **99.29%**. T4-1 결합 보정 99.31%와 0.02%p 이내로 수렴.
- T4-3(5배 박스)은 v1.0 필수 작업에서 제외하고 후속 민감도 실험으로 이관. 별도 승인 전 실행 금지.
- T4-2 원본 HDF5·YAML·로그·Restart·스냅샷 보존 매니페스트 `GPT/docs/T4B_ARTIFACT_MANIFEST.md` 작성. 알려진 SHA-256 기록, 로그·Restart·스냅샷 SHA는 WSL 매니페스트 명령으로 확보 예정.
- T5 준비: `GPT/docs/T5_PLAN.md` 작성. Flask/IC 뷰어 읽기 전용 사전검증 → 서버 기동 → HTTP → 3D 렌더 순서. T5 이후도 T4의 조건부 과학 상태를 승계.
- 이번 작업에서 추가 물리 계산, SWIFT 실행, 원본 데이터 수정은 하지 않았다.

## E-069 — T5 읽기 전용 사전검증 PASS (2026-12-03, Manus)
- 사용자 WSL 실행: `import flask, app` OK. 라우트 8개 확인: `/`, `/health`, `/ic`, `/api/ic/list`, `/api/ic/particles/<body>`, `/api/snapshot/<int:index>`, `/api/snapshots`, `/static/<path:filename>`.
- `127.0.0.1:8765` LISTEN 확인. 기존 서버가 실행 중이므로 재기동하지 않는다.
- 다음: 6개 라우트 HTTP 상태 검사, `/api/ic/list` JSON, 서버 로그 tail. 물리 계산·HDF5 수정 없음.

## E-070 — T5 HTTP 검사 PASS (2026-12-03, Manus)
- 서버 로그 00:33:11 기준 6개 라우트 모두 HTTP 200: `/`, `/health`, `/ic`, `/api/ic/list`, `/api/ic/particles/target`, `/api/ic/particles/impactor`.
- `/favicon.ico` 404는 화면 기능과 무관.
- 실행 중인 서버가 `/ic`·`/api/ic/*`를 포함한 최신 앱임을 확인. 재기동하지 않음.
- 다음: Windows 브라우저에서 `/ic` 3D 렌더·전환·확대·단면 확인. 물리 계산·HDF5 수정 없음.

## E-071 — T5 3D 렌더 PASS (2026-12-03, Manus)
- 사용자 스크린샷: `/ic` BOTH 화면에서 원시지구 101,131개·0.8850 M⊕, 테이아 17,196개·0.1325 M⊕가 점 구름으로 표시. MaterialID 400/402 카운트, 단면 슬라이더, "원본 HDF5 읽기 전용" 라벨 확인.
- 3D 영역은 검은 화면이 아니며, 두 천체가 분리된 점 구름으로 보인다.
- 다음: 원본 HDF5의 mtime·SHA-256을 읽기 전용으로 기록해 T5 완료 증거를 마무리한다. 물리 계산·HDF5 수정 없음.

## E-072 — T5 완료 (2026-12-03, Manus)
- HTTP 검사 6/6 라우트 200 (E-070), `/ic` BOTH 3D 렌더 PASS (E-071).
- 원본 HDF5 mtime: target 2026-12-01 23:26:39, impactor 2026-12-01 23:27:56. 브라우저 확인 2026-12-03 00:41보다 이전이므로 T5 중 쓰기 없음.
- SHA-256 기준선: target `594d18919ea0cae8e5809b5ea18517a693f4377b479c5901b16ec3e5a29306ae`, impactor `cc6c255ecdedc26827d4e15fe2a264ed06891822f19ad0713894e1e6f7062080`.
- T5 완료. T5 이후 산출물은 T4의 CONDITIONAL PASS 상태를 승계한다. 다음은 T6 충돌 스냅샷 재생 준비.

## E-073 — T6 읽기 전용 인벤토리 PASS (2026-12-03, Manus)
- T4-2 스냅샷 25개 확인: `t4_impact_r99_box4_0000.hdf5`–`0024.hdf5`, 3,600초 간격, 356 MB.
- `app.py` line 10: `DATA_DIR`은 `SWIFT_SNAPSHOT_DIR` 환경변수로 변경 가능. line 11: `PATTERN`은 `SWIFT_SNAPSHOT_PATTERN` 환경변수로 변경 가능(기본 `demo_impact_n50_*.hdf5`).
- 현재 서버: `DemoImpact/snapshots` 14개를 보고 있음. 코드 패치 없이 환경변수 재기동으로 T4-2 25개를 볼 수 있다.
- 다음: 기존 서버를 종료하고 같은 포트에서 T4-2 경로·패턴으로 재기동. 새 로그는 `/tmp/swift-viewer-8765-t6.log`에 남기고 기존 로그는 보존.

## E-074 — T6 데이터 디렉터리 전환 PASS (2026-12-03, Manus)
- 기존 서버 PID 520 종료, 새 서버 PID 11785 기동. `/health` ok.
- `/api/snapshots`: `count=25`, `data_dir=/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots`, 파일 `t4_impact_r99_box4_0000.hdf5`–`0024.hdf5`.
- 새 로그 `/tmp/swift-viewer-8765-t6.log`; 기존 `/tmp/swift-viewer-8765.log`는 보존.
- 다음: `/api/snapshot/0`, `/api/snapshot/12`, `/api/snapshot/24`의 total/count/positions/유한값 검증.

## E-075 — T6 API 입자 수 PASS, 단위 스케일 이상 및 패치 준비 (2026-12-03, Manus)
- API: [0] total=118327/count=118327/positions=354981, [12] 118220/354660, [24] 117418/352254. 모두 finite=True.
- min/max가 0.0000으로 출력된 원인: viewer `read_snapshot()`이 `Unit length in cgs (U_L)`을 `/Header`에서만 찾는다. T4 결합 HDF5는 `/Units` 그룹에 단위를 저장하므로 viewer가 1.0으로 폴백해 좌표가 약 1e-8배로 축소됐다.
- 패치 스크립트 `GPT/scripts/t6_fix_snapshot_units.py`: `/Header` → `/Units` 순으로 단위를 읽고, 없으면 1.0. app.py 백업·정확히 1회 교체·py_compile·import 검증. 합성 app.py 시험 PASS, 재실행 시 교체 거부 확인.
- HDF5·SWIFT·T4 원본은 수정하지 않는다. 서버 재기동 후 좌표 스케일을 재검증한다.

## E-076 — T6 단위 패치 적용·좌표 스케일 정상화 (2026-12-03, Manus)
- `t6_fix_snapshot_units.py` 실행 PASS: 백업 `app.py.bak_T6UNIT_20261203_010333`, `PATCHED`, `PY_COMPILE OK`, `IMPORT OK` (8 routes).
- 서버 재기동: PID 11785 → 11946. `/health` ok, `/api/snapshots` count=25, T4-2 경로, 0000–0024.
- 스케일 정상화: [0] -1.6453~4.5139, [12] -19.9664~19.3952, [24] -20.2008~19.1613 Earth radii. 패치 전에는 모두 0.0000.
- 다음: 브라우저 충돌 뷰어(`/`)에서 0→12→24 프레임 재생·일시정지·이동 확인. HDF5 미수정.

## E-077 — T6 브라우저 충돌 재생 PASS (2026-12-03, Manus)
- 사용자 스크린샷: 충돌 뷰어 `/`, 프레임 14/25, 파일 `t4_impact_r99_box4_0013.hdf5`, 118,205개 표시/전체 118,205개, 파란색·하얀색 점 구름과 중앙 천체·파편 확인.
- 사용자 확인: 충돌 애니메이션이 정상 동작. 시간 슬라이더·재생/일시정지·속도·점 크기 UI 동작.
- 시각 품질은 거칠지만 기능 실패가 아니라 미관 문제다. T6 합격 기준(실제 HDF5 입자 3D 표시 + 2개 이상 프레임 재생)은 충족.
- 다음: T4-2 스냅샷 mtime/SHA 기준선을 읽기 전용으로 기록해 T6를 닫는다.

## E-078 — T6 완료 (2026-12-03, Manus)
- T4-2 스냅샷 mtime: 0000 2026-12-02 19:50:30, 0013 21:25:05, 0024 22:53:49. 모두 브라우저 확인(2026-12-03 01:06) 이전이므로 T6 중 쓰기 없음.
- SHA-256 기준선: 0000 `e26ce6f847f1eb4241c570049b405709e17bc5aab4fd8307f9ce89b84767fbe3`, 0013 `8e4ac0e9b6eaff33c6a4cea1b073146ffb889fb8b564dc41306a3eb13c483f58`, 0024 `255feafcc1dc5dfa6d9793dedc1fd9d2bf467a395eed10e6ea26605d4b5ef017`.
- T6 기능 PASS(E-077): `/` 충돌 뷰어 14/25 프레임, 118,205개 입자, 파란색·하얀색 애니메이션 정상.
- T6 완료. 다음은 T7 MP4 제작 준비. HDF5·SWIFT·T4 원본은 수정하지 않는다.

## E-079 — T5 3D Scientific Visualization Upgrade v1 착수 (2026-12-03, Manus)
- 사용자 지시: 물리 계산·HDF5·T4-2 YAML 수정 금지, 기존 재생 유지, 서버 임의 종료/재시작 금지, 재시작 필요 시 사전 승인. 렌더링 개선은 물리 개선이 아니다.
- 색상 모드: MaterialID, Density, Internal Energy(온도 필드 없으면 온도로 표기 금지), Origin(확실한 추적 근거 있을 때만).
- MaterialID 확인: 400 forsterite(맨틀), 402 Fe85Si15(핵). 재료 ID이며 천체 기원이 아니다. 두 천체 모두 400/402 보유.
- Origin 확인: `t4_build_combined_ic.py`가 target ParticleID 0..101130 보존, impactor 101131..118326 재부여. ParticleID 범위로 Target/Impactor 구분 가능.
- 다음: T4-2 스냅샷의 필드·단위·MaterialID 분포·ParticleID 범위 읽기 전용 조사.

## E-080 — T5 시각화 HDF5 필드·단위 조사 (2026-12-03, Manus)
- 필드: Coordinates, Densities, Entropies, InternalEnergies, Masses, MaterialIDs, ParticleIDs, Potentials, Pressures, ProgenitorParticleIDs, SmoothingLengths, SplitCounts, SplitTrees, Velocities.
- 단위: U_L=1e8 cm, U_M=1e27 g, U_t=1 s. 밀도 단위 1e3 g/cm³, 비내부에너지 단위 1e16 erg/g.
- Densities 0.0030789–0.012304 code = 3.08–12.30 g/cm³.
- InternalEnergies 1.12375e-6–9.51379e-6 code = 1.12e10–9.51e10 erg/g = 1.12e6–9.51e6 J/kg.
- MaterialID 400:82,843 / 402:35,484. ParticleID target 0..101130(101,131개) / impactor 101131..118326(17,196개). ProgenitorParticleIDs 동일 범위.
- Entropies 전부 0.0, 온도 필드 없음. Internal Energy를 "Specific Internal Energy"로 표시하고 온도로 표기하지 않는다.
- 다음: viewer static 파일 구조와 현재 렌더링 코드 확인.

## E-081 — T5 viewer static 구조 확인 (2026-12-03, Manus)
- `/home/soulm/SWIFT/universe_simulator/static`: `app.js` 10,415 B/344줄, `index.html` 3,052 B/89줄, `style.css` 4,334 B/293줄.
- Git status: `DemoImpact/plot_snapshots.py` 수정, `.backup`·`before_fix`·`original` 백업, `DemoImpactRun2/3/4` untracked. 사용자 변경·백업·실행 산출물은 건드리지 않는다.
- 다음: `index.html`·`app.js`를 읽고 현재 `THREE.Points`/`PointsMaterial`·카메라·재생 루프 구조를 분석.

## E-082 — T5 현재 렌더링 코드 분석 (2026-12-03, Manus)
- `app.js`: 동일 geometry를 공유하는 두 `THREE.Points` 레이어. `glowMaterial` 파란색 AdditiveBlending size 0.16/opacity 0.68, `coreMaterial` 흰색 AdditiveBlending size 0.035/opacity 0.96. 중앙 흰색 과노출 원인.
- `pointSize` 슬라이더는 두 레이어 크기를 동시에 스케일. `frameCamera`는 index 0에서만 호출.
- `loadSnapshot()`은 `/api/snapshot/<index>`의 `positions`만 사용. 색상 모드·시간 표시·스냅샷 번호 표시 없음.
- v1 방향: 단일 `THREE.Points` + 정점 색상 + NormalBlending, 데이터 필드 기반 색상, 기존 재생·녹화·OrbitControls 유지.
- 다음: `app.py`·`style.css` 읽고 최소 패치 위치 확정.

## E-083 — T5 3D Scientific Visualization v1 구현 (2026-12-03, Manus)
- 새 viewer 파일: `GPT/viewer/t5/backend_t5.py`, `index.html`, `app.js`, `style_additions.css`.
- 백엔드: 기존 `/api/snapshot/<index>` 유지, `/api/snapshot/<index>/full`(base64 배열)와 `/api/snapshot/meta` 추가. HDF5는 읽기 전용.
- 프론트: 단일 `THREE.Points`, 정점 색상, NormalBlending, depthWrite=true, alphaTest=0.30, toneMapped=false. 기존 2중 AdditiveBlending 제거.
- 색상 모드: MaterialID(400/402), Density(g/cm³, log), Specific Internal Energy(erg/g, 선형), Origin(ParticleID 0..101130/101131..118326). 온도 표기 없음.
- 파일 SHA-256: backend `aa8f185d...`, index `0b693242...`, app.js `43fc99dc...`, style `b03d9343...`.
- 다음: 클라우드 모의 118,327개 검증.

## E-084 — T5 v1 클라우드 검증 (2026-12-03, Manus)
- 모의 HDF5 118,327개(target 101,131/impactor 17,196), MaterialID 400:82,843/402:35,484, Density 2.88–12.61 g/cm³, IE 1.12e10–9.48e10 erg/g.
- Playwright/Chromium: 4색 모드 전환 정상, JS 오류 0, 초기 로딩 약 0.8초, rAF 약 6 fps(headless SwiftShader, GPU 아님).
- 개선 전(old 2중 AdditiveBlending)은 target이 흰 덩어리, 개선 후는 MaterialID 표면 입자가 보임. 비교 이미지 `GPT/docs/assets/T5_before_after_viewport.png`.
- 기존 `/api/snapshot/<index>`와 새 `/full`/`meta` 정상. `/full`/`meta`가 없을 때 positions-only 레거시 폴백 정상.
- 패치된 실제 `app.py` 복사본에서 `IMPORT OK`, 라우트 10개(IC 포함), 적용 스크립트 PASS. 서버 재시작 없음.
- 다음: WSL 적용 전 사용자 승인.

## E-085 — T5 v1 WSL 적용 대기 (2026-12-03, Manus)
- `GPT/scripts/t5_apply_visualization.py`: 백업 후 `app.py` T5 블록 삽입, static 3파일 교체, `py_compile`/`import app` 검사. 서버 재시작 없음.
- `GPT/scripts/t5_verify_viewer.py`: 재시작 후 25개 스냅샷, 입자 수 118,327/118,220/117,418, 좌표 불변, MaterialID/Origin, HDF5/YAML SHA 검증.
- 사용자 적용 명령과 재시작 명령은 `GPT/docs/T5_VISUALIZATION_V1.md` 8절. 재시작 전 승인 필요.
- 실제 T4-2 화면·25개 검증은 아직 수행하지 않았다. T4 Scientific CONDITIONAL PASS 승계.

## E-086 — T5 v1 WSL 적용 PASS (2026-12-03, Manus)
- 사용자 실행: `t5_apply_visualization.py --commit f8a9f200...` (WSL venv python).
- 결과: `checks=13 failures=0`, `STATUS=PASS`, `server_restarted=False`, `restart_required=True`.
- 백업 접미사 `.bak_T5VIS_20261203_014424`. app.py T5 블록 삽입, static 3파일 교체, style 추가, `py_compile`/`import app` PASS.
- HDF5/YAML SHA-256 5개 전부 unchanged. T4-2 산출물·YAML·SWIFT 계산 변경 없음.
- 기존 서버는 아직 old app.py로 실행 중. 재시작 전 브라우저 새로고침 시 레거시 positions-only 모드로 표시됨.
- 다음: 사용자 재시작 승인 후 T5 env로 재기동, `/api/snapshot/meta`·`/full` 확인, `t5_verify_viewer.py` 실행.

## E-087 — T5 v1 실제 T4-2 25개 스냅샷 검증 PASS (2026-12-03, Manus)
- 서버 재시작: OLD_PID=11946 → NEW_PID=12259, T5 env (`SWIFT_SNAPSHOT_DT=3600`, `SWIFT_ORIGIN_SPLIT=101131`).
- `/api/snapshot/meta`: count=25, density 0.0192229–12.32205 g/cm³, ie 1.10143e10–8.58994e11 erg/g, origin target 101,131 / impactor 17,196.
- density/ie 전역 범위가 초기 스냅샷보다 넓은 것은 충돌 후 저밀도 잔해·충격 가열 입자를 포함하기 때문. 초기 스냅샷 0 값은 3.08–12.30 g/cm³, 1.12e10–9.51e10 erg/g.
- `t5_verify_viewer.py`: checks=203 failures=0 warnings=0, `STATUS=PASS`. 25개 전부 로딩, count 118,327/118,220/117,418, legacy/full 좌표 allclose 1e-6, MaterialID 82,843/35,484, Origin 101,131/17,196, SHA 5개 unchanged.
- 다음: 브라우저 4색 모드·재생·카메라·녹화 확인 및 실제 스크린샷 확보.

## E-088 — T7 MP4 v1/v2 변환 및 검증 (2026-12-03, Manus)
- v1 `DemoImpactRun4/T7_collision.mp4`: H.264 1280×720 30 fps 31.333333 s, 1,706,162 B, SHA-256 `418821b2ecf458a7853d03ce8ebafe84724e3693fe35731a80fb5d532e17f8db`, `yuvj420p`. 25 checks / 1 FAIL(픽셀 포맷).
- v2 `DemoImpactRun4/T7_collision_v2.mp4`: H.264 1280×720 30 fps 31.333333 s, 1,652,121 B, SHA-256 `fbd3be57f9f590b888219eb2915ae627ba8c39558670469866953f80248dfd0d`, **`yuv420p`**. 25 checks / **0 FAIL**. v1 보존.
- 소스 `(3).webm`: SHA-256 `33d148de1d5886e170ce354555cc695be95f4020e07cc451868fad70bfcd57f8`, VP9 1132×635 31.30283 s, color_range=pc. 원본 불변.
- v2 보정: `scale=...:in_range=full:out_range=tv,pad=...,format=yuv420p` + `-color_range tv -pix_fmt yuv420p`. `--tv-range` 스크립트 SHA-256 `25c892c46774a13ce0407e7cf37d568a8b6a661f452ed694ae0d7fa43fa04458`, 커밋 `807241e42`.
- v1 썸네일 6장 육안 확인: 초기 원시지구+테이아 분리 → 중간 병합 천체+잔해 호 → 후기 잔해 확산. 소스와 MP4 장면 일치, 세 프레임 SHA 모두 다름. v2도 첫/중간/끝 프레임 SHA 모두 다름.
- T7 체크리스트 7개 기술 검증 PASS. 상세: `GPT/docs/T7_CONVERSION_FINAL.md`.
- 화질 한계: 1132×635→1280×720 업스케일, 프레임 보간 없음, 25개 스냅샷 약 1초 간격. T7 기능 검증용이며 고화질 완성본 아님.
- **T4-2 Engineering PASS / Scientific CONDITIONAL PASS 유지.** Issue #7은 OPEN, 사용자 최종 완료 승인 대기. MP4/WebM/HDF5는 Git 제외.

## E-089 — T7 완료 및 Issue #7 종료 (2026-12-03 14:14, Manus)
- 사용자가 **v2 최종 육안 검토 PASS**를 명시했다. 기술 검증 25/25 PASS와 육안 검토 PASS를 함께 T7 완료 근거로 기록한다.
- v2 `T7_collision_v2.mp4`: H.264 1280×720 30 fps 31.333333 s, `yuv420p`, 1,652,121 B, SHA-256 `fbd3be57f9f590b888219eb2915ae627ba8c39558670469866953f80248dfd0d`.
- v1 `T7_collision.mp4`: `yuvj420p`, 1,706,162 B, SHA-256 `418821b2...e17f8db`, 중간 산출물로 보존.
- 원본 WebM SHA-256 `33d148de1d5886e170ce354555cc695be95f4020e07cc451868fad70bfcd57f8` 불변.
- T7 체크리스트 7/7 PASS. `soul047/SWIFT_0#7`에 사용자 v2 육안 PASS 증거를 포함한 코멘트를 남기고 **CLOSED (completed)**.
- T7은 완료 처리하며 반복하지 않는다. 상세: `GPT/docs/T7_CLOSURE.md`.
- **T4-2 Engineering PASS / Scientific CONDITIONAL PASS 유지.** 다음은 T8 읽기 전용 사전점검.

## E-090 — T8 읽기 전용 사전점검 준비 (2026-12-03, Manus)
- T8 구현 전 RUN_ID·매니페스트·로그·Restart·백업·Git 상태를 읽는 사전점검을 시작했다. 수정·재실행·서버 재시작 없음.
- 스크립트 `GPT/scripts/t8_preflight_readonly.py` (505줄, SHA-256 `483c031876ddce95af031397443076983b32b36efe87f5f477362d8f12e4e5ac`, 커밋 `706bbd60d`). 출력은 `/tmp/t8_preflight_<timestamp>.json|log`만.
- 저장소 쪽 확인: T9/T10은 RUN_ID와 기존 디렉터리 거부 선례가 있다. 그러나 T4B `run_id=T4B-r99-box4` vs 디렉터리 `DemoImpactRun4` vs YAML `r99_box4`가 혼재하고, T4B manifest의 execution start/end/exit_code는 null이다.
- `.gitignore`는 `*.hdf5`, `snapshots`, `restart`, examples MP4를 제외한다. 현재 Cloud 저장소에 추적된 HDF5/MP4/WebM은 없다. 다만 대용량 보관 위치·보존 기간·복구 절차는 문서화되지 않았다.
- 백업 흔적: `/home/soulm/SWIFT-build-backups/20261201-172524`, T1 백업, viewer `.bak_*`가 문서에 있으나 중앙 인덱스가 없다.
- 상태: **WSL 읽기 전용 실행 결과 대기**. 상세: `GPT/docs/T8_PREFLIGHT.md`. T4-2 조건부 상태 유지.


## E-091 — T8 Phase 0–3 Sandbox 및 WSL 증거 상태 정리 (2026-12-04, Manus/user report)
- T8 Phase 0–1 문서 작성과 E-091 기록은 이전 Manus 작업에서 완료됐다고 보고됐으나, 이 시점의 remote master(c825736a)에는 해당 문서가 반영되지 않은 상태였다. 이번 재기준선 PR에서 canonical planning documents로 반영한다.
- WSL read-only preflight 사용자 실행 결과: PASS=13, FAIL=0, WARN=10, STATUS=WARN. Dirty worktrees, *.h5/*.webm ignore gap, incomplete manifests, RUN_ID/directory mismatch를 후속 항목으로 남겼다.
- Phase 2 Sandbox report: 13/13 PASS. Phase 3 Sandbox report: 31/31 PASS. 이들은 Sandbox 결과이며 WSL ext4 실증이 아니다.
- T24 WSL evidence audit 최종 CONDITIONAL. snapshots 0000/0013/0024 prefix-only; 나머지 22 snapshots, Restart 2개, XMF, statistics.txt, swift_run.log의 historical full-SHA baseline unavailable.
- 실제 WSL Phase 3 적용, Registry/RUNS_ROOT/Manifest 생성, SWIFT 계산, Flask restart는 수행하지 않았다.

## E-092 — SWIFT platform rebaseline 및 ticket 순서 재정렬 (2026-12-04, ChatGPT/GitHub)
- 사용자 승인 방향: WSL ext4를 실행 제어/Registry/outbox 계층으로, D:\\SWIFT_DATA를 대용량 artifact/render 저장소로, Supabase PostgreSQL을 영구 실험/운영 장부로 분리한다.
- FHD 1920×1080을 기본 렌더링 목표로 정하고, frame stream을 FFmpeg pipe로 전달해 중간 PNG sequence 장기 보관을 피한다. 4K는 후속 profile.
- canonical next sequence: T12 incident recovery/evidence baseline → T8 WSL execution safety → T13 D: storage validation/lifecycle → T14 Supabase ledger/RLS/operations → T15 FHD offline renderer. T11 portability/profile work runs in parallel.
- GitHub issue #4 T4는 사용자 승인 CONDITIONAL PASS를 반영해 closed; issue #5 T5 service objective is closed. #8 and #11 remain open. Existing #12–#15 are canonical new platform tickets.
- Duplicate draft issues #16–#21 were closed as duplicates and linked to canonical #12–#15; no duplicate workstream remains.
- Planning documents and ticket index were fast-forward uploaded to master in commit d27d9557e26dc26c21de92a65b35ba391e45e3c4 (base c825736a); no local WSL files or runtime services were changed. No WSL files, D: contents, Supabase project, HDF5/YAML/Restart, SWIFT process or Flask server were changed.

## E-093 — T12 종료: T4-1 조사 종료 및 T4-2 35/43 기준선 (2026-12-12, Manus/user report)

- T12 상태: **CLOSED (2026-12-12)**. 사용자가 T4-1 추가 복구 조사 종료를 승인했다. 기존 T4-1/T4-2 RUN_DIR, HDF5, YAML, 로그, Restart는 수정·이동·삭제·압축하지 않았다.
- T4-1: **NOT_RECOVERED / SEARCH_CLOSED_BY_USER**. 현재 41개 중 원본 7개 보존, 2026-12-03 재실행 덮어쓰기 34개. WSL 내부, D:\SOULM, D:\SWIFT_DATA, VSS, File History, 사용자 확인 백업 범위에서 원본 snapshots/Restart/statistics를 발견하지 못했다. 법의학적 디스크 이미징·삭제 파일 카빙·VHDX unallocated block 분석은 수행하지 않았다.
- T4-2: **43/43 파일 존재**, **35/43 과거 SHA 기준선**, **T24 33/33 MATCH**, mismatch 0, missing 0, **no-baseline 8**. Historical integrity는 **CONDITIONAL**을 유지한다. 남은 8개는 `dependency_graph_0.csv`, `swift_run.log`, `t4b_build_report.json`, `t4b_manifest.json`, `t4b_validation.json`, `t4b_yaml_manifest.json`, `task_level_0.txt`, `timesteps.txt`다.
- T4-2 Scientific: **CONDITIONAL PASS 유지**. bound loss 0.07756%, energy residual -0.0483%, final mass 99.29%, unbound fraction 89.051%로 90% 기준에 0.949%p 미달하며 기준을 완화하지 않는다.
- T24는 2026-12-03 23:06:04 KST 생성 기준선이다. 33/33 MATCH는 T24 목록과 T12 현재 inventory의 일치를 뜻하며, 2026-12-02 실행 종료 시점의 동일성을 소급 증명하지 않는다. 현재 SHA를 과거 기준선으로 backfill하지 않는다.
- T8은 **OPEN**이다. T12 종료 시점 Sandbox 시험은 Phase 2 13/13 + Phase 3 17/17 = **30/30**이며 역사적 스냅샷이다. 기존 E-091의 Phase 3 31/31 표기는 17/17 + 13/13 = 30/30으로 정정한다. WSL ext4 적용·검증은 아직 없다.
- 증거: `GPT/docs/T12_CLOSURE.md`, `GPT/docs/T12_CLOSURE_REPORT.md`, `GPT/evidence/T12_2026-12-12/SHA256SUMS`, `T24_vs_T12_comparison.csv`, `T4-2_43_evidence_levels.csv`, `T4-1_41_classification.csv`.
- 이 기록은 읽기 전용 증거 조사와 Git 기록이다. 실제 SWIFT 계산, WSL 운영 적용, Registry/RUNS_ROOT 생성, Supabase schema 변경, Flask 재시작은 수행하지 않았다.

## E-094 — 2026-12-12 플랫폼 현황 정정 (기록)

- Supabase `swift-run-registry`는 **ACTIVE_HEALTHY**, PostgreSQL 17, public tables 0, migrations 0으로 확인됐다. 프로젝트 생성·재활성화 사실은 기록하지만 schema/RLS/SWIFT 연동은 아직 구현되지 않았다.
- `D:\SWIFT_DATA`의 우선 용도는 렌더링 작업·대용량 임시 파일·최종 MP4다. 과학 원본 HDF5/Restart/YAML/log는 WSL ext4에 유지하며 자동 이전하지 않는다. WSL mount, filesystem, capacity, I/O, rename/copy semantics는 T13에서 검증한다.
- T8은 OPEN이며 T12 종료 시점 Sandbox 30/30은 역사값이다. T8 신규 시험·구현은 이 A2 기록에 포함하지 않는다.
- 실제 WSL 적용, SWIFT 계산, 운영 Registry/RUNS_ROOT 생성, Supabase 변경, Flask 재시작은 수행하지 않았다.

## E-095 — T8 B1/B2 개발 브랜치 통합: 46/46 및 T14 11/11 (2026-12-12, Manus)

- 기준 master는 T12 PR #22 merge commit `eaaec43ea322634c16f98406356ed1b64d8722aa`다. T8은 `t8/phase3-safety-v2` 개발 브랜치에서 B1(T8 실행 보호 코드·시험·증거)과 B2(T14/Host Profile/Outbox 계약)로 분리한다. T12 변경은 중복 적용하지 않았고 T12 evidence tree도 변경하지 않았다.
- B1 검증: Phase 2 **13/13**, Phase 3 **17/17**, Safety S01–S16 **16/16**, 전체 **46/46 PASS**. `t8_pathguard.py`의 output/input 역할 분리와 command YAML binding 결함을 synthetic fixture로 재현·수정했고, S13–S16, fd 기반 binary exec, early failure manifest `manifest_scope=early_failure`를 포함했다.
- B2 검증: T14 event schema positive **4/4**, negative **7/7**, 합계 **11/11 PASS**. UUIDv7 `event_id`/`run_uid`/`attempt_uid`/`idempotency_key`, JSONL append-only Outbox, `sync_state.json` 분리, Supabase idempotent sync interface를 계약으로 고정했다. SQLite Registry+Outbox 통합은 T8 source-of-truth 변경이므로 별도 승인 전 **DEFERRED**다.
- ChatGPT 독립 42/42 JSON 원본을 B1 증거로 보존한다. SHA-256은 `5eeb05cd8367764b49093aac6dedf20c9027365faed3abd9d52423be7ad30654`이며, 이는 46/46 clean-clone 결과와 별개의 역사적 독립 검증이다.
- T8은 **OPEN**이다. 46/46과 11/11은 단일 Linux Sandbox clean clone 결과이며 WSL ext4 운영 PASS가 아니다. WSL 재시험, last-good 정책, early failure manifest WSL 확인, binary TOCTOU 잔여 창, O-01 실제 Registry/RUNS_ROOT 생성, Supabase schema/RLS는 별도 Gate다.
- 실제 SWIFT 계산, WSL 운영 적용, 운영 Registry/RUNS_ROOT 생성, 기존 HDF5/YAML/log/Restart 변경, Supabase 실제 변경, Flask 재시작, master merge는 수행하지 않았다.

## E-096 — T8 B3/B4 격리 런타임 프로토타입 52/52 (2026-12-13, Manus)

- B3(ID/Host Profile)와 B4(SQLite Registry+Outbox)를 `GPT/scripts/t8/t14/`에 격리 구현했다. 실제 WSL 운영 코드, 운영 Registry/RUNS_ROOT, 실제 Host Profile, 실제 SWIFT, 실제 Supabase와 분리했다.
- B3 시험: **12/12 PASS**. UUIDv7 형식·중복·비-v7 거부, `run_uid`/`attempt_uid`/`event_id`/`display_run_id` 분리, Host Profile v1.0/v1.1, Linux/WSL 조건 분리, 절대경로·symlink·control/RUNS_ROOT 분리, protected science root guard.
- B4 시험: **25/25 PASS**. 단일 transaction 예약, immutable event trigger, duplicate/quarantine, run-level/attempt-level sequence, canonical bytes/hash chain, finite JSON/payload/path/SHA/range 검증, sync state 재구성, fake Supabase 부모→자식 replay, recovery, runtime diagnostics, backup/restore/integrity_check, legacy JSON/JSONL bytes/SHA 보존, clock regression.
- Fault injection: **15/15 PASS**. transaction 전 SIGKILL, Registry insert 후 event 전 SIGKILL, event insert 후 commit 전 SIGKILL, commit 후 RUN_DIR 전 SIGKILL, RUN_DIR 후 process 전 SIGKILL, ENOSPC/fsync, 4-writer 동시 예약, UID/idempotency 충돌, duplicate send, network failure/reconnect, WAL backup/restore, Host Profile escape, science original 보호, clock regression, remote response loss.
- 기존 회귀: T8 Phase 2 **13/13**, Phase 3 **17/17**, Safety **16/16**, 전체 **46/46 PASS**. T14 positive **4/4**, negative **7/7**, 합계 **11/11 PASS**.
- 판정: **B3/B4 prototype PASS (sandbox only) / operational adoption DEFERRED**. SQLite는 단일 Registry+Outbox 후보로 기술 검증됐지만, 실제 WSL ext4·운영 RUNS_ROOT·실제 Supabase 검증 전에는 운영 전환이 아니다.
- 기존 T14 v1.0 JSONL 계약과 역사 증거는 보존한다. 새 decision은 `DECISION-T14-STORAGE-002`로 기록했고, `DECISION-T14-STORAGE-001`의 DEFERRED 역사는 삭제하지 않았다.
- 실제 SWIFT 계산, WSL 운영 적용, 운영 Registry/RUNS_ROOT/Host Profile 생성, 기존 HDF5/YAML/log/Restart 변경, Supabase 실제 변경, Flask 재시작, master merge는 수행하지 않았다. T8/T14는 **OPEN** 유지다.
- 증거: `GPT/evidence/T8_2026-12-13/T14_RUNTIME_RESULTS.json`. 상세: `GPT/docs/T14_RUNTIME_PROTOTYPE_DESIGN.md`.

## E-097 — T8 B5/B6/B7 런타임 보강 및 WSL evidence 독립 검증 (2026-12-13, Manus)

- B5 정합성·동기화 보강 **20/20 PASS**, B6 Runner 연결·crash window **12/12 PASS**, B7 launch ambiguity hardening **12/12 PASS**. 기존 B3/B4/Fault **52/52**, T8 Phase 2 13/13 + Phase 3 17/17 + Safety 16/16 = **46/46**, T14 schema positive 4/4 + negative 7/7 = **11/11** 회귀도 유지했다.
- B7은 `LAUNCH_INTENT.json`과 SQLite `launch_intent_utc`/`launch_intent_sha256`/`launch_nonce`를 process 생성 전에 durable하게 기록한다. child는 `PROCESS_REGISTRATION.json`을 쓰고 `LAUNCH_GO`에서 대기하며, parent가 registration 검증 → `PROCESS_STARTING.json` → `attempt_started` commit 후 gate를 연다.
- B7 recovery는 launch intent가 있는데 PID/evidence/scan이 불확실하면 attempt=`unknown`, run=`quarantined`, code=`PROCESS_LAUNCH_AMBIGUOUS`로 분류한다. live registration/`PROCESS_STARTING`/`/proc` scan은 자동 kill 없이 채택하고, dead recorded PID는 `interrupted`로 처리한다. quarantined run은 재예약·추가 attempt를 거부한다.
- B7-11은 runner process를 실제 SIGKILL(`returncode=-9`)로 종료했고, B7-12는 child normal exit(`returncode=0`)를 시험했다. B7-01~B7-10은 주입된 Python exception이다. 세 메커니즘을 같은 결과로 합산하지 않는다.
- B5-09의 역사 결과는 변경하지 않는다. launch intent 없이 직접 store를 만든 fixture는 계속 `failed_before_start`를 기대하며, B7은 durable intent 이후의 새 기준을 별도 시험 파일에서 검증한다.
- 사용자 제공 WSL evidence archive를 독립 검증했다: archive SHA `126bb93888c1e47755007e4a5c0441634fa2ace0baf9d1bf31e5108cf99befec`, 내부 report 4/4 SHA 일치, SQLite `integrity_check=ok`, `foreign_key_check=[]`, event chain 7/7, Manifest/SHA256SUMS 3/3 OK, WSL B5 20/20 + B6 12/12 + Fault 15/15 = **47/47**. WSL B5-09 결함(`child_alive=true`, `sealed_before_start`)을 확인했다. Raw archive·SQLite·PID·boot ID·token은 공개 저장소에 넣지 않았다.
- `GPT/docs/T13_T14_OPERATIONAL_CUTOVER_PLAN.md`에 T13 독립 백업, SQLite cutover, rollback, Supabase single ingest RPC/PC-scoped auth 원칙을 read-only 설계로 기록했다. 실제 SQLite 파일·운영 Registry/RUNS_ROOT·실제 Supabase schema/RPC/RLS는 만들지 않았다.
- T8/T14는 **OPEN**이다. 실제 SWIFT 계산, WSL 운영 적용, 기존 HDF5/YAML/log/Restart 변경, Supabase 실제 변경, Flask 재시작, master merge는 수행하지 않았다.
- 증거: `GPT/evidence/T8_2026-12-13/B7/`.

## E-098 — T14 Supabase 계약 v1.1 및 B7 WSL 재검증 명령서 (2026-12-13, Manus)

- `GPT/docs/T14_SUPABASE_INTERFACE_CONTRACT.md`를 v1.1로 보완했다. v1.0의 service-role runtime secret과 direct PostgREST upsert 대안을 폐기하고, PC는 anon public key + host-scoped 제한 JWT로 단일 `t14_ingest_event` RPC만 호출하도록 고정했다.
- RPC는 `auth.jwt()->>'host_id'`를 서버 측 정본으로 사용하며, JWT `host_id`와 event `host_id`가 다르면 `AUTH_HOST_MISMATCH`로 원장 insert 전에 거부한다. `authenticated`에는 RPC `EXECUTE`만 grant하고 table direct DML은 revoke한다.
- service-role key는 서버 측 migration/admin 전용으로 제한했고, PC runtime·Host Profile·로그·event·ZIP에 배포하지 않는다. Direct PostgREST upsert는 원자성·최소 권한·감사 우회 때문에 전면 금지했다.
- `GPT/docs/T14_LOCAL_FIRST_IMPLEMENTATION_PLAN.md`, `GPT/docs/T14_OUTBOX_EVENT_CONTRACT.md`, `GPT/docs/SUPABASE_LEDGER_DESIGN.md`의 service-role/upsert 표현도 v1.1과 일치하도록 정정했다.
- `GPT/docs/T14_B7_WSL_REVALIDATION.md`에 실제 WSL 재검증 명령을 정리했다. `/tmp` 새 디렉터리에서 B7 12/12, B5 20/20, B6 12/12, runtime 52/52, T8 46/46, WSL dry-run PASS를 확인하고, 실패 시 temp 증거를 보존한다. 실제 WSL 실행은 별도 승인 전 금지다.
- 실제 Supabase schema/RPC/RLS/JWT, 실제 SWIFT 계산, 운영 Registry/RUNS_ROOT, 기존 과학 원본은 변경하지 않았다. T8/T14는 **OPEN**이다.

## E-099 — T8 B7.1 launch cleanup·running gate 보완 (2026-12-13, Manus)

- B7.1 코드·시험 commit은 `79017b165ddcf167d389e07768631133bc0f407b`다. B7 commit `9811bed107730ca09a4eef98c12e308da97903c3`의 후속이며, master merge는 하지 않았다.
- PID-only cleanup을 제거했다. `terminate_verified_process()`는 PID, boot ID, process start ticks, run/attempt/nonce, argv, token SHA-256, command SHA-256을 검증하고 Linux pidfd로 신호를 보낸다. 신원이 불확실하거나 pidfd를 사용할 수 없으면 임의 PID에 신호를 보내지 않는다. B7-11 정리는 이 helper를 사용한다.
- SQLite `running` commit 직후 `LAUNCH_GO` 생성 전 crash window를 보완했다. `running` attempt도 reconciliation 대상으로 삼고, live identity가 검증되면 gate를 1회만 공개한다. live이지만 불확실하면 gate 없이 attempt=`unknown`, run=`quarantined`로 전환하며, `start_prepared_attempt()` 재호출·새 attempt·자동 restart는 하지 않는다.
- `/proc` scan은 일치 process가 2개 이상이면 첫 PID를 채택하지 않고 `PROCESS_LAUNCH_AMBIGUOUS_MULTIPLE`로 quarantine한다. gate는 `_create_gate_once()`의 fsync + hard-link로 공개해 기존 gate를 덮어쓰지 않는다.
- 시험 결과: B7 **17/17 PASS** (기존 B7-01~B7-12 + 신규 B7-13~B7-17). 기존 역사 회귀 **153/153 PASS**: B7 historical 12 + B5 20 + B6 12 + B3/B4/Fault 52 + T8 46 + T14 schema 11. WSL temp-only dry-run PASS.
- `GPT/docs/T14_B7_WSL_REVALIDATION.md`를 실제 WSL ext4 기준으로 수정했다. source path `/home/soulm/T8_WSL_VALIDATION/source-b7`, test root `/home/soulm/T8_WSL_VALIDATION` 아래 신규 디렉터리, `TMPDIR` 명시, `findmnt` ext4 검증, commit `79017b165ddcf167d389e07768631133bc0f407b` 고정. `/tmp`는 tmpfs이므로 사용하지 않는다.
- 실제 SWIFT 계산, 운영 Registry/RUNS_ROOT/Host Profile, 실제 Supabase 변경, Flask 재시작, master merge는 수행하지 않았다. T8/T14는 **OPEN**이다.
- 증거: `GPT/evidence/T8_2026-12-13/B7_1/`.

## E-100 — B7.1 실제 WSL 증거 독립 검증 및 T13 1단계 준비 (2026-12-13, Manus)

- 사용자가 실제 WSL ext4에서 실행한 B7.1 결과 archive를 독립 검증했다. Archive는 **18,220 bytes**, SHA-256 **`9974cf37a9bb2eff5e33b0bb66d10e42632a3f34a932270dcf652defec6cfdbf`**로 기대값과 일치했다. 안전한 추출 결과 **20 members**, unsafe path **0**, symlink/hardlink/device/FIFO **0/0/0/0**이었고 원본 archive는 변경하지 않았다.
- 내부 보고서 **7/7 SHA-256 일치**, T8 report의 source SHA **34/34**, schema/sample SHA **2/2** 일치. B7 **17/17**, B5 **20/20**, B6 **12/12**, runtime **52/52**, T8 **46/46**, T14 schema **11/11**, 합계 **158/158 PASS**, failed **0**을 확인했다. 이는 사용자가 WSL에서 실행한 결과 증거의 검증이며, Manus의 WSL 재실행 결과가 아니다.
- SQLite `integrity_check=ok`, Foreign Key 위반 **0**, WAL. hosts/runs/run_attempts/reservations **1/1/1/1**, outbox/sync_state **7/7**, incidents/quarantine/orphans **0/0/0**, run/attempt `completed`, reservation `committed`.
- Canonical event bytes/hash **7/7**, chain **7/7**, event type 순서 `run_reserved → attempt_started → 4× artifact_recorded → attempt_completed`. Artifact **4/4** 해시·크기 일치, `SHA256SUMS` **3/3 OK**. Launch 4단계 증거는 일관성 PASS였고, `LAUNCH_GO`는 3 bytes / `c2fc355f...792df`였다. PID·boot ID·token 값은 공개하지 않았다.
- Dry-run report **PASS**, sync **7/7**, remote events **7**, artifacts **4**, incidents **0**, rejected **0**, `swift_invoked=false`, `supabase_connected=false`, `auto_kill=false`, `auto_restart=false`. Run/Attempt/Manifest/Summary 일관성도 PASS였다.
- 판정: **WSL_RUNTIME_PROTOTYPE_VALIDATED** / **OPERATIONAL_ADOPTION_DEFERRED**. 이 판정은 증거 패키지의 무결성 검증이며, 운영 Registry/RUNS_ROOT 전환, 실제 SWIFT 계산, 실제 Supabase 연결, T13 storage semantics 검증 완료를 뜻하지 않는다.
- 비식별화 증거는 `GPT/evidence/T8_2026-12-13/B7_1_WSL_VERIFICATION/`에 보존했다. `README.md`, `WSL_VERIFICATION_RESULT.json`(45/45 checks), 7개 report hash 목록 `REPORT_SHA256SUMS`, `SHA256SUMS`를 포함한다. Raw archive, SQLite, PID, boot ID, token, 절대경로는 공개 저장소에 넣지 않았다.
- `GPT/docs/T13_STORAGE_READONLY_STAGE1.md`에 실제 사용자 PC의 읽기 전용 1단계 절차를 작성했다. Windows 물리 디스크/파티션/볼륨, C:/D: 물리 관계, WSL ext4, `/mnt/d` mount semantics, 여유 공간을 한 명령씩 확인한다. 첫 명령은 `powershell.exe -NoProfile -Command "Get-Disk | Select-Object ... | Format-Table -AutoSize"`이며, 실제 실행은 아직 하지 않았다.
- T13 1단계는 **READ-ONLY**이며 파일 생성·이동·삭제, mount 변경, SWIFT 실행, 운영 Registry/RUNS_ROOT 생성, Supabase 변경을 하지 않는다. T13/T14/T8은 계속 **OPEN**이다.
- 증거: `GPT/evidence/T8_2026-12-13/B7_1_WSL_VERIFICATION/`. 절차: `GPT/docs/T13_STORAGE_READONLY_STAGE1.md`.

## E-101 — T13 1단계 실제 저장소 기준선 및 의미론 시험 준비 (2026-12-13, Manus)

- 사용자가 실제 Windows/WSL에서 읽기 전용으로 확인한 T13 1단계 결과를 `GPT/evidence/T13_2026-12-13/`에 기록했다. Manus가 사용자 PC에서 명령을 실행한 것은 아니다.
- C:는 Disk 1의 TS512GSSD370S SATA SSD, NTFS, 475.347 GiB, free 73.200 GiB다. D:는 Disk 0의 WDC WD10EZEX-22MFCA0 SATA HDD, NTFS, 931.496 GiB, free 914.765 GiB다. 판정은 **`C_D_DIFFERENT_PHYSICAL_DISK`**다. DiskNumber는 하드웨어 변경 후 달라질 수 있으므로 모델·크기를 교차 근거로 사용했고, `Get-PhysicalDisk` 별도 출력은 미확인으로 남겼다.
- `/mnt/d`는 FSTYPE `9p`, `rw,noatime,aname=drvfs;path=D:\;uid=1000;gid=1000;symlinkroot=/mnt/,cache=0x`로 기록됐다. `D:\SWIFT_DATA`는 존재, 파일 0개, `du` 0, `df` 932G/17G/915G/2%다.
- WSL ext4의 FSTYPE와 여유 공간은 이번 보고에 없어 **UNVERIFIED**로 남겼다. C: 여유 공간은 VHDX 내부 ext4 여유 공간과 같지 않다. 따라서 1단계 판정은 **`PARTIAL_READONLY_BASELINE`**이며, T13은 **OPEN**이다.
- `GPT/scripts/t13/t13_fs_semantics.py`를 작성했다. `O_EXCL`, rename/replace, `renameat2(RENAME_NOREPLACE)`, hardlink overwrite protection, `flock`/`lockf` child-process lock, file/directory fsync, symlink/hardlink, permissions, case sensitivity, SHA-256, 64 MiB bounded sequential I/O를 시험한다.
- 스크립트 안전장치: root basename `T13_SCRATCH` 강제, `SWIFT`/`SWIFT_0`/`RUNS_ROOT`/`registry`/`DemoImpactRun*` 포함 경로 거부, 고유 `run-...` 디렉터리와 ownership marker, 기본 cleanup 없음, 출력 덮어쓰기 거부, 여유 공간 사전 확인. 기본 최대 예상 사용량은 96 MiB, 허용 상한은 256 MiB다.
- Manus sandbox ext4에서 스크립트를 시험했다: **16개 중 14 PASS + 2 OBSERVED, FAIL 0, ERROR 0**. OBSERVED는 `replace_existing`(POSIX 덮어쓰기)과 `case_sensitivity`(대소문자 구분)다. Safety guard 3종(기존 output, 과도한 max-total, 보호 경로)은 모두 거부됐고, `--cleanup`은 ownership marker가 일치하는 scratch만 제거했다.
- Sandbox 결과는 **Manus sandbox ext4 script validation**일 뿐 사용자 WSL ext4 또는 D: DrvFs 측정이 아니다. 증거는 `GPT/evidence/T13_2026-12-13/SANDBOX_SCRIPT_VALIDATION.json`에 분리했다.
- `GPT/docs/T13_FS_SEMANTICS_TEST_DESIGN.md`에 16개 시험의 예상, 안전 실패 조건, 중단 조건, 실행 순서, 최대 사용량, 승인 경계를 기록했다. 실제 사용자 PC 쓰기 시험은 ext4 `--plan` → 승인 → ext4 write → 결과 검토 → D: `--plan` → 별도 승인 → D: write 순서다.
- `GPT/docs/T13_SQLITE_BACKUP_RESTORE_PLAN.md`에 SQLite backup API, `integrity_check`/FK/count/chain 검증, restore-to-scratch, manifest, rollback, Google Drive handoff를 계획했다. `GPT/docs/T13_GOOGLE_DRIVE_BACKUP_DESIGN.md`에 고유 backup_id, `rclone copy --immutable`, `sync`/delete 금지, 2세대 보존, 재다운로드 SHA-256 비교, 삭제 위험 통제를 설계했다.
- Manus sandbox의 synthetic SQLite DB로 backup API 조각을 1회 연습했다: `integrity_check=ok`, `foreign_key_check=[]`, `runs/events` count 1/1. 이는 조각의 API 동작 확인일 뿐 실제 운영 DB backup/restore 검증이 아니다.
- Google Drive는 **독립 백업 후보**로 채택됐지만 upload/re-download/SHA-256/SQLite restore가 없으므로 **CANDIDATE_ONLY**다. SQLite backup/restore는 **PLANNED_ONLY**다. 실제 사용자 PC 쓰기 시험, 운영 DB backup/restore, Google Drive upload, 운영 Registry/RUNS_ROOT, 실제 SWIFT 계산, 실제 Supabase 변경, master merge는 수행하지 않았다.
- 증거: `GPT/evidence/T13_2026-12-13/`. 설계: `GPT/docs/T13_FS_SEMANTICS_TEST_DESIGN.md`, `GPT/docs/T13_SQLITE_BACKUP_RESTORE_PLAN.md`, `GPT/docs/T13_GOOGLE_DRIVE_BACKUP_DESIGN.md`.

## E-102 — T13 WSL ext4 기준선 보완 및 파일시스템 시험 안전성 감사 (2026-12-13, Manus)

- 사용자가 실제 WSL ext4에서 읽기 전용으로 확인한 결과를 추가 증거로 반영했다. target `/`, source `/dev/sdd`, FSTYPE `ext4`, options `rw,relatime,discard,errors=remount-ro,data=ordered`, `df` 1007G/6.4G/950G/1%다. 이는 Manus가 사용자 PC에서 실행한 결과가 아니라 사용자 제공 증거다.
- WSL ext4의 950 GiB는 **guest 가상 여유 공간**이고, Windows host의 실제 여유 C: 78,598,094,848 bytes(73.200 GiB), D: 982,221,049,856 bytes(914.765 GiB)와 구분한다. 실제 용량 제한은 Windows host 저장소를 기준으로 판단한다. WSL ext4 FSTYPE와 여유 공간이 기록됐으므로 T13 1단계 판정을 **`READONLY_BASELINE_RECORDED`**로 갱신했다. T13 전체는 계속 **OPEN**이다.
- `T13_STORAGE_BASELINE.json`, evidence README, `T13_STORAGE_READONLY_STAGE1.md`, `T13_T14_OPERATIONAL_CUTOVER_PLAN.md`, `DATA_LIFECYCLE_POLICY.md`, `TICKETS.md`, `PROJECT_STATUS.md`에 WSL ext4 결과와 host/guest 용량 구분을 반영했다. G0는 read-only baseline만 완료되고 write semantics가 남아 있으므로 **PARTIAL**을 유지한다. `Get-PhysicalDisk` 교차 출력, `lsblk`, write semantics, SQLite backup/restore, Google Drive upload/download는 미검증으로 남겼다.
- T8 문서 정합성을 E-100 및 B7.1 최종 증거와 맞췄다. `TICKETS.md`와 `PROJECT_STATUS.md`에 WSL 회귀 **158/158 PASS**, Manus 독립 증거 검증 **45/45 PASS**, 판정 **`WSL_RUNTIME_PROTOTYPE_VALIDATED` / `OPERATIONAL_ADOPTION_DEFERRED`**, T8 **OPEN**을 기록했다. 158/158은 사용자가 WSL에서 실행한 결과 증거의 독립 검증이며 Manus의 WSL 재실행이 아니다.
- `GPT/scripts/t13/t13_fs_semantics.py`의 안전성을 코드 수준에서 보완했다. `--host-free-bytes`를 추가해 Windows host 여유가 `estimated + 64 MiB`보다 작으면 중단하고, `host_free_status`를 plan/result에 기록한다. 출력 경로는 symlink 거부, 부모 canonical resolve, 기존 파일 거부, scratch root 내부 거부, 보호 경로 구성요소 거부를 적용한다.
- root device/inode와 canonical path를 실행 중 재검증한다. scratch 실제 bytes를 계산해 `max_total_bytes`를 넘으면 `ABORTED_CAPACITY`로 중단한다. 출력은 `O_EXCL` 임시 파일 + fsync + symlink/directory 재검사 + `os.replace`로 원자적으로 갱신한다.
- cleanup은 root identity, scratch symlink/canonical path/direct child/uid, marker uid, run_id/owner를 재검증한다. 검증 실패 시 삭제하지 않고 `cleanup.verified=false`와 generic reason만 기록한다. 자동 cleanup은 기본 비활성이며 `--cleanup` 명시 시에만 수행한다.
- `flock`/`lockf` child 시험은 `Popen` + `start_new_session=True` + 15초 timeout으로 변경했다. timeout 시 process group에 `SIGKILL`을 보내고 fallback kill을 수행하며 결과에 `timeout`을 기록한다. hardlink overwrite protection, file fsync, permissions에서 `EPERM/EACCES/ENOSYS/EOPNOTSUPP/ENOTSUP/EXDEV/EINVAL` 등은 실제 실패와 구분해 `UNSUPPORTED`로 기록한다.
- 최신 스크립트로 Manus sandbox ext4에서 깨끗한 full run을 1회 수행했다: **14 PASS + 2 OBSERVED, FAIL 0, ERROR 0**, `status=COMPLETE`, `actual_scratch_bytes=85,988,632`(약 82.0 MiB), `capacity_limit_exceeded=false`, `host_free_status=RECORDED`, `cleanup.performed=true`, `cleanup.verified=true`. OBSERVED는 `replace_existing`(POSIX overwrite)와 `case_sensitivity`(case-sensitive)다.
- Safety guard **9종 PASS**: 기존 output 거부, output inside root 거부, protected output(`SWIFT`) 거부, protected root(`SWIFT/T13_SCRATCH`) 거부, small host free 거부, too-small max-total 거부, symlink root 거부, `--plan` 무파일 생성, cleanup marker tamper 거부. `--plan`은 output file을 만들지 않았고 root의 기존 파일 외 변경이 없었다.
- 현재 스크립트 SHA-256은 **`f3ea43be8fa3f5a8059f06b26663b6df19b7a248dd2cf2626510e408d86aff1e`**다. `SANDBOX_SCRIPT_VALIDATION.json`을 새 run 결과와 위 safety guard로 재생성하고, evidence `SHA256SUMS`를 README, baseline JSON, sandbox validation JSON 기준으로 재계산한다.
- 위 full run과 guard test는 모두 **Manus sandbox ext4**에서 수행했다. 사용자 WSL ext4 또는 D: DrvFs 측정이 아니며, 실제 사용자 PC 쓰기 시험, 실제 SWIFT 계산, 운영 Registry/RUNS_ROOT 생성·전환, WSL VHDX 이동·축소, 실제 Supabase 변경, 실제 Google Drive upload/download, master merge는 수행하지 않았다. T8/T13/T14는 **OPEN**이다.
- 증거: `GPT/evidence/T13_2026-12-13/`. 설계: `GPT/docs/T13_FS_SEMANTICS_TEST_DESIGN.md`. 스크립트: `GPT/scripts/t13/t13_fs_semantics.py`.
