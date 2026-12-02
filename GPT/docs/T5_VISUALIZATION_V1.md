# T5 — 3D Scientific Visualization Upgrade v1

작성: Manus, 2026-12-03  
상태: **코드·클라우드 검증 완료 / WSL 적용 대기 (서버 재시작 전 승인 필요)**  
승계: **T4-2 Scientific CONDITIONAL PASS** — 이 문서의 시각화 결과를 T4의 완전한 과학적 검증으로 표현하지 않는다.

## 0. 결론

- 기존 viewer의 파란 glow + 흰 core 이중 AdditiveBlending 레이어를 **단일 `THREE.Points` + 정점 색상 + 깊이 테스트**로 교체했다.
- MaterialID·Density·Specific Internal Energy·Origin 4개 색상 모드를 구현했다.
- 118,327개 입자 모의 데이터에서 **흰색 과노출 없이 입자 표면이 보이는 것**을 확인했다.
- 기존 `/api/snapshot/<index>`, 재생·일시정지·시간 이동·녹화·OrbitControls는 유지했다.
- HDF5·YAML·SWIFT 계산은 변경하지 않았다. WSL에는 아직 적용하지 않았고, **서버 재시작 전 승인**을 기다린다.
- 실제 T4-2 25개 스냅샷 검증은 재시작 후 `t5_verify_viewer.py`로 수행한다.

## 1. 범위와 절대 준수

| 항목 | 상태 |
|---|---|
| SWIFT 재실행 | 없음 |
| HDF5 원본 수정·재생성 | 없음 |
| T4-2 YAML 수정 | 없음 |
| 25개 스냅샷 보존 | 읽기만 함 |
| 기존 서버 종료·재시작 | **하지 않음** |
| 기존 재생·녹화·카메라 조작 | 유지 |
| 물리적으로 계산하지 않은 현상 생성 | 없음. 색은 실제 필드 값만 사용 |

이 작업은 **렌더링 개선**이며 물리 시뮬레이션 개선이 아니다.

## 2. 변경 파일

| 파일 | 역할 | SHA-256 |
|---|---|---|
| `GPT/viewer/t5/backend_t5.py` | `/api/snapshot/<index>/full`, `/api/snapshot/meta` 추가 블록 | `aa8f185d0afd9cae14bb53fbef1a10e11b842393ecd0bf1cde40c6ada66fdbb8` |
| `GPT/viewer/t5/index.html` | 새 UI: Color Mode·크기·노출·범위·범례·시간·Snapshot 번호 | `0b693242d7a5f68767b12cb51d18f4ad93caecde4247c596af18d19b0bce8c60` |
| `GPT/viewer/t5/app.js` | 단일 Points 렌더러, 4색 모드, 색상 범위, 재생 유지 | `43fc99dc3d554723dc5054f11f3650cb493bc92be24959e9eb4046bd12dadef6` |
| `GPT/viewer/t5/style_additions.css` | 기존 CSS에 추가하는 패널·범례 스타일 | `b03d9343948d7d408177f443e2c49e14e83fdbf3af8ec6257c486f63df0bff9b` |
| `GPT/scripts/t5_apply_visualization.py` | WSL 백업·패치·문법/import 검사, 서버 재시작 없음 | `43a60a82749bcc28b2d629910110c9a73488952901536f46d61cbc9470529b46` |
| `GPT/scripts/t5_verify_viewer.py` | 재시작 후 실제 25개 스냅샷 읽기 전용 검증 | `42e3bbb608b7c1823ca1fb0153642d63ea80f0cac0092a9436250e5758b4e463` |

적용 시 WSL viewer 파일은 다음 이름으로 백업된다.

```text
app.py.bak_T5VIS_<timestamp>
static/index.html.bak_T5VIS_<timestamp>
static/app.js.bak_T5VIS_<timestamp>
static/style.css.bak_T5VIS_<timestamp>
```

## 3. 실제 HDF5 필드와 단위

T4-2 `t4_impact_r99_box4_0000.hdf5` 기준.

| 필드 | 값 범위 (code) | 물리 단위 | 물리 범위 | 사용 |
|---|---:|---|---:|---|
| `Coordinates` | — | U_L = 1e8 cm | Earth radii 근사 | 위치 |
| `Densities` | 0.0030789–0.012304 | U_M/U_L³ = 1e3 g/cm³ | 3.08–12.30 g/cm³ | Density 색상 |
| `InternalEnergies` | 1.12375e-6–9.51379e-6 | U_L²/U_t² = 1e16 erg/g | 1.12e10–9.51e10 erg/g | Specific Internal Energy 색상 |
| `MaterialIDs` | 400, 402 | — | 400: 82,843 / 402: 35,484 | MaterialID 색상 |
| `ParticleIDs` | 0–118326 | — | target 0–101130 (101,131개), impactor 101131–118326 (17,196개) | Origin 색상 |
| `ProgenitorParticleIDs` | 0–118326 | — | ParticleID와 같은 범위 | 출처 추적 보조 |
| `Entropies` | 전부 0.0 | — | — | 사용하지 않음 |
| `Temperatures` | 없음 | — | — | **온도 색상 없음** |

