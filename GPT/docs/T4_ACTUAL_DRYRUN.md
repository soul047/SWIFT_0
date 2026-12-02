# T4 실제 T10 데이터 DRY-RUN 절차

- 작성: Manus (2026-12-02)
- 상태: **WSL 실행 대기** — 검증 래퍼는 작성·가짜 데이터 시험 완료. 실제 T10 데이터 결과는 아직 없다.
- 원칙: 읽기 전용 검사 + DRY-RUN만. `--write` 금지, 실제 결합 HDF5 생성 금지, SWIFT 실행 금지.

## 1. 고정 산출물

| 항목 | 값 |
|---|---|
| 저장소 | `soul047/SWIFT_0` |
| 변환 스크립트 커밋 | `884bd4c9bb30b7680cfd198e77875780a783a788` |
| 변환 스크립트 SHA-256 | `98786ff501359674bf8213f49e47540d7504e129e860d0ef8bd8def53cf540db` |
| DRY-RUN 래퍼 | `GPT/scripts/t4_actual_dryrun.py` |
| DRY-RUN 래퍼 SHA-256 | `b10b248c969ae1a7e464763b9ede4d9fdf9403ae2cb3d4714c5e034d35b6ab2c` |

## 2. WSL 실행 명령

아래 명령은 `/tmp`에만 스크립트·로그·JSON을 만들며, T10 원본과 Git 작업 트리는 수정하지 않는다.

```bash
cd /tmp && \
curl -fsSL -o t4_build_combined_ic.py https://raw.githubusercontent.com/soul047/SWIFT_0/884bd4c9bb30b7680cfd198e77875780a783a788/GPT/scripts/t4_build_combined_ic.py && \
echo "98786ff501359674bf8213f49e47540d7504e129e860d0ef8bd8def53cf540db  t4_build_combined_ic.py" | sha256sum -c - && \
curl -fsSL -o t4_actual_dryrun.py https://raw.githubusercontent.com/soul047/SWIFT_0/252a7ded1b5cc769db3f850e15e02ed28d8e05ad/GPT/scripts/t4_actual_dryrun.py && \
echo "b10b248c969ae1a7e464763b9ede4d9fdf9403ae2cb3d4714c5e034d35b6ab2c  t4_actual_dryrun.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python /tmp/t4_actual_dryrun.py
```

`252a7ded1b5cc769db3f850e15e02ed28d8e05ad`는 래퍼를 포함한 고정 커밋이다. 이후 문서 갱신은 별도 커밋으로 한다.

## 3. 래퍼가 수행하는 검사

| 단계 | 내용 |
|---|---|
| 사전 확인 | 변환 스크립트 SHA, 입력 존재·SHA-256, `Header/Time` 최종 스냅샷 여부 |
| DRY-RUN | `--target`, `--impactor`, `--output /tmp/T4_COMBINED_DRYRUN.hdf5`, `--json-report /tmp/t4_dryrun.json`; `--write` 없음 |
| 무출력 확인 | 실행 전·후 `/tmp/T4_COMBINED_DRYRUN.hdf5` 부재 |
| 입자·ID | target/impactor N, 최대 ID, 재부여 범위, 교집합, MaterialID별 개수 |
| 물리량 | 질량·질량비, COM, COM 속도, 내부 속도 RMS, R50/R90/R99/Rmax |
| 기하 | 초기 분리, 충돌변수·각, 접촉속도, 탈출속도, 접촉 시간, 근점, 중심 중첩, 최소 입자 간격 |
| 구조 | 필수·추가 데이터셋, 필드명, Units, Header, BoxSize, 좌표 범위, 예상 파일 크기 |
| 에너지 | 내부 KE, 궤도 KE, 상호 중력 PE, 결합 전후 운동량 |
| 보존 | 입력 SHA-256 사전·사후 동일, 원본 미수정 |

## 4. 출력 파일

| 파일 | 내용 |
|---|---|
| `/tmp/t4_dryrun.json` | 변환 스크립트의 DRY-RUN 보고서 |
| `/tmp/t4_actual_dryrun_report.json` | 래퍼의 독립 감사 보고서 |
| `/tmp/t4_actual_dryrun_<stamp>.log` | 전체 로그 |

## 5. 판정 규칙

- **PASS**: 구조·ID·단위·Header·BoxSize·원본 불변·무출력 조건 충족.
- **FAIL**: 필수 필드/ID/단위/Header 불일치, 출력 생성, 원본 변경, 접촉 불가능한 기하.
- **WARN**: 미승인 물리조건, SciPy 부재로 접촉 시간 미계산, 요청 시간과 5% 이상 차이 등.

래퍼 종료 코드는 FAIL이 있으면 2, 없으면 0이다. WARN은 종료 코드 0을 유지한다.

## 6. 가짜 데이터 시험

- target 6입자, impactor 4입자, ID 교집합 4개.
- 결과: **PASS=31, FAIL=0, WARN=3**, exit 0.
- 출력 HDF5 미생성 확인.
- WARN 3건: SciPy 부재로 접촉 시간 미계산, 미승인 물리조건, 기타 설계 가정.
- 실제 T10 HDF5에는 아직 실행하지 않았다.

## 7. 제한

- Manus 클라우드는 사용자 WSL 파일에 접근할 수 없다. 실제 DRY-RUN은 WSL에서 실행해야 한다.
- 이 문서와 래퍼는 실제 결합 HDF5 생성이나 SWIFT 실행을 승인하지 않는다.
- 실제 결과가 나오면 JSON·로그를 검토한 뒤에만 다음 단계(결합 파일 생성) 승인을 논의한다.
