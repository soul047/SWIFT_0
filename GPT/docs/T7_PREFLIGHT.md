# T7 사전검증 — 충돌 시뮬레이션 MP4 파이프라인

작성: Manus, 2026-12-03  
상태: **WSL 읽기 전용 사전검증 PASS / MP4 변환 승인 대기**  
승계: T4-2 **Engineering PASS / Scientific CONDITIONAL PASS** — 이 영상은 조건부 결과의 시각화이며 완전한 과학적 검증이 아니다.

## 1. T6 정리 결과

- T6 Issue #6 체크리스트 7개를 E-073–E-078, E-087 증거와 대조했다.
- 6개는 직접 PASS, 7번째(브라우저 콘솔)는 서버 200·콘솔 별도 캡처 없음으로 `PASS*`.
- 상세 표: `GPT/docs/T6_CLOSURE.md`.
- `soul047/SWIFT_0#6`에 증거 코멘트를 남기고 **CLOSED** 처리했다. T6 작업은 반복하지 않는다.

## 2. 코드측에서 확인한 사실

### 2.1 MediaRecorder 구현

`GPT/viewer/t5/app.js` / WSL `static/app.js`의 녹화 블록:

```js
const stream = canvas.captureStream(30);
const mimeType = MediaRecorder.isTypeSupported('video/webm;codecs=vp9')
  ? 'video/webm;codecs=vp9'
  : 'video/webm';
recorder = new MediaRecorder(stream, {
  mimeType,
  videoBitsPerSecond: 16000000
});
```

| 항목 | 코드상 값 | 판정 |
|---|---|---|
| 컨테이너 | WebM | 확인 |
| 비디오 코덱 | VP9 우선, 미지원 시 브라우저 기본 WebM | 확인 |
| 프레임률 | `captureStream(30)` | 30 fps 요청 |
| 비트레이트 | 16,000,000 bps | 16 Mbps |
| 오디오 | 없음 | 무음 영상 |
| 저장 | `universe_simulator_recording.webm` 다운로드 | 확인 |
| 녹화 시작 | `녹화 시작` 클릭 | 재생은 자동 시작하지 않음 |
| 녹화 중지 | `녹화 중지` 클릭 → `stop` 이벤트에서 다운로드 | 확인 |

**중요:** 현재 코드는 녹화 시작 시 재생을 자동으로 시작하지 않는다. `녹화 시작` → `재생` → `녹화 중지` 순서로 해야 애니메이션이 녹화된다. 스크린샷의 `녹화 중` 상태에서 `재생`이 일시정지라면 정지 영상이 된다.

### 2.2 녹화 해상도

```js
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
...
const width = canvas.clientWidth || 800;
const height = canvas.clientHeight || 500;
renderer.setSize(width, height, false);
```

- `captureStream`은 canvas drawing buffer 크기로 녹화한다.
- 실제 해상도 = `canvas.clientWidth × canvas.clientHeight` × `min(devicePixelRatio, 2)`.
- 브라우저 창 크기와 Windows 표시 배율에 따라 달라진다. 고정 1280×720이 아니다.
- 실제 값은 (a) 기존 WebM의 `ffprobe`, 또는 (b) 브라우저 DevTools에서 `canvas.width`, `canvas.height`를 읽어 확인해야 한다.

브라우저 콘솔 확인 명령(읽기 전용):

```js
(() => { const c = document.querySelector('#scene'); return {width:c.width, height:c.height, clientWidth:c.clientWidth, clientHeight:c.clientHeight, dpr:devicePixelRatio}; })()
```

### 2.3 재생 시간과 프레임 내용

- 25개 스냅샷, 3,600초 간격, `t=0–86,400 s`.
- viewer는 1×에서 약 1초마다 다음 스냅샷을 로드한다.
- 따라서 25초 영상의 실제 입자 변화는 **1 fps(25개 장면)** 이며, 30 fps 컨테이너에 중복 프레임으로 들어간다.
- 이번 T7은 기본 파이프라인 검증이므로 이 한계를 그대로 기록한다. 30 fps 부드러운 입자 보간은 후속 화질 개선 과제다.

## 3. 기본 파이프라인 제안

