# 원시지구–테이아 거대 충돌: 표준 작업 흐름

## 연구 목표

SWIFT의 중력 + SPH 행성 시뮬레이션으로 원시지구(proto-Earth)와 테이아(Theia)의 거대 충돌을 계산하고, HDF5 스냅샷을 3D로 재생해 MP4를 제작한다.

현재 실험의 기준 조건:
- 원시지구: 0.887 M⊕
- 테이아: 0.133 M⊕
- 충돌각: 45°
- 상대속도: 상호 탈출 속도
- 시작 시점: 최초 접촉 약 1시간 전
- 명목 해상도: n50
- 결합 HDF5 Header의 실제 입자 수: 118,466 (파일 구조 검사는 성공했지만 천체별 물리량은 미검증)

## 서로 혼동하면 안 되는 세 가지 단계

### A. WoMa / SEAGen — 정수압 행성 모델 및 입자 초기조건 생성

WoMa는 질량, 조성, 층 구조, EOS, 열역학 관계 등을 바탕으로 행성 내부의 정수압 평형 프로파일을 계산한다. SEAGen은 해당 프로파일에 맞는 SPH 입자 배치를 만든다. WoMa에는 충돌 초기조건 설정을 위한 위치·속도 유틸리티도 포함된다.

이 단계가 만드는 것은 이상적인 연속체 행성 프로파일과 그에 대응하는 입자 초기 배치다. 이것만으로 이산 SPH 입자 집합이 SWIFT에서 완전히 정착되었다고 판단하지 않는다.

### B. SWIFT fixed-entropy settling — 입자 집합의 동역학적 정착

각 천체를 개별적으로 SWIFT에서 중력 + SPH로 진화시켜, 입자 배치로 인한 미세한 불균형을 정착시킨다. 초기조건에 PartType0/Entropies가 포함되고 EOS가 specific entropy를 지원하는 경우, --enable-planetary-fixed-entropy 옵션은 각 입자의 엔트로피를 유지하도록 internal energy를 조정한다.

정착 작업은 원시지구와 테이아 각각에 대해 따로 수행한다. 두 천체의 정착 완료는 로그와 최종 스냅샷으로 확인한다.

### C. SWIFT impact — 실제 원시지구–테이아 충돌

정착된 두 천체를 충돌 기하에 맞게 배치하고 상대 위치·속도를 설정해 하나의 충돌 초기조건 HDF5로 결합한다. 그 파일의 천체별 질량, 질량중심, 상대속도, 충돌각, MaterialID, EOS 연결을 검증한다.

이후 fixed-entropy 정착용 빌드가 아닌 충돌용 SWIFT 빌드로 실제 충돌을 계산한다. 이 단계에서 충격파, 물질 혼합, 파편 및 잔해 분포가 진화한다.

## 티켓 순서

1. T1 — Python/WSL/SWIFT 환경 기준선: 올바른 .venv와 인터프리터, WoMa/SEAGen/Numba/h5py 등 패키지, SWIFT 빌드 옵션, EOS 경로를 식별한다.
2. T9 — WoMa/SEAGen 초기 행성 모델: 원시지구와 테이아의 EOS·층 조성·질량·회전/열역학 가정으로 정수압 프로파일과 SPH 입자 초기조건을 생성하거나 기존 산출물의 provenance를 검증한다.
3. T10 — 두 천체의 SWIFT settling: fixed-entropy 빌드로 원시지구와 테이아를 개별 정착시키고 최종 상태를 검증한다. 과거 완료 보고는 보존하되 파일/로그가 확인되기 전에는 재실행하지 않는다.
4. T2 — 결합 충돌 초기조건 검증: 정착된 원시지구와 테이아를 결합한 파일의 질량, 위치, 속도, 각도, 재료 ID를 검증한다.
5. T3 — 충돌 YAML/EOS/바이너리 검증: 모든 파일 경로, 물리 파라미터, 출력 설정 및 planetary hydro/EOS 구성을 확인한다.
6. T4 — 실제 거대 충돌 계산: 새로운 RUN_ID 및 출력 폴더에서 collision SWIFT를 실행해 HDF5 스냅샷을 만든다.
7. T5 — Flask 서버 기동: 뷰어 백엔드가 HTTP 응답을 주도록 고친다.
8. T6 — 3D 입자 재생: 실제 스냅샷을 Three.js에서 로드하고 시간에 따라 재생한다.
9. T7 — MP4 출력: 검증된 3D 재생에서 MP4를 만든다.
10. T8 — 재현성 및 백업: 모든 단계의 실행 ID, 입력 해시, 로그, 출력 경로, 결과 해시를 기록한다.

## Python 환경 확인

기존 프로젝트 venv:
`/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv`