`Header`/`Units`의 `Unit length in cgs (U_L)`를 우선 사용하고, 없으면 `Units` 그룹에서 읽는다.

## 4. 색상 모드

| 모드 | 실제 필드 | 스케일·범위 | 범례 | 주의 |
|---|---|---|---|---|
| A. MaterialID | `MaterialIDs` | 400/402 이산 색상 | 400 forsterite (mantle EOS), 402 Fe85Si15 (core EOS) | **MaterialID는 EOS 물질 ID이며 천체 기원이 아니다** |
| B. Density | `Densities` × 1e3 | log, 전역 3.08–12.30 g/cm³, min/max 슬라이더 | gradient + g/cm³ | 저밀도 잔해/고밀도 중심 구분 |
| C. Specific Internal Energy | `InternalEnergies` × 1e16 | 선형, 전역 1.12e10–9.51e10 erg/g, min/max 슬라이더 | gradient + erg/g | **온도가 아님** |
| D. Origin | `ParticleIDs` | 0 = target, 1 = impactor | target teal / impactor magenta | T4 빌더가 부여한 ID 범위 기준 |

### 4.1 MaterialID–EOS 매핑

T4-2 YAML의 EOS 키와 일치한다.

```text
400 → forsterite  (맨틀)
402 → Fe85Si15    (핵)
```

두 천체 모두 400/402를 보유한다. 따라서 MaterialID 색상만으로 target/impactor를 구분하지 않는다.

### 4.2 Density

- 물리 단위는 g/cm³다.
- 색상은 log scale이다. 범위 슬라이더로 저밀도 외곽과 고밀도 중심을 확대할 수 있다.
- 초기 행성 표면은 밀도가 비슷해 단색에 가깝고, 충돌 후 잔해가 퍼지면 밀도 차이가 드러난다.
- 밀도 색상은 실제 `Densities` 값만 사용하며, 온도·압력으로 해석하지 않는다.

### 4.3 Specific Internal Energy

- HDF5에 온도 필드가 없으므로 **Internal Energy를 온도라고 표시하지 않는다.**
- 라벨은 `Specific Internal Energy (erg/g)`이고, 범례에 "온도가 아닙니다"를 명시한다.
- EOS를 통한 온도 변환은 이번 v1에서 하지 않았다. 필요하면 별도 작업으로 EOS 관계와 단위를 먼저 검증해야 한다.

### 4.4 Origin

T4 빌더 `t4_build_combined_ic.py` 443–448행, 474행의 규칙을 근거로 한다.

```text
target    ParticleID 0..101130     101,131개
impactor  ParticleID 101131..118326  17,196개
```

- `ProgenitorParticleIDs`도 같은 범위를 가지며, 별도의 기원 플래그가 아니다.
- Origin 범례는 `/api/snapshot/meta`의 `origin_split`, `particle_id_range`로 동적으로 표시한다.
- 출처 추적이 불확실한 다른 실행에서는 이 모드를 그대로 일반화하지 않는다. `SWIFT_ORIGIN_SPLIT` 기본값은 101131이다.

## 5. 렌더링 변경

| 항목 | 기존 viewer | T5 v1 |
|---|---|---|
| 입자 객체 | 동일 geometry를 공유하는 `THREE.Points` 2개 | `THREE.Points` 1개 |
| 색상 | 파란 glow + 흰 core 고정 | 정점 색상, 실제 필드 기반 |
| 블렌딩 | `AdditiveBlending` | `NormalBlending` |
| 깊이 | `depthWrite: false` | `depthWrite: true` |
| 투명도 | glow 0.68 / core 0.96 | 불투명, `alphaTest 0.30` |
| 톤매핑 | ACES, exposure 1.18 | 입자는 `toneMapped: false`, 노출 슬라이더는 색상 스칼라 |
| 점 크기 | glow 0.16 / core 0.035 | 단일 크기 0.042 기본, 슬라이더 1–12 |
| 중앙 흰색 | 과노출 | 깊이 테스트로 표면 입자가 우선, 과노출 없음 |
| 카메라 | OrbitControls | 유지 |
| 재생·녹화 | 유지 | 유지 |

핵심 원인은 두 AdditiveBlending 레이어가 같은 좌표에 겹쳐 중앙이 포화된 것이다. v1은 **한 레이어 + 깊이 테스트 + 불투명 입자**로 바꿔, 카메라에서 가장 가까운 입자 표면이 보이게 했다. 이는 입자를 더 예쁘게 만드는 효과가 아니라, 실제 3D 분포를 가리는 누적 발광을 제거한 것이다.

