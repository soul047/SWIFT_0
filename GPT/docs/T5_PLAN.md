# T5 준비 계획 — Flask/IC 뷰어 검증

작성: Manus, 2026-12-03 00:30 KST
상태: 준비 단계. 실제 서버 기동·브라우저 검증은 별도 실행 단계에서 수행한다.
관련 티켓: `GPT/tickets/T5.md`

## 1. 목표

기존 Flask + Three.js 뷰어가 WSL에서 정상 기동하고, T9/T10 초기조건(원시지구·테이아)을 3D로 표시하며, T4-2 충돌 스냅샷을 읽기 전용으로 재생할 수 있는지 검증한다. T5의 원래 목표는 서버 기동 오류 해결이고, IC 뷰어 확장(E-038/E-039)은 그 위에 얹힌 추가 범위다.

## 2. 현재 상태

- Flask 로컬 기동과 HTTP 검사는 과거에 성공했다. PID 54501, `127.0.0.1:8765` LISTEN, 네 라우트 HTTP 200 기록이 있다.
- `/ic` IC 뷰어 확장과 렌더 수정(E-038/E-039)은 스크립트 배포까지 완료됐다. WSL 실제 브라우저에서 3D 화면이 검은색 없이 표시되는지는 아직 미검증이다.
- T5는 아직 완료가 아니다. 서버 기동 성공과 3D 렌더 검증을 분리해 기록한다.
- T4-2가 v1.0 기준 충돌 결과로 채택됐다. T5의 뷰어·분석 결과도 T4의 조건부 과학 상태를 승계한다.

## 3. T4 조건부 상태 승계

T5 이후의 모든 화면·리포트·분석에는 다음을 명시한다.

- T4 전체는 **CONDITIONAL PASS**다. T4-2 Scientific은 89.051% < 90%로 엄격 기준 CONDITIONAL이며, 90% 기준은 완화하지 않았다.
- 결합/비결합 판정은 최종 COM과 점질량 탈출속도를 쓰는 근사다. T5 화면에 표시되는 질량·에너지 수치도 이 한계를 벗어나지 않는다.
- "완전한 과학적 검증" 또는 "일반적인 행성 충돌 검증 완료"로 표현하지 않는다.

## 4. 범위와 제약

- HDF5는 읽기 전용으로만 연다. T4-1·T4-2·T10 원본을 수정하지 않는다.
- SWIFT 충돌·정착 계산을 새로 실행하지 않는다.
- T4 YAML·결합 HDF5·Restart를 수정하거나 재생성하지 않는다.
- 서버 로그는 `/tmp/swift-viewer-8765.log`에 남기고 삭제하지 않는다.
- 토큰·인증 정보를 화면이나 로그에 출력하지 않는다.
- 한 번에 한 단계만 실행하고, 각 단계의 PASS/FAIL을 기록한 뒤 다음 단계로 넘어간다.

## 5. 단계

### Step 1. 읽기 전용 사전검증

- venv Python에서 Flask와 `app` 모듈 import
- `app.py`의 `if __name__` 가드와 라우트 목록 확인
- T10 target/impactor HDF5 경로 존재 확인
- 8765 포트 LISTEN 여부 확인 (서버가 이미 실행 중이면 재기동하지 않음)
- HDF5 SHA-256은 읽기만 하고 기록

### Step 2. 서버 기동 및 HTTP 검사

- 서버가 없을 때만 venv Python으로 `app.py` 기동
- `curl`로 다음 라우트 확인: `/`, `/health`, `/ic`, `/api/ic/list`, `/api/ic/particles/target`, `/api/ic/particles/impactor`
- PID·포트·로그 경로 기록

### Step 3. 브라우저 3D 렌더 검증

- `/ic`에서 target/impactor/both 전환
- 점 구름이 보이고 검은 화면이 아닌지 확인
- 확대·회전·단면 슬라이더 동작 확인
- T4-2 스냅샷 재생 화면은 T6 범위로 넘기고, T5에서는 IC 뷰어까지만 확인

### Step 4. 증거 기록 및 티켓 갱신

- 스크린샷 또는 브라우저 콘솔 결과
- HTTP 응답 코드, PID, 포트, 로그
- HDF5 SHA-256 전후 동일
- T5 티켓과 `EXECUTION_LOG.md`에 결과 기록

## 6. 합격 기준

| 항목 | 기준 |
|---|---|
| Flask import | PASS |
| 서버 기동 | `127.0.0.1:8765` LISTEN |
| HTTP 라우트 | 6개 모두 HTTP 200 |
| IC 데이터 | target/impactor 입자 수·질량 표시 |
| 3D 렌더 | 점 구름 표시, 검은 화면 아님 |
| 원본 보존 | HDF5 SHA-256 전후 동일 |
| 물리 계산 | 새 SWIFT 계산 없음 |

## 7. 다음 행동

첫 단계는 읽기 전용 사전검증이다. 다음 명령은 서버를 기동하지 않고 import와 라우트만 확인한다.

```bash
cd /home/soulm/SWIFT/universe_simulator && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python -c "import flask, app; print('IMPORT OK'); print(sorted(r.rule for r in app.app.url_map.iter_rules()))" && \
(ss -ltn 'sport = :8765' || true)
```

성공하면 `IMPORT OK`와 라우트 목록, 8765 포트 상태가 출력된다. 이 결과를 받은 뒤 Step 2로 넘어간다.
