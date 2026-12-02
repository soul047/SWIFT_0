# T4 사전검증 — T10 정착 산출물 기반 (2026-12-02, Manus)

## 1. 목적과 범위
T10에서 생성·정착한 원시지구(target)와 테이아(impactor)를 실제 충돌 입력으로 결합할 수 있는지 사전검증한다. 이번 단계는 **읽기 전용**이며 실제 SWIFT 충돌, settling 재실행, HDF5·YAML 생성/수정은 하지 않는다.

## 2. 입력 경로
| 항목 | 경로 |
|---|---|
| Impact 소스·바이너리 | `/home/soulm/SWIFT`, `/home/soulm/SWIFT/swift` |
| T10 target settling | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_target` |
| T10 impactor settling | `/home/soulm/SWIFT-settling-build/examples/Planetary/settling_run_20261201a_impactor` |
| 기존 Impact 템플릿 | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun2` |
| EOS | `/home/soulm/SWIFT/examples/Planetary/EoSTables` |
| T4 제안 RUN_DIR | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun3` (미생성) |

## 3. 검증 항목
1. 두 settling 디렉터리의 전체 스냅샷을 나열하고 `Header/Time`이 최대인 파일을 최종 산출물로 확정한다.
2. HDF5 그룹(Header, Units, PartType0), 필수 데이터셋, 형상·자료형, NaN/Inf, 입자 수, 질량, MaterialID, ParticleID 중복을 검사한다.
3. target/impactor/공식 demo의 단위·BoxSize·데이터셋 이름을 비교한다.
4. `SmoothingLengths`→`SmoothingLength`, `InternalEnergies`→`InternalEnergy` 같은 입력명 변환 필요 여부를 WARN으로 분리한다.
5. 두 본체의 COM 위치·속도, 내부 속도 분산, 스핀, R50/R90/R99/Rmax를 계산한다.
6. T4 티켓의 명목값(B=45°, v_c=1 v_esc, t=3600 s, R99)을 **미확정 가정**으로 표시하고 WoMa `impact_pos_vel_b_v_c_t`로 배치를 계산한다.
7. 결합 후 총 COM·총 운동량·상대속도·충돌변수·충돌각·최초 접촉 시간·초기 중첩·에너지 규모를 검증한다.
8. EOS 두 파일의 SHA-256·version_date·SESAME 토큰 구조, YAML EOS 키, MaterialID 400/402 대응, 바이너리 빌드 플래그를 검사한다.
9. 새 RUN_DIR이 아직 없고 부모가 쓰기 가능한지 확인한다. 기존 DemoImpactRun2·T10 디렉터리는 보존 대상으로 확인한다.
10. 스크립트 시작·종료 시 T10 원본 SHA-256을 비교해 읽기 전용임을 증명한다.

## 4. 판정 규칙
| 조건 | 판정 | 종료 코드 |
|---|---|---:|
| FAIL 0, WARN 0 | PASS | 0 |
| FAIL 0, WARN > 0 | CONDITIONAL PASS | 2 |
| FAIL > 0 | FAIL | 1 |

WARN은 자동 실패가 아니라 **사용자 승인 또는 데이터 변환이 필요한 항목**이다. ParticleID 교집합, 입력명 변환, 미확정 충돌 조건, T4 YAML 미작성이 여기에 해당한다.

## 5. 가짜 데이터 회귀 테스트
정상 fake 트리는 target 100입자(0.887 M⊕), impactor 50입자(0.133 M⊕), 공식 demo 150입자, 동일 cgs 단위·BoxSize 637.1로 구성했다. fake WoMa 모듈로 포물선 배치를 반환하게 했다.

| # | 테스트 | 기대 | 결과 |
|---:|---|---|---|
| 1 | 정상 T10 데이터 | FAIL 0, CONDITIONAL | exit 2, PASS=28 FAIL=0 WARN=8 |
| 2 | Target HDF5/디렉터리 누락 | FAIL | exit 1 |
| 3 | Impactor HDF5/디렉터리 누락 | FAIL | exit 1 |
| 4 | 필수 데이터셋(Coordinates) 누락 | FAIL | exit 1 |
| 5 | 잘못된 MaterialID(999) | FAIL | exit 1 |
| 6 | ParticleID 중복(본체 내부) | FAIL | exit 1 |
| 7 | EOS 파일 누락 | FAIL | exit 1 |
| 8 | 잘못된 YAML 입력 경로 | FAIL | exit 1 |
| 9 | target/impactor 단위 불일치 | FAIL | exit 1 |

정상 fake의 WARN 8건은 ①두 본체의 복수형 입력명 변환 4건 ②본체 간 ParticleID 교집합 ③미확정 배치 가정 ④공식 demo YAML 입력 ⑤T4 YAML 미작성이다. 실제 WSL 결과는 이 문서와 E-046에 별도로 기록한다.

## 6. 실제 WSL에서 확인할 핵심
- T10 최종 스냅샷의 실제 필드명이 복수형인지, 단수형 입력 필드가 함께 있는지.
- target/impactor의 실제 단위·BoxSize·ParticleID 범위가 서로 같은지.
- T10 최종 산출물의 COM·잔류 운동량·R99가 결합 배치에 충분한지.
- WoMa가 실제 R99·질량으로 계산한 접촉 시간이 3600 s 가정과 얼마나 차이 나는지.
- `DemoImpactRun3`가 이미 존재하는지.

## 7. 미확정·위험
| 항목 | 상태 |
|---|---|
| 충돌각 45°, 상대속도 1 v_esc, 접촉 1시간 전 | T4 티켓 명목값. 사용자 승인 전 공식 조건 아님 |
| 접촉 반경 정의 | R99 사용. R50/R90/Rmax 민감도는 INFO로 병기 |
| 입력명 변환 | T10 SWIFT 출력이 복수형이면 결합 전 단수형으로 변환해야 함 |
| ParticleID | 두 본체가 각자 1번부터 시작하면 재부여 필요 |
| T4 YAML | 아직 미작성. 템플릿은 공식 demo 입력을 가리키므로 그대로 사용 금지 |
| 기존 snapshots | DemoImpactRun2 보존. T4는 새 RUN_DIR 사용 |