## 6. UI 추가

- Color Mode 선택: MaterialID / Density / Specific Internal Energy / Origin
- Particle Size 슬라이더
- Brightness / Exposure 슬라이더
- Density 또는 Internal Energy 범위 min/max 슬라이더
- Material / Origin / Gradient 범례
- 현재 시뮬레이션 시간 `t = ... s · ... h`
- 현재 Snapshot 번호 `Snapshot n / 25`
- 시점 초기화 버튼
- 기존 재생·일시정지·시간 이동·재생 속도·녹화 유지

## 7. 클라우드 검증 결과

실제 T4-2 데이터 대신, 같은 필드명·단위·입자 수를 가진 모의 HDF5로 검증했다.

| 항목 | 결과 |
|---|---|
| 입자 수 | 118,327개 (target 101,131 / impactor 17,196) |
| MaterialID | 400: 82,843 / 402: 35,484 |
| Density | 2.88–12.61 g/cm³ |
| Internal Energy | 1.12e10–9.48e10 erg/g |
| 색상 모드 4종 | 모두 전환 정상 |
| JS 콘솔 오류 | 0 |
| 초기 로딩 | 약 0.8초 (클라우드, localhost) |
| rAF | 약 6 fps (headless SwiftShader, GPU 아님) |
| 기존 `/api/snapshot/<index>` | 정상 |
| 새 `/full`, `/meta` | 정상 |
| 레거시 폴백 | 서버 재시작 전에도 positions-only로 동작 |
| 패치된 실제 `app.py` | IC 라우트 포함 import OK, 라우트 10개 |
| 적용 스크립트 | 실제 `app.py` 복사본에서 PASS, 백업 생성 |

### 7.1 개선 전후

같은 모의 데이터 118,327개, 같은 카메라에서 비교했다.

![T5 before/after viewport](assets/T5_before_after_viewport.png)

- Before: 파란 glow + 흰 core의 AdditiveBlending으로 target이 흰 덩어리로 포화.
- After: MaterialID 색상과 깊이 테스트로 target/impactor 표면 입자가 보임.

추가 화면:

![T5 after material](assets/T5_after_material.png)

![T5 after density](assets/T5_after_density.png)

![T5 after origin](assets/T5_after_origin.png)

**주의:** 위 이미지는 클라우드 모의 데이터다. 실제 T4-2 스냅샷 화면은 WSL 적용·재시작 후 사용자가 캡처해야 한다.

## 8. WSL 적용 절차

### 8.1 적용 (서버 재시작 없음)

아래 명령은 `app.py`와 static 파일을 백업하고 새 파일로 교체한 뒤, `py_compile`과 `import app`만 검사한다. 서버는 건드리지 않는다.

```bash
cd /home/soulm && \
curl -fsSL -o /tmp/t5_apply_visualization.py \
  https://raw.githubusercontent.com/soul047/SWIFT_0/f8a9f20035d6e616fa3e5eb48b13fe4ae58b3284/GPT/scripts/t5_apply_visualization.py && \
echo "43a60a82749bcc28b2d629910110c9a73488952901536f46d61cbc9470529b46  /tmp/t5_apply_visualization.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /tmp/t5_apply_visualization.py --commit f8a9f20035d6e616fa3e5eb48b13fe4ae58b3284
```

성공 예상 출력:

```text
PASS | download backend_t5.py ...
PASS | download index.html ...
PASS | download app.js ...
PASS | download style_additions.css ...
BACKUP | .../app.py.bak_T5VIS_...
PATCHED | app.py T5 block inserted
PASS | py_compile app.py
PASS | import app
IMPORT OK
['/', '/api/ic/list', '/api/ic/particles/<body>', '/api/snapshot/<int:index>', '/api/snapshot/<int:index>/full', '/api/snapshot/meta', '/api/snapshots', '/health', '/ic', '/static/<path:filename>']
STATUS=PASS
server_restarted=False
restart_required=True
```

### 8.2 재시작 승인

적용 스크립트가 PASS하면 변경사항과 재시작 필요성을 보고하고 승인을 기다린다. 승인 전에는 서버를 재시작하지 않는다.

승인 후 재시작 명령(기존 T6 방식과 동일):

```bash
cd /home/soulm/SWIFT/universe_simulator && \
PID=$(ss -ltnp 'sport = :8765' | grep -oP 'pid=\K[0-9]+' | head -1) && \
echo "OLD_PID=$PID" && \
[ -n "$PID" ] && kill "$PID" && \
sleep 3 && \
SWIFT_SNAPSHOT_DIR=/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots \
SWIFT_SNAPSHOT_PATTERN='t4_impact_r99_box4_*.hdf5' \
SWIFT_SNAPSHOT_DT=3600 \
SWIFT_ORIGIN_SPLIT=101131 \
nohup /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python app.py \
  > /tmp/swift-viewer-8765-t5.log 2>&1 < /dev/null &
sleep 3
echo "NEW_PID=$(ss -ltnp 'sport = :8765' | grep -oP 'pid=\K[0-9]+' | head -1)"
curl -s http://127.0.0.1:8765/health
```

