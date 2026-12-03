# T7 MP4 변환 v1 결과 — WebM → H.264

작성: Manus, 2026-12-03  
상태: **v1 중간 산출물 — v2 `yuv420p` PASS로 대체**  
승계: T4-2 **Engineering PASS / Scientific CONDITIONAL PASS** — 이 영상은 조건부 결과의 시각화이며 고화질 완성본이 아니다.

> **후속 기록 (2026-12-03 13:46):** v2 `T7_collision_v2.mp4`가 H.264 1280×720 30 fps, `yuv420p`, 25/25 PASS로 검증됐다. v1은 보존하며, 최종 판정은 `GPT/docs/T7_CONVERSION_FINAL.md`를 따른다.

## 1. 입력과 출력

| 항목 | 값 |
|---|---|
| 소스 | `/mnt/c/Users/soulm/Downloads/universe_simulator_recording (3).webm` |
| 소스 SHA-256 | `33d148de1d5886e170ce354555cc695be95f4020e07cc451868fad70bfcd57f8` |
| 소스 크기 | 2,883,244 B |
| 소스 코덱 | VP9, 1132×635, 31.30283 s, 736,864 bps |
| 출력 | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/T7_collision.mp4` |
| 출력 SHA-256 | `418821b2ecf458a7853d03ce8ebafe84724e3693fe35731a80fb5d532e17f8db` |
| 출력 크기 | 1,706,162 B |
| 출력 코덱 | H.264, 1280×720, 30 fps, 31.333333 s, 435,615 bps |
| 출력 픽셀 포맷 | **yuvj420p** (full-range 4:2:0) |
| 썸네일 | `/tmp/t7_mp4_20261203_133650/` |
| JSON | `/tmp/t7_convert_20261203_133650.json` |

## 2. 검증 결과

| 항목 | 기준 | 실제 | 판정 |
|---|---|---|---|
| 소스 존재 | `(3).webm` | 존재 | PASS |
| 출력 덮어쓰기 | 기존 파일 없음 | 변환 전 없음 | PASS |
| FFmpeg/FFprobe | 설치 | 8.0.1-3ubuntu2 | PASS |
| libx264 | 있음 | 있음 | PASS |
| 소스 WebM | matroska,webm | matroska,webm | PASS |
| 소스 비디오 | VP9 | VP9 | PASS |
| 소스 해상도 | 1132×635 | 1132×635 | PASS |
| 소스 길이 | ≥25 s | 31.303 s | PASS |
| 소스 첫/중간/끝 | 3장 추출 | 3장 추출, SHA 모두 다름 | PASS |
| 정지 영상 아님 | 프레임 3장 상이 | 상이 | PASS |
| FFmpeg 종료 | 0 | 0 | PASS |
| 출력 존재 | 파일 존재 | 존재 | PASS |
| 코덱 | H.264 | h264 | PASS |
| 해상도 | 1280×720 | 1280×720 | PASS |
| 프레임률 | 30 fps | 30/1 | PASS |
| 길이 | ≥25 s, 소스와 ±2 s | 31.333 s, +0.030 s | PASS |
| 파일 크기 | 0보다 큼 | 1,706,162 B | PASS |
| 출력 첫/중간/끝 | 3장 추출 | 3장 추출, SHA 모두 다름 | PASS |
| 출력 프레임 변화 | 3장 상이 | 상이 | PASS |
| 픽셀 포맷 | yuv420p | **yuvj420p** | **FAIL** |
| 원본·출력 SHA 기록 | 둘 다 기록 | 기록 | PASS |

**총 25 checks, failures=1, STATUS=FAIL** — 실패는 픽셀 포맷 1건뿐이다.

## 3. yuvj420p 판정

- `yuvj420p`는 full-range(JPEG range) YUV 4:2:0이다. `yuv420p`의 full-range 변형으로, 많은 플레이어에서 재생되지만 MP4/H.264의 표준 제한 범위(TV range) 표현은 아니다.
- 원인은 소스 WebM의 full-range 색상 메타데이터가 scale/pad 필터를 거치며 유지된 것으로 보인다.
- v1은 보존한다. 최종 호환성을 위해 v2에서 다음을 강제한다.
  - `scale=...:in_range=full:out_range=tv`
  - `pad=...`
  - `format=yuv420p`
  - `-color_range tv -pix_fmt yuv420p`
- v2 출력은 기존 `T7_collision.mp4`를 덮어쓰지 않고 `T7_collision_v2.mp4`로 만든다.
- v2가 `yuv420p`로 확인되면 T7 최종 출력으로 채택하고, v1은 중간 산출물로 남긴다.

## 4. 화질에 대한 정직한 표기

- 소스는 1132×635이며 1280×720으로 업스케일했다. 실제 디테일이 향상된 것이 아니다.
- 소스 비트레이트 736,864 bps, 출력 435,615 bps로 낮은 편이다. 어두운 배경과 단순한 입자 장면 때문에 CRF 18에서도 비트레이트가 낮게 나왔다.
- 25개 스냅샷은 약 1초 간격으로 재생되므로 30 fps 컨테이너 안에서도 실제 입자 변화는 1 fps 수준이다. 부드러운 프레임 보간은 하지 않았다.
- 이 파일은 **T7 기능 검증용**이며 고화질 완성본이 아니다. 고해상도 렌더링·입자 디테일·프레임 보간은 후속 작업이다.

## 5. 다음 단계

1. 사용자가 썸네일 6장을 첨부한다: `source_first/middle/last.png`, `mp4_first/middle/last.png`.
2. Manus가 실제 T5 충돌 화면인지, 첫/중간/끝 장면이 정상인지 육안 확인한다.
3. 필요하면 v2 `yuv420p` 보정 변환을 승인받아 실행한다.
4. v2 ffprobe·썸네일·SHA를 확인하고 T7 최종 완료 여부를 결정한다.
5. T7 티켓·EXECUTION_LOG·PROJECT_STATUS를 갱신한다. MP4는 Git에 추가하지 않는다.
