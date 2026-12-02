# T6 준비 계획 — T4-2 충돌 스냅샷 재생

작성: Manus, 2026-12-03 00:45 KST
상태: 준비 단계. 서버 데이터 디렉터리 전환·재기동은 별도 승인 전까지 하지 않는다.
관련 티켓: `GPT/tickets/T6.md`

## 1. 목표

T4-2(`DemoImpactRun4`)의 충돌 스냅샷 25개를 기존 universe_simulator가 읽어 3D로 표시하고, 2개 이상의 프레임을 재생·일시정지·이동해 시간에 따른 충돌 진화를 확인한다. HDF5는 읽기 전용으로만 연다.

## 2. 데이터

- 경로: `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots/`
- 패턴: `t4_impact_r99_box4_*.hdf5`
- 25개, 3,600초 간격, t=0–86,400초
- 초기 118,327개, 경계 제거로 최종 117,418개
- T4-2는 **CONDITIONAL PASS**다. Scientific 비결합 89.051% < 90%, 90% 기준은 완화하지 않았다.

## 3. 현재 상태

- T5 완료: `127.0.0.1:8765` LISTEN, `/ic` 3D 렌더 PASS, HDF5 쓰기 없음.
- 현재 서버의 `/api/snapshots`가 어떤 디렉터리를 보는지는 아직 확인하지 않았다.
- `app.py`의 데이터 디렉터리 설정 방식(`SWIFT_SNAPSHOT_DIR` 환경변수인지, 하드코딩인지)도 아직 확인하지 않았다.
- 서버 재기동은 데이터 디렉터리를 바꿀 때만 필요하며, 별도 승인 후 수행한다.

## 4. 범위와 제약

- HDF5는 읽기 전용. T4-1·T4-2·T10 원본을 수정하지 않는다.
- SWIFT 충돌·정착 계산을 새로 실행하지 않는다.
- `app.py`를 수정해야 하면 백업 후 최소 패치하고, 사용자 승인을 받는다. 우선 환경변수로 해결할 수 있는지 확인한다.
- T4의 CONDITIONAL PASS 상태를 승계한다. T6 화면이나 리포트를 "완전한 과학적 검증"으로 표현하지 않는다.
- 서버 로그는 `/tmp/swift-viewer-8765.log`에 남기고 삭제하지 않는다.

## 5. 단계

### Step 1. 읽기 전용 인벤토리

- T4-2 스냅샷 25개의 파일명·크기·개수 확인
- `app.py`의 `SWIFT_SNAPSHOT_DIR`/`DATA_DIR`/`snapshots` 설정 확인
- 현재 `/api/snapshots` 응답 확인 (서버가 어떤 데이터를 보는지)
- HDF5 mtime·SHA-256 기준선 확인

### Step 2. 데이터 디렉터리 전환

- `SWIFT_SNAPSHOT_DIR` 환경변수가 있으면 그 값만 T4-2 스냅샷 경로로 지정
- 하드코딩이면 `app.py` 최소 패치 여부를 사용자에게 승인 요청
- 서버 재기동은 승인 후에만 수행. 기존 프로세스 종료·재기동 명령을 기록

### Step 3. API 검증

- `/api/snapshots`가 T4-2 파일 25개를 시간 순으로 반환하는지
- `/api/snapshot/0`, `/api/snapshot/12`, `/api/snapshot/24`의 입자 수·좌표·유한값
- 초기 118,327개, 최종 117,418개와 일치하는지
- 서버 로그에 500/404가 없는지

### Step 4. 브라우저 재생 검증

- 충돌 뷰어에서 T4-2 스냅샷 로드
- 재생·일시정지·프레임 이동
- 0→12→24 프레임에서 점 구름 변화 확인
- 시간 표시, 입자 수, 축·카메라 동작 확인
- 스크린샷 또는 화면 설명 기록

### Step 5. 증거 기록

- 스크린샷, HTTP 응답, 서버 로그
- HDF5 mtime·SHA-256 전후 동일
- T6 티켓·`EXECUTION_LOG.md` 갱신

## 6. 합격 기준

| 항목 | 기준 |
|---|---|
| 스냅샷 목록 | T4-2 25개, 시간 순 |
| API | `/api/snapshots` + 0/12/24 모두 HTTP 200 |
| 입자 수 | 초기 118,327 / 최종 117,418 |
| 3D 렌더 | 점 구름 표시, 검은 화면 아님 |
| 재생 | 2개 이상 프레임 전환·재생·일시정지 |
| 원본 보존 | HDF5 mtime·SHA-256 불변 |
| 물리 계산 | 새 SWIFT 계산 없음 |

## 7. 다음 행동

첫 단계는 읽기 전용 인벤토리다. 서버를 재기동하거나 `app.py`를 수정하지 않는다.

```bash
SNAP=/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots
echo "===== T4-2 SNAPSHOTS ====="
ls -1 "$SNAP"/t4_impact_r99_box4_*.hdf5 | wc -l
ls -1 "$SNAP"/t4_impact_r99_box4_*.hdf5 | head -3
ls -1 "$SNAP"/t4_impact_r99_box4_*.hdf5 | tail -3
du -sh "$SNAP"
echo "===== APP CONFIG ====="
grep -n "SWIFT_SNAPSHOT_DIR\|SNAPSHOT_DIR\|DATA_DIR\|snapshots" /home/soulm/SWIFT/universe_simulator/app.py | head -40
echo "===== CURRENT API ====="
curl -s http://127.0.0.1:8765/api/snapshots
```

성공하면 스냅샷 25개, 파일명 3개, 마지막 3개, 디렉터리 크기, `app.py` 설정 줄, 현재 API JSON이 출력된다. 이 결과를 받은 뒤 Step 2로 넘어간다.