### 8.3 실제 데이터 검증

재시작 후:

```bash
cd /home/soulm && \
curl -fsSL -o /tmp/t5_verify_viewer.py \
  https://raw.githubusercontent.com/soul047/SWIFT_0/f8a9f20035d6e616fa3e5eb48b13fe4ae58b3284/GPT/scripts/t5_verify_viewer.py && \
echo "42e3bbb608b7c1823ca1fb0153642d63ea80f0cac0092a9436250e5758b4e463  /tmp/t5_verify_viewer.py" | sha256sum -c - && \
/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
  /tmp/t5_verify_viewer.py --base http://127.0.0.1:8765
```

검증 항목:

- 25개 스냅샷 전부 `/full` 응답
- snapshot 0/12/24 입자 수 118,327 / 118,220 / 117,418
- 기존 `/api/snapshot/<index>`와 새 `/full`의 좌표 allclose
- MaterialID 400/402, Origin 0/1
- snapshot 0 MaterialID 82,843/35,484, Origin 101,131/17,196
- 시간 단조 증가
- HDF5·YAML SHA-256 불변
- `temperature_available=false`, `entropy_available=false`

## 9. 실제 데이터 검증표 (재시작 후 채움)

| 항목 | 기대값 | 실제 | 판정 |
|---|---|---|---|
| 스냅샷 수 | 25 | — | — |
| snapshot 0 | 118,327 | — | — |
| snapshot 12 | 118,220 | — | — |
| snapshot 24 | 117,418 | — | — |
| 좌표 불변 | allclose 1e-6 | — | — |
| MaterialID | 400:82,843 / 402:35,484 | — | — |
| Origin | 0:101,131 / 1:17,196 | — | — |
| HDF5/YAML SHA | 5개 고정값 | — | — |
| 브라우저 4모드 | 정상 | — | — |
| 재생·녹화 | 정상 | — | — |

## 10. 한계와 불확실성

- T4-2는 **Scientific CONDITIONAL PASS**다. 이 시각화가 T4의 과학적 조건부 상태를 해소하지 않는다.
- 전후 이미지는 실제 T4-2가 아니라 같은 입자 수·필드·단위의 **모의 데이터**다. 실제 화면은 WSL 적용 후 확인해야 한다.
- headless SwiftShader rAF 6 fps는 GPU 성능이 아니다. 실제 WSL GPU/브라우저에서 재생 성능을 확인해야 한다.
- MaterialID는 EOS 물질 ID이며 천체 기원이 아니다.
- 온도 필드가 없으므로 Internal Energy를 온도로 표시하지 않는다. EOS 온도 변환은 하지 않았다.
- Entropies가 전부 0.0이라 색상 모드로 사용하지 않는다.
- 120,000개 초과 시 `np.linspace` 샘플링을 유지한다. T4-2는 최대 118,327개로 샘플링이 발생하지 않는다.
- `/full` 응답은 base64 배열 약 4.4 MB다. localhost에서는 빠르지만, 원격 접속이면 추가 최적화가 필요할 수 있다.
- `Header/Time`이 없으면 `index × 3600 s`를 사용한다. T4-2 YAML의 `delta_time=3600`과 일치한다.
- 충돌 후 잔해 원반·새 천체 형성이라고 단정하지 않는다. 화면은 실제 입자 분포만 보여준다.

## 11. Git

- 커밋: `f8a9f20035d6e616fa3e5eb48b13fe4ae58b3284`
- 주요 파일: `GPT/viewer/t5/*`, `GPT/scripts/t5_apply_visualization.py`, `GPT/scripts/t5_verify_viewer.py`, 이 문서, `GPT/docs/assets/T5_*.png`
- 기존 사용자 변경 파일(`DemoImpact/plot_snapshots.py` 및 백업, `DemoImpactRun2/3/4`)은 커밋하지 않는다.

## 12. 다음 단계

1. 사용자가 8.1 적용 명령을 실행하고 출력을 보낸다.
2. Manus가 변경사항·백업·재시작 필요성을 보고한다.
3. 사용자 승인 후 8.2 재시작.
4. 8.3 실제 데이터 검증 + 브라우저 4모드·재생·녹화 확인.
5. 실제 T4-2 전후 스크린샷을 이 문서에 추가한다.
6. 그 다음 T7 MP4 또는 추가 시각화 v2를 결정한다.