2026-12-01 진단에서 WoMa 1.5.0, SEAGen 1.7, NumPy 2.5.5, Numba 0.68.1, h5py 3.16.0, SciPy 1.18.1, Matplotlib 3.11.2, Flask 3.1.3이 해당 venv에서 발견되었다. 진단은 모듈 경로와 package metadata를 확인한 것이므로, 실제 import 테스트는 다음과 같이 수행한다.

```bash
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python /home/soulm/SWIFT/GPT/scripts/verify_python_stack.py
```

venv의 Python을 절대경로로 직접 호출하므로 `source bin/activate`는 필요하지 않다. 기존 venv를 재설치하거나 덮어쓰지 않는다.

## 파일 및 환경 보호 규칙

- 기존 /home/soulm/SWIFT 및 /home/soulm/SWIFT-settling-build를 삭제·덮어쓰지 않는다.
- 기존 사용자 수정 파일, 백업 스크립트, universe_simulator/를 보존한다.
- 기존 HDF5를 덮어쓰지 않는다. 검증이나 재생성은 별도 출력 위치에서 한다.
- .venv는 Python 가상환경이다. 시스템 Python 검사 결과를 .venv의 패키지 상태로 일반화하지 않는다.
- 장시간 계산 전에 입력 파일, YAML, EOS, 바이너리, 출력 폴더를 검사한다.
- 각 단계는 완료 로그와 산출물로 확인된 경우에만 완료 표시한다.

## 공식 참고

- SWIFT Planetary Initial Conditions: https://swift.strw.leidenuniv.nl/docs/Planetary/initial_conditions.html
- SWIFT Planetary Simulations: https://swift.strw.leidenuniv.nl/docs/Planetary/index.html
- SWIFT Planetary Equations of State: https://swift.strw.leidenuniv.nl/docs/Planetary/equations_of_state.html
- WoMa package: https://pypi.org/project/woma/
- WoMa source/tutorial: https://github.com/srbonilla/WoMa
- SEAGen source: https://github.com/jkeger/seagen


## 현재 가상환경 진단 명령

저장소에 추가된 읽기 전용 스크립트:
`GPT/scripts/diagnose_python_envs.sh`

Ubuntu Bash에서 /home/soulm/SWIFT로 이동한 후 실행한다.

```bash
bash GPT/scripts/diagnose_python_envs.sh
```

시스템 Python이 아닌 검색된 각 venv 인터프리터를 직접 호출하므로, .venv 상태를 별도로 확인할 수 있다.


## 경로 기준 문서

실행 전 파일 경로·CWD·YAML 상대경로·EOS·HDF5·snapshot 출력 경로를 확인하는 규칙은 [PATH_POLICY.md](PATH_POLICY.md)를 단일 기준으로 사용한다. 기존 경로를 임의로 바꾸거나 서로 다른 run의 데이터를 섞지 않는다.

## T11 연계 — 이식성과 PC별 환경 분리 (2026-12-01)

T11(Issue #11)은 T8과 함께 전 단계에 적용한다. 원칙은 다음과 같다.
- **PC별 환경 분리:** 현재 실행 환경(아이 PC, WSL soulm@minhoo)과 부모 PC는 별도 환경으로 기록한다. 부모 PC 실제 설치·재현 시험은 기존 프로젝트 완성 후 별도 승인 전까지 보류한다.
- **경로 명시:** 스크립트와 문서의 경로는 어느 PC 기준인지 밝힌다. 이식성 작업은 절대경로를 상대화하는 리팩터링이 아니라, 경로를 변수로 모으고 PC별 값을 한곳에서 교체할 수 있게 문서화하는 방향으로 진행한다.
- **기존 환경 보존:** 대규모 리팩터링, 기존 실행 환경을 훼손하는 변경은 금지한다. 검증된 산출물과 해시는 그대로 유지한다.
- **중복 금지:** T11 관련 별도 티켓을 새로 만들지 않고 GPT/TICKETS.md 색인과 본 문서들로 관리한다.

- **T11 사례(2026-12-01, 좌표계):** IC 뷰어가 입자 좌표를 원점 기준으로 가정했으나 WoMa는 박스 중심(+boxsize/2)으로 저장한다. HDF5 좌표 범위를 먼저 확인하고, 중심·반경을 데이터에서 계산해 카메라와 클리핑을 맞춰야 한다. UI가 보인다고 렌더링이 정상은 아니다.
- **T11 사례(2026-12-01):** 뷰어 패치가 `if __name__ == "__main__":`라는 특정 공백·따옴표 형태를 가정해, 실제 파일의 `if __name__=='__main__':`를 놓쳤다. 환경별 코드 형식 차이를 문자열 비교로 가정하지 말고 정규식으로 탐지해야 한다는 사례다.