| 단계 | 제안 | 비고 |
|---|---|---|
| 1. 녹화 | 기존 viewer `녹화 시작` → `재생` → `녹화 중지` | WebM/VP9, 16 Mbps, 실제 canvas 해상도 |
| 2. 검사 | `ffprobe`로 codec·duration·width×height·fps 확인 | WebM 원본 보존 |
| 3. 변환 | FFmpeg `libx264` → H.264 MP4 | 패키지 설치 없이 기존 FFmpeg 사용 |
| 4. 스케일 | 720p/30fps는 기술 검증용 제안값 | 최종 화질 기준 아님 |
| 5. 검증 | 처음·중간·끝 프레임 캡처, 재생 확인 | T4 CONDITIONAL PASS 라벨 유지 |
| 6. 저장 | `DemoImpactRun4/T7_collision.mp4` | 대용량 MP4는 Git에 추가하지 않음 |

예상 FFmpeg 명령(아직 실행하지 않음):

```bash
ffmpeg -hide_banner -i universe_simulator_recording.webm \
  -vf "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=black" \
  -r 30 -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p \
  -movflags +faststart T7_collision.mp4
```

- `libx264`가 없으면 이 명령은 실패한다. 패키지 설치는 사전 승인 없이 하지 않는다.
- 720p는 원본을 자르지 않고 letterbox로 맞춘다. 최종 화질 기준이 아니다.

## 4. WSL 읽기 전용 사전검증 명령

```bash
cd /home/soulm && \
curl -fsSL -o /tmp/t7_preflight_readonly.py \
  https://raw.githubusercontent.com/soul047/SWIFT_0/13bd41d9a2e9c1fef6c22970643c011ff511296e/GPT/scripts/t7_preflight_readonly.py && \
echo "e4882248740a6fceb667f19d81d3f3db513c1e5a389625d5d0ad9f3431e5afac  /tmp/t7_preflight_readonly.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /tmp/t7_preflight_readonly.py
```

이 스크립트는 다음을 읽기만 한다.

- `ffmpeg`/`ffprobe` 경로·버전, `libx264`, MP4 muxer, WebM demuxer
- `static/app.js`의 MediaRecorder·captureStream·bitrate·canvas 크기 코드와 SHA
- 서버 PID, `/health`, `/api/snapshots`, `/api/snapshot/meta`
- 25개 스냅샷, HDF5/YAML SHA-256 5개
- 기존 `.webm`/`.mp4` 후보와 `ffprobe` 메타데이터
- 디스크 여유, CPU, 서버 로그 500/Traceback

설치·변환·서버 재시작·HDF5/YAML 수정은 하지 않는다. 출력은 `/tmp/t7_preflight_<timestamp>.json|log`.

## 5. 판정 기준

| 항목 | PASS 기준 | 실패 시 |
|---|---|---|
| FFmpeg/FFprobe | 둘 다 존재 | 경로·버전 보고, 설치 승인 요청 |
| H.264 | `libx264` 존재 | `mpeg4` 대체 또는 설치 승인 논의 |
| MP4 muxer | `mp4` 존재 | 다른 컨테이너/도구 검토 |
| WebM demuxer | `webm`/`matroska` 존재 | 변환 경로 재검토 |
| MediaRecorder | `captureStream`, `MediaRecorder`, 16 Mbps 확인 | 코드 SHA·파일 확인 |
| 서버 | 8765 LISTEN, `/health` ok | 서버 상태 보고, 재시작은 별도 승인 |
| 스냅샷 | 25개, `/meta` count=25 | 데이터·서버 설정 확인 |
| 원본 SHA | 5개 unchanged | 즉시 중단·원인 보고 |
| 기존 녹화 | WebM/MP4 후보 발견 시 ffprobe 성공 | 없으면 WARN, 짧은 테스트 녹화 후 진행 |

## 6. 다음 결정

사전검증 결과가 PASS/WARN이면:

1. 실제 녹화: `녹화 시작` → `재생` → `녹화 중지`.
2. WebM `ffprobe`로 실제 해상도·코덱·길이 확인.
3. FFmpeg H.264 MP4 변환.
4. 처음·중간·끝 프레임 검증.
5. T7 티켓·EXECUTION_LOG·PROJECT_STATUS 갱신.

FFmpeg가 없거나 `libx264`가 없으면 설치하지 않고 결과를 보고한 뒤 승인을 받는다. 화질 개선(고해상도, 입자 디테일, 부드러운 전환)은 T7 기본 파이프라인 완료 후 별도 과제로 분리한다.

