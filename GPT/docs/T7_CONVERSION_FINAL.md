# T7 MP4 최종 검증 — WebM → H.264 (v1/v2)

작성: Manus, 2026-12-03  
상태: **T7 COMPLETE — v2 기술 검증 25/25 PASS + 사용자 육안 검토 PASS (2026-12-03 14:14)**  
승계: T4-2 **Engineering PASS / Scientific CONDITIONAL PASS**. 이 영상은 조건부 충돌 결과의 시각화이며, 고화질 완성본이나 새로운 과학적 검증이 아니다.

## 1. 결론

- **v2 `T7_collision_v2.mp4`가 최종 기술 검증용 MP4다.** H.264, 1280×720, 30 fps, 31.333333 s, 1,652,121 B, **`yuv420p`**, 25 checks / 0 failures.
- v1 `T7_collision.mp4`는 H.264, 1280×720, 30 fps, 31.333333 s, 1,706,162 B, `yuvj420p`이며 **보존**한다. v2가 v1을 덮어쓰지 않았다.
- 소스 `(3).webm`의 SHA-256은 변환 전후 동일하다: `33d148de1d5886e170ce354555cc695be95f4020e07cc451868fad70bfcd57f8`.
- v1 썸네일 6장에서 **초기 두 천체 분리 → 중간 병합·잔해 → 후기 잔해** 장면을 확인했다. 소스와 MP4의 첫/중간/끝 장면이 대응하며, 세 프레임 SHA가 모두 달라 정지 영상이 아니다.
- v2는 같은 소스를 full-range(`pc`)에서 TV-range로 변환해 `yuv420p`를 만족시켰다. v2의 첫/중간/끝 프레임도 추출됐고 SHA가 모두 다르다. **사용자가 2026-12-03 14:14에 v2 최종 육안 검토 PASS를 확인했다.** Manus의 자동 프레임 검증과 사용자의 육안 검토를 분리해 기록한다. 장면 내용은 v1과 동일한 소스·동일한 25개 스냅샷 재생이다.

## 2. 입력과 출력

