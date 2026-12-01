# 의존성 관리 — WoMa, SEAGen 및 Python 환경

## WoMa의 역할

SWIFT의 Planetary Initial Conditions 문서는 WoMa 및 SEAGen을 행성/프로파일 생성, 해당 프로파일에 맞는 SPH 입자 배치, 충돌체의 초기 위치·속도 설정에 사용하는 도구로 설명한다.

WoMa는 질량, 층 구조, EOS, 열역학 관계 등을 사용해 정수압 평형 행성 프로파일을 계산하고, 해당 프로파일에 맞는 SPH 입자 초기조건을 만든다. WoMa 문서에는 충돌 초기조건을 위한 유틸리티도 설명되어 있다.

## SWIFT fixed-entropy settling과의 차이

WoMa가 정수압 평형의 연속체 프로파일을 계산하는 것과 SWIFT가 이산 SPH 입자 집합을 동역학적으로 정착시키는 것은 별개다.

초기조건에 PartType0/Entropies가 포함되고 EOS가 specific entropy를 지원하면, --enable-planetary-fixed-entropy 옵션은 각 입자의 엔트로피를 유지하도록 매 단계 internal energy를 조정한다. SWIFT 문서는 이를 초기조건이 SPH 밀도 차이에 맞춰 정착할 때 entropy profile을 유지하는 방법으로 설명한다.

파이프라인:
1. WoMa: 행성 프로파일 및 초기조건 구성
2. SEAGen: SPH 입자 배치
3. SWIFT fixed-entropy: 원시지구와 테이아 각각의 settling
4. WoMa/초기조건 조립 스크립트: 충돌 위치·속도 및 결합 HDF5 준비
5. SWIFT impact: fixed-entropy settling 옵션 없이 실제 충돌 계산

## 공식 요구사항 및 현재 릴리스

PyPI의 WoMa 1.5.0은 Python >=3.8을 선언한다. 설명상 요구 패키지는 SEAGen >=1.5, NumPy, Numba >=0.50.1, h5py다. SWIFT planetary 문서는 traditional SPH에 --with-hydro=planetary 및 --with-equation-of-state=planetary를 사용한다고 명시한다. Planetary EOS 계산은 각 SPH 입자의 MaterialID를 요구한다. 실제 프로젝트 스크립트와 현재 환경에서 설치·실행 여부를 확인해야 한다.

## 확인된 공식 패키지 메타데이터 — 2026-12-01

- PyPI 최신 WoMa로 표시된 릴리스: 1.5.0 (2026-03-06)
- Requires-Python: >=3.8
- PyPI 설명에 기재된 요구 패키지: SEAGen >=1.5, NumPy, Numba >=0.50.1, h5py
- Numba 0.68.1 support matrix: Python >=3.10, <3.16; NumPy 1.22–<1.27 또는 2.0–<2.6
- 현재 시스템 Python의 NumPy 2.3.5는 Numba 0.68.1의 명시된 NumPy 범위 안에 있지만, 이 사실만으로 WoMa 전체 환경 호환성이 입증되지는 않는다.

따라서 Python 3.14를 우선 배제하지 않고, 실제 기존 .venv를 찾은 뒤 해당 interpreter에서 패키지 import와 프로젝트 초기조건 생성 스크립트를 검증한다.

## 현재 설치 상태 — 프로젝트 .venv 확인됨 (2026-12-01)

사용자가 저장소의 읽기 전용 진단 스크립트를 실행해 다음 가상환경을 발견했다.

```text
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv
```

해당 가상환경의 interpreter 및 확인된 배포판 버전:

| 패키지 | 버전 |
|---|---:|
| Python | 3.14.4 |
| WoMa (woma) | 1.5.0 |
| SEAGen (seagen) | 1.7 |
| NumPy | 2.5.5 |
| Numba | 0.68.1 |
| h5py | 3.16.0 |
| SciPy | 1.18.1 |
| Matplotlib | 3.11.2 |
| Flask | 3.1.3 |

모듈 탐색 경로는 모두 해당 venv의 `lib/python3.14/site-packages` 아래로 확인됐다. 이는 이 가상환경에 패키지들이 설치되어 있다는 근거다. 다만 진단 도구는 `find_spec` 및 distribution metadata를 사용했으므로, 모든 모듈의 실제 import 성공이나 초기조건 생성 스크립트의 정상 동작까지 입증한 것은 아니다.

이전 /usr/bin/python3 (Python 3.14.4) 검사에서는 woma, seagen, numba, scipy가 없었다. 이는 시스템 Python과 프로젝트 .venv가 별도 환경이기 때문에 서로 모순되지 않는다.

실제 import 검사는 다음 명령으로 수행한다.

```bash
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python /home/soulm/SWIFT/GPT/GPT/scripts/verify_python_stack.py
```

**현재 판단:** WoMa는 프로젝트 .venv에 설치되어 있다. 재설치하지 않는다. 다음 작업은 실제 import와 WoMa/SEAGen 초기조건 생성 코드의 실행 검증이다.

## 검증해야 할 항목

- [ ] 실제 .venv 디렉터리 경로와 pyvenv.cfg 확인
- [ ] 그 venv의 Python 버전 및 실행 파일 경로 확인
- [ ] venv Python에서 import woma와 버전 확인
- [ ] SEAGen, NumPy, Numba, h5py의 venv 내 버전 확인
- [ ] 초기조건 생성 스크립트가 그 venv에서 import/실행되는지 확인
- [ ] WoMa EOS 테이블 및 SWIFT EOS 테이블 호환성 확인
- [ ] 생성 HDF5의 MaterialIDs, Entropies, 질량, 위치, 속도 검증
- [ ] 원시지구와 테이아 각각의 생성 파라미터와 provenance 기록

## 설치 정책

현재 .venv의 위치와 상태를 먼저 찾아 기존 환경을 재사용할지 결정한다. 시스템 Python에 무작정 pip 설치하지 않는다. 기존 venv를 덮어쓰거나 삭제하지 않는다. 패키지 설치가 필요하면 프로젝트 전용 새 venv를 별도 경로로 만들고, WoMa/SEAGen 및 SWIFT 예제의 실제 스크립트로 기능 검증한다.

## 공식 참고

- SWIFT Initial Conditions: https://swift.strw.leidenuniv.nl/docs/Planetary/initial_conditions.html
- SWIFT Planetary Simulations: https://swift.strw.leidenuniv.nl/docs/Planetary/index.html
- SWIFT Planetary Equations of State: https://swift.strw.leidenuniv.nl/docs/Planetary/equations_of_state.html
- WoMa PyPI: https://pypi.org/project/woma/
- WoMa source/tutorial: https://github.com/srbonilla/WoMa
- SEAGen: https://github.com/jkeger/seagen


## 패키지 버전 참고 — 2026-12-01 기준 확인

- PyPI 최신 WoMa 릴리스로 표시된 버전: 1.5.0 (2026-03-06)
- WoMa 메타데이터: Python >=3.8
- WoMa 설명에 기재된 요구 패키지: SEAGen >=1.5, NumPy, Numba >=0.50.1, h5py
- Numba 공식 지원표의 0.68.1은 Python >=3.10, <3.16 및 NumPy 1.22–<1.27 또는 2.0–<2.6 범위를 명시한다. 따라서 Python 3.14 자체는 최신 Numba에서 지원 범위에 있지만, WoMa/SEAGen/프로젝트 스크립트 전체 조합은 실제 venv에서 확인해야 한다.

참고:
- https://pypi.org/project/woma/
- https://numba.readthedocs.io/en/stable/user/installing.html