## 7. WSL 읽기 전용 실행 결과 — 2026-12-03 13:21

`t7_preflight_readonly.py` 실행 결과: **checks=40 failures=0 warnings=0, STATUS=PASS**.

| 항목 | 실제 값 | 판정 |
|---|---|---|
| FFmpeg | 8.0.1-3ubuntu2, `/usr/bin/ffmpeg` | PASS |
| FFprobe | 8.0.1-3ubuntu2, `/usr/bin/ffprobe` | PASS |
| libx264 | 있음 (`h264`, `libx264`, `libx264rgb`, NVENC/QSV/VAAPI/Vulkan도 목록) | PASS |
| MP4 muxer | 있음 | PASS |
| WebM demuxer | `webm/matroska` 있음 | PASS |
| static/app.js SHA | `43fc99dc...` (T5 v1과 일치) | PASS |
| MediaRecorder | `captureStream(30)`, VP9 WebM, 16 Mbps, canvas 크기 기반 | PASS |
| 서버 | PID 12259, 8765 LISTEN, `/health` ok | PASS |
| 스냅샷 | 25개, 0000–0024, 372,169,159 B | PASS |
| `/meta` | count=25, density 0.01922–12.32205, ie 1.10143e10–8.58994e11, origin 101,131/17,196 | PASS |
| HDF5/YAML SHA | 5개 전부 unchanged | PASS |
| 서버 로그 | 500/Traceback 없음, 최근 요청 200 | PASS |
| 디스크/CPU/RAM | 1,019.5 GB free / 12 CPU / 31 GiB | PASS |

### 7.1 기존 WebM (실제 녹화)

| 파일 | 길이 | 크기 | 코덱 | 해상도 | 컨테이너 fps | 비트레이트 |
|---|---:|---:|---|---:|---:|---:|
| `universe_simulator_recording (3).webm` | 31.30283 s | 2,883,244 B | VP9 | 1132×635 | 60/1 | 736,864 bps |
| `universe_simulator_recording (2).webm` | 54.254566 s | 4,419,130 B | VP9 | 1132×616 | 60/1 | 651,614 bps |
| `universe_simulator_recording (1).webm` | 242.233765 s | 2,089,217 B | VP9 | 1132×616 | 60000/1001 | 68,998 bps |
| `universe_simulator_recording.webm` (11/30) | — | 189,943 B | — | — | — | — |

- `(3).webm`이 2026-12-03 13:08:59 생성, 31.3초로 25초 애니메이션과 가장 잘 맞는다.
- `(2).webm`은 54.3초로 반복 재생 가능성이 있다. `(1).webm`은 242초·69 kbps로 정지 화면 비중이 높다.
- 컨테이너는 60 fps지만 `avg_frame_rate=0/0`(가변)이고, 실제 입자 변화는 1초당 1장면이다. 30 fps MP4로 정규화해도 움직임은 1 fps 수준이다.
- 16 Mbps를 요청했지만 실제 비트레이트는 0.65–0.74 Mbps로 낮다. VP9가 단순/정지 구간을 강하게 압축한 결과다. 화질 개선은 후속 과제다.
- 1132×635는 16:9(1.7827)에 가깝다. 1280×720으로 스케일·레터박스하면 1px 내외의 패딩으로 맞는다.

## 8. 판정과 다음 단계

- 기본 파이프라인 경로 A(기존 WebM → FFmpeg H.264 MP4)가 **가능**하다. 패키지 설치가 필요 없다.
- 권장 소스: `universe_simulator_recording (3).webm`.
- 제안 출력: `DemoImpactRun4/T7_collision.mp4`, H.264, 1280×720, 30 fps, CRF 18, `yuv420p`, `+faststart`.
- 720p/30fps는 기술 검증용 제안값이며 최종 화질 기준이 아니다. 1132×635 소스를 업스케일하므로 디테일이 좋아지지는 않는다.
- 변환 전에 소스 첫/중간/끝 프레임을 `/tmp`에 추출해 실제 T5 화면인지 확인하고, 세 프레임이 모두 같으면 정지 영상으로 판단해 변환을 중단한다.
- 변환은 쓰기 작업이므로 사용자 승인 후 별도 스크립트로 수행한다. HDF5/YAML/SWIFT는 건드리지 않는다.
- T4-2 **Engineering PASS / Scientific CONDITIONAL PASS** 라벨을 유지한다.