| 항목 | 값 |
|---|---|
| 소스 | `/mnt/c/Users/soulm/Downloads/universe_simulator_recording (3).webm` |
| 소스 SHA-256 | `33d148de1d5886e170ce354555cc695be95f4020e07cc451868fad70bfcd57f8` |
| 소스 크기 | 2,883,244 B |
| 소스 코덱 | VP9, 1132×635, 31.30283 s, 736,864 bps |
| 소스 컨테이너 프레임률 | 60/1, avg_frame_rate 0/0 |
| 소스 color_range | **pc** (full range) |
| v1 출력 | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/T7_collision.mp4` |
| v1 SHA-256 | `418821b2ecf458a7853d03ce8ebafe84724e3693fe35731a80fb5d532e17f8db` |
| v1 크기 | 1,706,162 B |
| v1 픽셀 포맷 | `yuvj420p` (full-range 4:2:0) |
| v2 출력 | `/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/T7_collision_v2.mp4` |
| v2 SHA-256 | `fbd3be57f9f590b888219eb2915ae627ba8c39558670469866953f80248dfd0d` |
| v2 크기 | 1,652,121 B |
| v2 코덱 | H.264, 1280×720, 30 fps, 31.333333 s, 421,818 bps |
| v2 픽셀 포맷 | **`yuv420p`** |
| v2 썸네일 | `/tmp/t7_mp4_20261203_134604/` |
| v2 JSON | `/tmp/t7_convert_20261203_134604.json` |

## 3. v1 / v2 검증 비교

| 항목 | v1 | v2 | 판정 |
|---|---|---|---|
| 소스 WebM/VP9 | PASS | PASS | PASS |
| 소스 SHA 불변 | `33d148de...` | 동일 | PASS |
| 출력 덮어쓰기 | 기존 없음 | v1 보존, v2 신규 | PASS |
| H.264 | h264 | h264 | PASS |
| 해상도 | 1280×720 | 1280×720 | PASS |
| 프레임률 | 30/1 | 30/1 | PASS |
| 길이 | 31.333333 s | 31.333333 s | PASS |
| 소스 대비 길이 차 | +0.0305 s | +0.0305 s | PASS |
| 파일 크기 | 1,706,162 B | 1,652,121 B | PASS |
| 첫/중간/끝 프레임 추출 | 3장 | 3장 | PASS |
| 프레임 변화 | 3장 SHA 모두 다름 | 3장 SHA 모두 다름 | PASS |
| 픽셀 포맷 | `yuvj420p` | **`yuv420p`** | v1 FAIL → v2 PASS |
| checks / failures | 25 / 1 | **25 / 0** | v1 FAIL → v2 PASS |

### 3.1 프레임 SHA-256

| 프레임 | 소스 (v1·v2 공통) | v1 MP4 | v2 MP4 |
|---|---|---|---|
| first | `4d38313e0ed54f5dbc27247df983cdaa47bfc0ce8bef150254f7a6d55b9dd269` | `03f833900ff62e7654cd16e5eb41d632c9614ca98544fff3a03a459742ffabaa` | `16366eddc35833b4441a39d03df54f345a3b5f23dcad485ed86c47e9ca496bbb` |
| middle | `977944f2fcfc442307f7e0668444935c89fe3b0046361f88d09d609c33e99c56` | `2a3222a9c8750158ac79104212c30040c127bb2fe0d67438838a1a6d60cfc10c` | `fcc3a31c1da8a2546decccd577cb0a63a528541c9188698d0e5d90dabb2415fb` |
| last | `e44cd4eb03413ec69785cc373ed5fe671ee3115df235178920944cdc227394d2` | `996f84571be363ccd37410066261faae8a1f61e4691771a55abd2c201f0bdde2` | `3b241abfac52464d33bfd54d83d0e1a1ccd8725d65e28be37dd1445bee9c9f27` |

소스 프레임 SHA는 v1과 v2에서 동일하다. 이는 두 변환이 같은 원본을 사용했고 원본이 변경되지 않았음을 뒷받침한다.

## 4. v1 썸네일 육안 확인

| 장면 | 소스 | MP4 | 관찰 |
|---|---|---|---|
| first | `source_first.png` | `mp4_first.png` | 원시지구(좌측 대형, 주황 맨틀+밝은 핵)와 테이아(우측 소형, 파란 핵+주황 맨틀)가 분리 |
| middle | `source_middle.png` | `mp4_middle.png` | 중앙에 병합된 주황 천체, 좌상단에 잔해 호 |
| last | `source_last.png` | `mp4_last.png` | 병합 천체와 더 퍼진 잔해. 중간 장면과 유사하지만 동일 프레임은 아님 |

- 소스 3장과 MP4 3장의 대응 장면이 일치한다. MP4는 16:9 레터박스(썸네일 640×360, 소스 640×359)이며 잘림이나 검은 화면이 없다.
- 세 장면이 모두 같은 정지 화면이 아니다. 첫 장면은 두 천체 분리, 중간·끝 장면은 병합 천체와 잔해로 바뀐다.
- 이는 실제 T5 뷰어의 T4-2 25개 스냅샷 재생 화면이다. 물리적으로 없는 구조를 시각적으로 합성한 것이 아니다.
- 병합 천체를 "새 행성 형성"으로 단정하지 않는다. 입자 분포를 그대로 보여준 시각화다.

## 5. v2 변환 방식

v2는 v1과 같은 FFmpeg H.264 경로에 다음 색상 범위 보정을 추가했다.

```text
scale=1280:720:force_original_aspect_ratio=decrease:in_range=full:out_range=tv,
pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=black,
format=yuv420p
```

인코더에는 `-color_range tv -pix_fmt yuv420p`를 적용했다. 소스가 `color_range=pc`임을 먼저 확인한 뒤 실행했다. v2 스크립트는 `--tv-range` 옵션으로 이 보정을 켜며, 옵션을 주지 않으면 기존 v1 동작을 유지한다.

| 항목 | 값 |
|---|---|
| 스크립트 | `GPT/scripts/t7_convert_webm_to_mp4.py` |
| v2 커밋 | `807241e42f9f0b0abcc251a1f8af2c7fd4d5a472` |
| v2 스크립트 SHA-256 | `25c892c46774a13ce0407e7cf37d568a8b6a661f452ed694ae0d7fa43fa04458` |
| v2 실행 시각 | 2026-12-03T13:46:04+09:00 |
| v2 검증 | `checks=25 failures=0 STATUS=PASS` |

## 6. T7 체크리스트 대조

| # | T7 작업 | 증거 | 판정 |
|---|---|---|---|
| 1 | 녹화 해상도 및 프레임률 결정 | 소스 1132×635, 출력 1280×720/30 fps. 720p/30은 기술 검증용이며 최종 화질 기준이 아님 | PASS |
| 2 | 시점/카메라 구도 및 재생 속도 결정 | 기존 browser recording의 카메라·1× 재생을 그대로 사용 | PASS |
| 3 | 기존 browser recording이 WebM인지 확인 | VP9 WebM, `captureStream(30)`, MediaRecorder | PASS |
| 4 | MP4 직접 녹화 또는 FFmpeg 변환 경로 확정 | FFmpeg WebM → H.264 MP4 | PASS |
| 5 | 영상 저장 위치와 파일명 규칙 설정 | `DemoImpactRun4/T7_collision.mp4`(v1), `T7_collision_v2.mp4`(v2). Git 제외 | PASS |
| 6 | ffprobe로 codec, 길이, 프레임 크기 확인 | H.264, 31.333 s, 1280×720, 30 fps | PASS |
| 7 | MP4 처음/중간/끝 재생 검사 | v1 썸네일 육안 확인 + v2 첫/중간/끝 프레임 추출·SHA 상이 + 사용자 v2 육안 PASS | PASS |

## 7. 화질에 대한 정직한 표기

- 소스는 1132×635이고 출력은 1280×720이다. **업스케일이므로 실제 디테일이 향상되지 않았다.**
- 소스 비트레이트 736,864 bps, v2 출력 421,818 bps. 어두운 배경과 단순한 입자 장면 때문에 CRF 18에서도 비트레이트가 낮다.
- 25개 스냅샷은 약 1초 간격이다. 30 fps 컨테이너 안에서도 실제 입자 변화는 약 1 fps 수준이며, 프레임 보간은 하지 않았다.
- 이 파일은 **T7 기능 검증용**이다. 고해상도 렌더링, 입자 디테일, 잔해 표현, 부드러운 프레임 전환은 후속 작업이다.
- T4-2의 Scientific CONDITIONAL PASS를 승계한다. 이 영상은 "완전한 과학적 검증"이나 "고화질 완성본"이 아니다.

## 8. 재현 명령 (v2)

```bash
cd /home/soulm && \
SRC="/mnt/c/Users/soulm/Downloads/universe_simulator_recording (3).webm" && \
ffprobe -v error -select_streams v:0 \
  -show_entries stream=codec_name,pix_fmt,color_range,width,height,r_frame_rate \
  -show_entries format=duration,size -of default=nw=1 "$SRC" && \
