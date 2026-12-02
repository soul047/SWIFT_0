# T7 준비 계획 — T4-2 충돌 MP4 제작

작성: Manus, 2026-12-03 01:10 KST
상태: 준비 단계. 실제 녹화·변환은 별도 실행 단계에서 수행한다.
관련 티켓: `GPT/tickets/T7.md`

## 1. 목표

T6에서 검증한 T4-2 충돌 재생 화면을 실제 영상 파일(MP4)로 출력하고, FFprobe로 코덱·길이·해상도를 확인하며, 처음·중간·끝 장면이 재생되는지 검증한다.

## 2. 데이터와 현재 상태

- 데이터: `DemoImpactRun4/snapshots/t4_impact_r99_box4_0000.hdf5`–`0024.hdf5` 25개, 3,600초 간격.
- T6 viewer: `127.0.0.1:8765/` 충돌 뷰어, 14/25 프레임 118,205개 입자, 파란색·하얀색 애니메이션 정상.
- viewer에 "녹화 시작" 버튼이 있지만, 실제 출력 형식(WebM/MP4)과 해상도·프레임률은 아직 확인하지 않았다.
- WSL의 FFmpeg/FFprobe 설치 여부도 아직 확인하지 않았다.
- T4는 **CONDITIONAL PASS**다. 영상은 이 조건부 결과의 시각화이며, "완전한 과학적 검증"으로 표현하지 않는다.

## 3. 경로 선택지

| 경로 | 방법 | 장점 | 단점 |
|---|---|---|---|
| A. 기존 녹화 버튼 | 브라우저 MediaRecorder → WebM → FFmpeg MP4 | 추가 설치 없이 실제 화면 그대로 | 브라우저·코덱·비트레이트 의존 |
| B. 헤드리스 프레임 캡처 | Playwright/Puppeteer로 PNG 25장 → FFmpeg MP4 | 해상도·프레임률 통제 쉬움 | 브라우저 자동화 도구 설치 필요 |
| C. FFmpeg 직접 합성 | HDF5를 읽어 프레임을 그려 MP4 생성 | viewer와 독립 | 별도 렌더러 구현 필요, T6 화면과 다를 수 있음 |

**우선 A를 시도한다.** 기존 "녹화 시작"이 WebM을 만들고 FFmpeg가 있으면 추가 설치 없이 끝난다. A가 실패하면 B를 검토하되, 패키지 설치는 별도 승인을 받는다.

## 4. 제안 설정

| 항목 | 제안값 | 비고 |
|---|---|---|
| 해상도 | 1280×720 | 1920×1080은 비용·용량 증가 |
| 프레임률 | 30 fps | 브라우저 녹화 기본값 확인 후 조정 |
| 재생 속도 | 1× | 25프레임 약 25초 |
| 코덱 | H.264 (libx264) | MP4 호환성 |
| 출력 | `DemoImpactRun4/T7_collision.mp4` | Git에는 대용량 MP4를 추가하지 않음 |
| 썸네일 | `GPT/docs/T7_THUMBNAIL.png` | 필요 시 |

설정은 제안값이며, 사용자 승인 후 확정한다.

## 5. 단계

### Step 1. 읽기 전용 사전검증

- `ffmpeg`·`ffprobe` 설치 여부와 버전
- viewer의 녹화 구현(`MediaRecorder`, `captureStream`, WebM/MP4)
- 현재 서버·스냅샷 25개 정상 여부

### Step 2. 녹화

- 충돌 뷰어 `/`에서 처음부터 끝까지 재생
- "녹화 시작" → 재생 → "녹화 중지"
- 출력 파일 형식·크기·위치 기록

### Step 3. MP4 변환

- WebM이면 FFmpeg로 H.264 MP4 변환
- 이미 MP4면 그대로 사용
- 해상도·프레임률·비트레이트 기록

### Step 4. 검증

- `ffprobe`로 codec, duration, width×height, fps 확인
- 처음·중간·끝 프레임을 캡처해 육안 확인
- 재생 가능 여부 확인

### Step 5. 기록

- 출력 경로·SHA-256·ffprobe JSON
- T7 티켓·`EXECUTION_LOG.md` 갱신
- T4 CONDITIONAL PASS 라벨 유지

## 6. 합격 기준

| 항목 | 기준 |
|---|---|
| MP4 생성 | 파일 존재, 0바이트 아님 |
| 코덱 | H.264 |
| 길이 | 20초 이상 |
| 해상도 | 1280×720 이상 |
| 재생 | 처음·중간·끝 정상 |
| 원본 보존 | HDF5·viewer 원본 수정 없음 |
| 과학 표기 | T4 CONDITIONAL PASS 라벨 유지 |

## 7. 다음 행동

첫 단계는 읽기 전용 사전검증이다. 서버를 재기동하거나 패키지를 설치하지 않는다.

```bash
echo "===== FFMPEG ====="
which ffmpeg ffprobe || true
ffmpeg -version 2>/dev/null | head -3
echo "===== VIEWER RECORDING ====="
grep -RIn "MediaRecorder\|captureStream\|녹화\|record\|webm" /home/soulm/SWIFT/universe_simulator/static 2>/dev/null | head -40
echo "===== SERVER ====="
curl -s http://127.0.0.1:8765/health
```

성공하면 FFmpeg 경로·버전, viewer 녹화 구현 줄, 서버 health가 출력된다. 이 결과를 받은 뒤 Step 2로 넘어간다.
