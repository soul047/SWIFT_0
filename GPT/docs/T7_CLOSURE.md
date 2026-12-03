# T7 완료 기록 — 충돌 시뮬레이션 MP4 제작 및 검증

작성: Manus, 2026-12-03  
완료 시각: 2026-12-03 14:14 KST  
판정: **T7 COMPLETE — 기술 검증 25/25 PASS + 사용자 v2 육안 검토 PASS**  
승계: T4-2 **Engineering PASS / Scientific CONDITIONAL PASS**. 이 영상은 조건부 충돌 결과의 시각화이며 고화질 완성본이 아니다.

## 1. 완료 근거

| 항목 | 결과 | 증거 |
|---|---|---|
| v2 기술 검증 | **25 checks / 0 failures, PASS** | H.264 1280×720 30 fps 31.333333 s, `yuv420p`, 1,652,121 B |
| v2 육안 검토 | **사용자 PASS (2026-12-03 14:14)** | 사용자 승인 메시지 |
| v1 보존 | PASS | `T7_collision.mp4`, `yuvj420p`, 25 checks / 1 FAIL(픽셀 포맷) |
| 소스 불변 | PASS | `(3).webm` SHA-256 `33d148de1d5886e170ce354555cc695be95f4020e07cc451868fad70bfcd57f8` |
| v2 출력 SHA | 기록 | `fbd3be57f9f590b888219eb2915ae627ba8c39558670469866953f80248dfd0d` |
| T7 체크리스트 | 7/7 PASS | `GPT/tickets/T7.md`, 아래 2절 |
| Issue #7 | **CLOSED (completed)** | `soul047/SWIFT_0#7` |

## 2. T7 체크리스트 7/7

| # | 작업 | 증거 | 판정 |
|---|---|---|---|
| 1 | 녹화 해상도 및 프레임률 결정 | 소스 1132×635, 출력 1280×720/30 fps. 720p/30은 기술 검증용 | PASS |
| 2 | 시점/카메라 구도 및 재생 속도 결정 | 기존 browser recording의 카메라·1× 재생 | PASS |
| 3 | 기존 browser recording이 WebM인지 확인 | VP9 WebM, MediaRecorder | PASS |
| 4 | MP4 직접 녹화 또는 FFmpeg 변환 경로 확정 | FFmpeg WebM → H.264 MP4 | PASS |
| 5 | 영상 저장 위치와 파일명 규칙 설정 | `DemoImpactRun4/T7_collision.mp4`, `T7_collision_v2.mp4`; Git 제외 | PASS |
| 6 | ffprobe로 codec, 길이, 프레임 크기 확인 | H.264, 31.333 s, 1280×720, 30 fps | PASS |
| 7 | MP4 처음/중간/끝 재생 검사 | v1 썸네일 6장 + v2 첫/중간/끝 프레임 추출·SHA 상이 + 사용자 v2 육안 PASS | PASS |

## 3. v1 / v2 최종 비교

| 항목 | v1 | v2 |
|---|---|---|
| 파일 | `DemoImpactRun4/T7_collision.mp4` | `DemoImpactRun4/T7_collision_v2.mp4` |
| 코덱·해상도 | H.264 1280×720 | H.264 1280×720 |
| 프레임률·길이 | 30 fps, 31.333333 s | 30 fps, 31.333333 s |
| 픽셀 포맷 | `yuvj420p` | **`yuv420p`** |
| 크기 | 1,706,162 B | 1,652,121 B |
| SHA-256 | `418821b2ecf458a7853d03ce8ebafe84724e3693fe35731a80fb5d532e17f8db` | `fbd3be57f9f590b888219eb2915ae627ba8c39558670469866953f80248dfd0d` |
| checks | 25 / 1 FAIL | **25 / 0 FAIL** |
| 판정 | 보존, 중간 산출물 | **최종 기술 검증용** |

## 4. 육안 검토

- v1 썸네일 6장: `source_first/middle/last.png`, `mp4_first/middle/last.png`. 초기 원시지구+테이아 분리 → 중간 병합 천체+잔해 호 → 후기 잔해 확산. 소스와 MP4 장면 일치, 세 프레임 SHA 모두 다름.
- v2: 첫/중간/끝 프레임이 추출됐고 SHA가 모두 다름. v2는 full-range(`pc`) → TV range 변환으로 `yuv420p`를 만족.
- **사용자가 v2 최종 육안 검토 PASS를 명시했다 (2026-12-03 14:14).** 기술 검증 25/25 PASS와 이 육안 검토를 함께 T7 완료 근거로 기록한다.
- 병합 천체를 "새 행성 형성"으로 단정하지 않는다. 실제 입자 분포를 그대로 보여준 시각화다.

## 5. 화질 한계

- 1132×635 → 1280×720 업스케일이므로 실제 디테일 향상은 없다.
- 25개 스냅샷은 약 1초 간격이며, 30 fps 컨테이너 안에서도 실제 입자 변화는 약 1 fps 수준이다. 프레임 보간은 하지 않았다.
- 이 파일은 T7 기능 검증용이다. 고해상도 렌더링, 입자 디테일, 잔해 표현, 부드러운 프레임 전환은 별도 후속 작업이다.
- T4-2 Scientific CONDITIONAL PASS를 승계한다.

## 6. Issue #7 종료

- `soul047/SWIFT_0#7`에 v1/v2 증거 코멘트와 사용자 v2 육안 검토 PASS를 남기고 **completed**로 종료한다.
- MP4·WebM·HDF5는 Git에 추가하지 않는다. 문서·스크립트만 Git에 기록한다.
- T7 작업은 반복하지 않는다.