curl -fsSL -o /tmp/t7_convert_webm_to_mp4_v2.py \
  https://raw.githubusercontent.com/soul047/SWIFT_0/807241e42f9f0b0abcc251a1f8af2c7fd4d5a472/GPT/scripts/t7_convert_webm_to_mp4.py && \
echo "25c892c46774a13ce0407e7cf37d568a8b6a661f452ed694ae0d7fa43fa04458  /tmp/t7_convert_webm_to_mp4_v2.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /tmp/t7_convert_webm_to_mp4_v2.py \
  --source "$SRC" \
  --output /home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/T7_collision_v2.mp4 \
  --tv-range
```

## 9. Git·Issue 상태

- MP4·WebM·HDF5는 Git에 추가하지 않는다. 이 보고서와 스크립트·티켓·상태 문서만 커밋한다.
- `soul047/SWIFT_0#7`은 **CLOSED (completed)**다. v1/v2 증거 코멘트와 사용자 v2 육안 검토 PASS를 근거로 종료했다.
- T7은 완료 처리됐으며 반복하지 않는다.
- T4-2 원본 HDF5·YAML·SWIFT 로그·Restart·SHA는 변경하지 않았다.

## 10. 다음 단계

1. T7은 **COMPLETE**다. Issue #7도 CLOSED다.
2. 고화질 영상(고해상도 렌더링, 입자 디테일, 프레임 보간, 느린 렌더링)은 별도 후속 작업으로 분리한다.
3. 다음 공식 작업은 T8 읽기 전용 사전점검이다.
