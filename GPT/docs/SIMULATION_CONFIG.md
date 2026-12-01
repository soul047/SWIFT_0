# 원시지구–테이아 거대 충돌 물리 설정

## 연구 시나리오
본 프로젝트의 목표는 일반적인 두 행성 충돌이 아니라 원시지구(proto-Earth)와 테이아(Theia)의 거대 충돌을 SPH로 계산하는 것이다.

| 천체 | 역할 | 목표 질량 |
|---|---|---:|
| 원시지구 | 표적 | 0.887 M⊕ |
| 테이아 | 충돌체 | 0.133 M⊕ |

- 충돌각: 45°
- 상대 속도: 상호 탈출 속도
- 시작 시점: 최초 접촉 약 1시간 전
- 명목 해상도: n50
- 현재 결합 파일 Header 입자 수: 118,466 (천체별 실제 질량 검증 미완료)

## 생성 및 정착 단계

1. WoMa에서 원시지구와 테이아의 물질 층, EOS, 온도-밀도/엔트로피 관계를 지정하고 정수압 평형 프로파일을 계산한다.
2. WoMa/SEAGen에서 SPH 입자를 프로파일에 맞게 배치한다.
3. 각 천체를 SWIFT fixed-entropy settling 빌드에서 개별적으로 진화시킨다.
4. 정착된 두 천체를 충돌 기하에 맞게 배치하고 HDF5로 결합한다.
5. 결합 파일에서 천체별 질량, 위치, 속도, 각도, MaterialID, Entropies/EOS 연결을 검증한다.
6. 검증을 마친 뒤 충돌용 SWIFT 빌드로 실제 충돌을 계산한다.

WoMa의 정수압 프로파일이 계산되었다는 것과 이산 입자들이 SWIFT에서 동역학적으로 정착했다는 것은 다른 조건이다.

## HDF5에서 확인된 정보

파일: demo_impact_n50.hdf5
- 크기: 약 7.7 MB
- 최상위 그룹: Header, PartType0, RuntimePars, Units
- Header NumPart_ThisFile: 118,466
- Header Time: 0
- Flag_Entropy_ICs: 0

HDF5 구조를 열 수 있다는 것은 확인했으나, 아래 검증은 여전히 필요하다.
- 천체별 particle set 구분
- 천체별 질량 합계
- 질량중심과 속도
- 상호 탈출 속도와 초기 상대속도
- 충돌 파라미터와 실제 충돌각
- MaterialIDs와 EOS 매핑
- Entropies의 존재 및 의미
- 내부 에너지와 밀도 분포

## SWIFT 빌드 설정

SWIFT 공식 planetary 문서는 traditional SPH에 --with-hydro=planetary와 --with-equation-of-state=planetary를 사용한다고 안내한다. Planetary EOS 계산은 각 SPH 입자의 MaterialID를 필요로 한다. 실제 빌드 설정과 파일 항목은 T1/T2/T3에서 확인한다.

- settling 바이너리: fixed-entropy 활성화
- impact 바이너리: fixed-entropy 비활성화

## 해상도 주의
n50은 데모 수준이다. 수렴성 테스트 없이는 고해상도·수렴된 과학 결과로 표현하지 않는다.

## 참고
- SWIFT Initial Conditions: https://swift.strw.leidenuniv.nl/docs/Planetary/initial_conditions.html
- SWIFT Planetary Equations of State: https://swift.strw.leidenuniv.nl/docs/Planetary/equations_of_state.html
- WoMa: https://pypi.org/project/woma/
