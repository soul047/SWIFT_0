# T8 Phase 2/3 10개 우선 검토 — 구현·시험·잔여 위험

작성: 2026-12-12 (KST)  
대상: `GPT/scripts/t8/`에 통합할 Phase 2/3 구현 후보  
전제: Phase 2 **13/13 PASS**, Phase 3 **17/17 PASS**, Safety **16/16 PASS**, 실행 합계 **46/46 PASS**. T24는 별도 **33/33 MATCH**.  
주의: 이 문서는 코드 수정안과 판정을 제시하지만, 실제 WSL 운영 코드 적용·Registry 생성·SWIFT 실행은 승인 전 수행하지 않는다.

> **2026-12-12 보완 후 고지:** 1절 표의 1번은 현재 PASS로 갱신했고, 2·3·4·6·7·8·10번은 보완 전 판정을 보존한 것이다. 최신 종합 판정은 3절 표를 따른다. `quarantined`는 schema와 코드에 반영됐고, path guard는 output/input 역할 분리와 YAML command binding을 포함한다. 다만 WSL ext4, last-good 한 revision 손실, T14 outbox/Supabase, 실제 Host Profile은 여전히 별도 Gate다.

## 1. 판정 요약

| # | 검토 항목 | 현재 판정 | 핵심 결론 | 다음 Gate |
|---:|---|---|---|---|
| 1 | `quarantined` enum 불일치 | **PASS (Sandbox)** | schema/code enum 일치, T31/schema validation PASS | 외부 jsonschema CI, WSL 재시험 |
| 2 | last-good revision 복구 | **PARTIAL** | last-good은 한 revision 이전. T20은 손실 시나리오를 시험하지 않음 | 복구 정책 결정 |
| 3 | early failure manifest | **OPEN** | 입력 복사 실패 시 validator-PASS 보장 없음 | 조기 실패 정책 결정 |
| 4 | binary symlink/TOCTOU | **PARTIAL** | 검증과 `Popen` 사이 창이 남음. 사후 탐지 수준 | 실행 방식 결정 |
| 5 | 동시 실행·원자적 예약 | **PASS (단일 호스트)** | 전역 flock + O_EXCL + mkdir + per-RUN lock | WSL ext4 재시험 |
| 6 | 다중 PC 전역 RUN_ID 고유성 | **OPEN** | 로컬 Registry만으로는 미해결 | T14 또는 host prefix |
| 7 | Durable Local Outbox | **OPEN** | T8 패키지에 구현 없음 | T14 범위 확정 |
| 8 | Supabase 장애·재동기화 | **OPEN** | T8 패키지에 구현 없음 | T14 범위 확정 |
| 9 | 기존 실행 폴더 재사용 차단 | **PASS** | `exists()` 거부 + `mkdir(exist_ok=False)` + `--force` 거부 | WSL ext4 재시험 |
| 10 | PC별 경로·하드웨어 프로파일 | **OPEN** | 경로가 코드에 고정. profile 계층 없음 | T11 설계 |

**총평:** T8의 로컬 단일 호스트 실행 안전은 상당 부분 구현됐다. 그러나 “외부 schema와의 일관성”, “한 revision 손실 복구”, “조기 실패 증거의 validator 보장”, “binary 실행 원자성”, “다중 PC/중앙 장부/outbox”는 아직 T8 완료를 막는 실질적 Gate다. T8은 OPEN을 유지한다.

## 2. 항목별 검토

### 2.1 `quarantined` enum 불일치 — PASS (Sandbox)

**현재 구현**

- `T8_REGISTRY_SCHEMA.json`의 `data_status` enum에 `intact`, `intact_unverified`, `partial`, `lost`, `quarantined`, `unknown`이 모두 있다.
- `t8_common3.py`의 `DATA_STATUSES`와 `t8_registry.py`의 `mark_quarantined()`가 같은 enum을 사용한다.
- T31은 `mark_quarantined()`와 Registry 기록을 PASS로 판정했고, schema validation도 PASS했다.

**남은 위험**

외부 도구·CI·Supabase 적재 전 validator가 실제로 `T8_REGISTRY_SCHEMA.json`을 사용하는 시험은 아직 없다. 코드 내부 validator와 schema file이 일치해도, 외부 `jsonschema` 구현의 draft/format 해석 차이는 별도 Gate다.

**권고**

외부 `jsonschema` 기반 CI 검증을 WSL/운영 전 Gate에 추가한다. schema 수정은 완료됐으므로, 이 항목은 “외부 validator 미시험”만 남는다.

**결정권자/Gate:** T8 설계 승인자. WSL ext4 재시험 및 외부 jsonschema CI.

### 2.2 last-good revision 복구 — PARTIAL

**현재 구현**

- `RegistryStore.save()`는 새 Registry를 쓰기 전에 현재 Registry를 `RUN_REGISTRY.json.last-good`으로 복사한다.
- 따라서 last-good은 항상 **한 revision 이전**이다.
- `_recover()`는 last-good을 복원한 뒤 `registry_recovered` 이벤트를 덧붙이지만, `save()`를 호출하지 않고 revision을 증가시키지 않는다. `last_known_good_sha256`도 갱신하지 않는다.

**시험 증거**

- T20은 현재 Registry와 같은 revision을 last-good으로 복사한 fixture를 사용한다. 즉 “last-good이 한 revision 뒤”인 실제 조건을 재현하지 않는다.
- T20은 복구 이벤트가 기록되는지는 확인하지만, “마지막 성공 revision이 손실됐을 때 복구본이 새 revision으로 승격되는가”는 확인하지 않는다.

**결함·위험**

1. 마지막 `save()` 직후 current가 손상되고 last-good이 한 revision 이전이면, **최신 성공 revision 1개가 손실**된다.
2. `_recover()`가 revision을 증가시키지 않으므로 복구본의 내용과 revision/해시가 불일치할 수 있다. `last_known_good_sha256`이 복구본을 가리키지 않을 수 있다.
3. `planned/<run_id>.json`이 2차 중복 방지 인덱스 역할을 하지만, 이것이 “손실된 revision의 RUN_ID를 복구한다”는 시험은 없다.

**권고**

두 정책 중 하나를 명시적으로 선택한다.

- **A안 (권고):** last-good을 “마지막 검증 성공본”으로 재정의한다. 새 Registry 검증 성공 후 last-good도 새 파일로 갱신하고, 직전 파일은 `.prev`로 보존한다. 복구 시 revision+1, `last_known_good_sha256` 갱신, `registry_recovered` 이벤트를 append한다.
- **B안:** 현 “교체 전” 의미를 유지하되, `planned/<run_id>.json`을 2차 source of truth로 명시하고, 복구 시 current revision+1 및 해시 갱신을 수행한다.

어느 쪽이든 T20에 “current 손상 + last-good 한 revision 뒤” fixture를 추가한다.

**결정권자/Gate:** T8 설계 승인자. T20 확장 후 WSL ext4 재시험.

### 2.3 early failure manifest 정책 — OPEN

**현재 구현**

- `t8_run_guard.py`의 `_write_early_failure()`는 입력 복사 실패 시 `copied or normalized`를 `build_failed()`에 넘긴다.
- 복사가 하나도 되지 않았으면 normalized의 source basename이 들어간다.
- `t8_manifest.py`의 `_check_inputs()`는 YAML/combined HDF5가 RUN_DIR 안에 실제 존재하고 SHA가 맞아야 PASS한다.

**시험 증거**

- T19는 실행 후 failed manifest를 복사한 fixture를 검증한다. “입력 복사 자체가 실패한 조기 종료” 경로를 시험하지 않는다.
- 따라서 조기 실패 manifest가 schema/validator를 통과하는지에 대한 증거가 없다.

**결함·위험**

조기 입력 복사 실패 manifest는 증거로 남지만, `inputs.yaml.path`가 RUN_DIR에 없는 source basename이 되어 validator가 FAIL할 수 있다. “실패 증거를 남겼다”와 “실패 증거가 검증 가능하다”가 다르다.

**권고**

세 정책 중 하나를 선택한다.

- **A안 (권고):** `manifest_scope="early_failure"`를 신설하고, `failure.stage="pre_exec"`, `inputs.copy_status`, source absolute path + SHA를 기록한다. `_check_inputs()`는 이 scope에서 source path 존재와 SHA를 검증하되 RUN_DIR 내부 존재를 요구하지 않는다.
- **B안:** `INPUT_COPY_FAILED`일 때만 source-path 입력을 허용하는 validator 예외를 둔다.
- **C안:** 조기 실패에는 failed manifest를 만들지 않고, RUN_DIR + `run.log` + reservation만 증거로 남긴다. 대신 Registry에 `failure.code=INPUT_COPY_FAILED`를 기록한다.

A/B안은 schema와 validator를 함께 바꿔야 한다. C안은 가장 단순하지만 증거 구조가 약해진다.

**결정권자/Gate:** T8 설계 승인자. schema 수정 후 T19 확장.

### 2.4 binary symlink/TOCTOU — PARTIAL

**현재 구현**

- `t8_run_guard.py`의 `verify_inputs()`는 binary symlink를 realpath로 해석하고 SHA를 검증한다.
- `cmd_run()`은 pre-exec SHA를 검증한다.
- `_execute()`는 `subprocess.Popen([str(binary), ...])`에 symlink path를 넘긴다.
- `_execute()`는 로그에 `sha256_file(binary.resolve())`를 기록하지만, 그 검증과 `Popen` 사이 창을 원자적으로 막지 못한다.
- 실행 후 `binary_after` SHA를 비교해 사후 탐지한다.

**시험 증거**

- T30은 2초 지연으로 before-start 변경을 잡는다. 즉 “실행 전에 바뀌면 탐지”는 PASS다.
- “검증 직후, `Popen` 직전에 바뀌었다가 실행 후 원복”하는 TOCTOU는 시험하지 않는다.

**결함·위험**

검증과 exec 사이에 symlink target을 바꾸면 다른 binary가 실행될 수 있다. 실행 후 SHA 비교는 사후 탐지일 뿐이며, 대상이 원래대로 되돌아가면 회피 가능하다.

**권고**

- **A안 (권고):** binary를 RUN_DIR/inputs에 복사하고, 복사본의 SHA를 검증한 뒤 그 복사본을 실행한다. 가장 단순하고 WSL ext4에서도 이식성이 높다.
- **B안:** 검증한 file descriptor를 `fexecve` 또는 `/proc/self/fd/<fd>`로 exec한다. Linux 전용이며 WSL에서 시험 필요.
- **C안:** binary parent directory와 file에 대한 write 권한을 제거하고, root-owned immutable path를 전제한다. 운영 복잡도가 높다.

A안은 binary 사본이 RUN_DIR에 추가되므로 manifest inputs에 “executed_binary”와 “source_binary”를 분리 기록해야 한다.

**결정권자/Gate:** T8 설계 승인자. T30 확장 후 WSL ext4 재시험.

### 2.5 동시 실행·원자적 RUN_ID 예약 — PASS (단일 호스트)

**현재 구현**

- 전역 `flock`으로 Registry 전체를 직렬화한다.
- `planned/<run_id>.json`을 `O_EXCL`로 생성한다.
- RUN_DIR은 `os.mkdir(exist_ok=False)`로 만든다.
- per-RUN lock을 `O_EXCL`로 만든다.
- `--force`, `-f`, `--force=...`, `--allow-empty-existing`는 거부한다.

**시험 증거**

- T14: 동시 2건 중 1건만 예약 성공, 1건 duplicate. PASS.
- T25: 4 writers가 revision +4, lost update 0. PASS.
- T32: lock timeout. PASS.
- T02/T04/T05/T13/T23: 기존/빈 RUN_DIR, running/completed 재사용, force 거부. PASS.

**결함·위험**

단일 호스트·단일 로컬 Registry에서는 원자적이다. 그러나 전역 lock은 `fcntl.flock` 기반이므로 NFS/다중 호스트에서 전역성을 보장하지 않는다. WSL ext4에서의 `flock`, `O_EXCL`, `mkdir` 의미론은 아직 실증되지 않았다.

**권고**

현 구조를 유지한다. WSL ext4에서 T14/T25/T32를 재실행하고, “단일 WSL 호스트” 전제를 문서에 명시한다. 다중 PC는 2.6/2.8에서 별도로 해결한다.

**결정권자/Gate:** T8/WSL Gate. 실제 Registry 생성 전.

### 2.6 다중 PC 전역 RUN_ID 고유성 — OPEN

**현재 구현**

- RUN_ID 정규식: `^swift0-(ic|settle|impact|analysis)-[0-9]{8}-[0-9]{2}(_(target|impactor|combined))?$`.
- 2자리 순번만 사용한다.
- Registry는 로컬 파일이다.
- reservation에 `host`를 기록하지만 RUN_ID namespace에는 host가 없다.

**시험 증거**

- 단일 호스트 T14/T25는 PASS.
- 다중 PC 충돌 시험은 없다.

**결함·위험**

두 PC가 같은 날짜·같은 stage·같은 2자리 순번을 생성하면 RUN_ID가 충돌한다. 로컬 Registry만으로는 전역 고유성을 보장할 수 없다. `host`는 기록만 되고 uniqueness key가 아니다.

**권고**

- **A안 (오프라인 우선):** RUN_ID에 PC short ID를 포함한다. 예: `swift0-impact-<pc>-YYYYMMDD-NN`. 로컬 namespace만으로 충돌을 막는다.
- **B안 (중앙 우선):** T14 Supabase에 unique reservation을 두고, 로컬은 optimistic reservation + sync로 동작한다. 오프라인에서는 A안 namespace를 사용한다.
- **C안:** UUID/ULID를 RUN_ID에 넣는다. 사람이 읽기 어렵고 기존 정규식·문서와 충돌한다.

T8은 A안의 형식만 먼저 고정하고, T14에서 B안을 추가하는 것이 현실적이다.

**결정권자/Gate:** T8/T14 설계 승인자. 실제 다중 PC 운용 전.

### 2.7 Durable Local Outbox — OPEN

**현재 구현**

- T8 Phase 3 패키지에 outbox 구현이 없다.
- `grep` 결과 outbox/Supabase 관련 코드 0건. 설계 문서에만 언급된다.
- Phase 3는 Registry와 manifest까지만 다룬다.

**시험 증거**

- 없음. T8 46/46 시험에 outbox 항목이 없다.

**결함·위험**

Supabase 장애 시 이벤트를 잃지 않고 재동기화하려면 durable local outbox가 필요하다. 현재는 local Registry/manifest가 source of truth이지만, “중앙 장부로 보낼 이벤트”의 durable queue가 없다.

**권고**

T8에서 outbox를 만들지 말고 T14로 분리한다. 대신 T8은 outbox가 참조할 **event contract**만 정의한다.

- `event_id` (UUID/ULID), `run_id`, `attempt_id`, `event_type`, `occurred_utc`, `payload`, `idempotency_key`.
- Append-only JSONL, `fsync`, atomic append, 재시작 후 replay.
- T14에서 Supabase sync, retry/backoff, dead-letter, resync test.

**결정권자/Gate:** T14 설계 승인자. T8은 contract만 고정.

### 2.8 Supabase 장애·재동기화 — OPEN

**현재 구현**

- T8 패키지에 Supabase client, retry, resync 코드가 없다.
- Supabase project/schema도 생성되지 않았다.

**시험 증거**

- 없음.

**결함·위험**

T8 로컬 실행은 DB 장애와 무관하게 동작해야 하지만, 중앙 장부와의 일관성·재동기화는 아직 설계·시험되지 않았다. T14 없이 T8을 “완료”로 표시하면 운영 장부가 비는 구간이 생긴다.

**권고**

T14 범위로 분리한다. T8의 완료 조건은 “로컬 Registry/manifest/outbox contract가 DB 없이도 유효”로 제한한다. T14에서 다음을 시험한다.

- DB down 상태에서 run 완료, outbox durable.
- DB 복구 후 idempotent replay, 중복 0.
- partial write/transaction rollback.
- RLS/secret redaction.

**결정권자/Gate:** T14. T8 완료 판정에서 Supabase 연동을 필수로 넣지 않는다.

### 2.9 기존 실행 폴더 재사용 차단 — PASS

**현재 구현**

- `cmd_run()`은 `run_dir.exists()`이면 거부한다. 빈 디렉터리도 거부한다.
- `run_dir.is_symlink()`이면 거부한다.
- `os.mkdir(exist_ok=False)`로 최종 원자적 생성을 보장한다.
- `--force`, `-f`, `--force=...`, `--allow-empty-existing`는 parser 이전에 거부한다.

**시험 증거**

- T02: 기존 RUN_DIR 거부. PASS.
- T04: running RUN 재사용 거부. PASS.
- T05: completed RUN 재사용 거부. PASS.
- T13: 빈 기존 RUN_DIR 거부. PASS.
- T23: force 계열 거부. PASS.

**결함·위험**

Sandbox 일반 FS에서는 PASS. WSL ext4에서 `mkdir`, symlink, permission 의미론은 아직 재시험되지 않았다. Windows DrvFS는 T8 범위가 아니며 T13에서 다룬다.

**권고**

현 구현을 유지한다. WSL ext4에서 T02/T04/T05/T13/T23을 재실행한다. 실제 RUN_DIR은 만들지 않고 fixture/temp 경로만 사용한다.

**결정권자/Gate:** T8/WSL Gate. 실제 Registry 생성 전.

### 2.10 PC별 경로·하드웨어 프로파일 — OPEN

**현재 구현**

- 코드에는 `host`, `environment`(host/user/platform/python/swift_version)만 기록한다.
- `RUNS_ROOT`는 env로 바꿀 수 있지만, Registry path·lock path·schema path가 코드에 고정되어 있다.
- PC별 hardware profile, filesystem profile, path mapping이 없다.

**시험 증거**

- T11은 profile 문서화 범위이며 T8 46/46에 포함되지 않는다.
- Sandbox 단일 환경만 시험했다.

**결함·위험**

PC마다 WSL distro, mount, D: path, free space, CPU/RAM, filesystem이 다르면 동일한 config로는 재현성이 깨진다. 경로가 코드에 고정되어 있으면 이식 시 수정이 필요하다.

**권고**

T11에서 다음을 설계한다.

- `T8_PROFILE_ID`, `T8_RUNS_ROOT`, `T8_REGISTRY_PATH`, `T8_LOCK_ROOT` 설정 계층.
- profile JSON: host, OS/WSL version, filesystem type, mount options, CPU/RAM, free-space threshold, Swift build path.
- manifest/registry에 `profile_id`와 `environment_fingerprint` 기록.
- 경로 우선순위: CLI > env > profile > default. Default는 Sandbox 전용으로 명시.

T8 코드에는 `profile_id`를 기록할 필드만 준비하고, 실제 profile schema는 T11에서 확정한다.

**결정권자/Gate:** T11 설계 승인자. 실제 WSL 운용 전.

## 3. T8 완료 전 최소 조치 순서

1. **[완료]** `T8_REGISTRY_SCHEMA.json`에 `quarantined` 추가 + schema validation test.
2. last-good 정책 결정 + T20 “한 revision 손실” fixture 추가.
3. early failure manifest 정책 결정 + T19 확장.
4. binary symlink TOCTOU 대책 결정 + T30 확장.
5. WSL ext4에서 T14/T20/T25/T30/T31 재실행.
6. O-01 실제 Registry/RUNS_ROOT bootstrap 승인.
7. T14에서 outbox/Supabase contract와 장애·재동기화 시험.
8. T11에서 PC profile/path 계층 확정.

1–6이 T8 완료의 최소 Gate다. 7–8은 T8과 병행하되, T8 완료를 T14/T11 전체 완료와 동일시하지 않는다.

## 4. 반증 가능성과 예상 반론

**“46/46 PASS인데 왜 T8이 OPEN인가?”**  
46/46은 Sandbox의 단일 호스트 시험이다. schema file, last-good 한 revision 손실, early failure validator, binary TOCTOU, WSL ext4는 시험 범위 밖이거나 부정 시나리오가 빠져 있다. PASS 수는 “시험한 것”의 수이지 “시험하지 않은 것”의 보증이 아니다.

**“quarantined는 코드가 저장하니 schema는 문서일 뿐 아닌가?”**  
외부 validator/CI/Supabase 적재가 schema file을 사용하면 실제 거부가 발생한다. 코드 내부 enum과 schema file이 다르면 “단일 계약”이 아니다.

**“last-good이 한 revision 이전이어도 planned JSON이 있으니 괜찮지 않은가?”**  
planned JSON은 예약 중복 방지에는 유효하지만, 마지막 성공 revision의 전체 상태(다른 run의 상태 전이 포함)를 복원한다는 시험은 없다. 한 revision 손실을 허용할지, 복구본을 새 revision으로 승격할지 명시해야 한다.

**“binary는 SHA 검증 후 실행하니 충분하지 않은가?”**  
검증과 exec 사이에 target이 바뀌는 TOCTOU는 사후 SHA 비교로 잡지 못할 수 있다. 특히 대상이 실행 후 원복되면 탐지가 어렵다. 복사 실행 또는 fd exec가 필요하다.

**“T8에서 outbox를 만들지 않으면 T8이 미완성 아닌가?”**  
T8의 로컬 실행 안전과 T14의 중앙 장부는 분리하는 것이 맞다. 다만 T8이 outbox event contract를 고정하지 않으면 T14에서 재작업이 생긴다. T8 완료 조건에 contract만 포함하고 구현은 T14로 넘긴다.

## 3. 2026-12-12 보완 후 판정

| # | 항목 | 보완 전 | 보완 후 | 근거 | 남은 Gate |
|---:|---|---|---|---|---|
| 1 | `quarantined` enum | PARTIAL | **PASS (Sandbox)** | schema/code enum 일치, S12 | 외부 jsonschema CI |
| 2 | last-good revision | PARTIAL | **OPEN 유지** | 정책 미결 | T20 확장, T14 |
| 3 | early failure manifest | OPEN | **PASS (Sandbox)** | S09, `manifest_scope=early_failure` | WSL 재시험 |
| 4 | binary symlink/TOCTOU | PARTIAL | **PASS (Sandbox)** | S10/S11, T30, fd exec | WSL ext4 |
| 5 | 동시 실행·원자적 예약 | PASS | **PASS 유지** | T14/T25/T32 | WSL 재시험 |
| 6 | 다중 PC 전역 RUN_ID | OPEN | **계약 정의** | `T8_MULTI_PC_CONTRACT.md`, host profile schema | T14 schema |
| 7 | Durable Local Outbox | OPEN | **계약 정의** | event contract | T14 구현 |
| 8 | Supabase 장애·재동기화 | OPEN | **T14 분리** | 계약 | T14 |
| 9 | 기존 RUN_DIR 재사용 차단 | PASS | **PASS 유지** | T02/T04/T05/T13/T23 | WSL 재시험 |
| 10 | PC별 profile | OPEN | **계약 정의** | `T8_MULTI_PC_CONTRACT.md` | 실제 profile 생성 |

### 3.1 경로 우회 방어

`t8_pathguard.py`는 YAML의 path-like scalar와 command argv를 검사한다. 절대경로가 RUN_DIR 밖이면 `PATH_OUTSIDE_RUN_DIR`, `..`면 `PATH_TRAVERSAL`, symlink면 `PATH_SYMLINK_ESCAPE`, 기존 RUN_DIR 참조면 `PATH_EXISTING_RUN_DIR`로 거부한다. Windows drive path는 `PATH_WINDOWS_DRIVE_UNSUPPORTED`다. reserve/run 전과 input copy 후 두 번 검증한다.

2026-12-12 후속 수정에서 path guard는 YAML path를 **input role**, **output role**, **neutral role**로 분리했다. output role은 새 RUN_DIR 내부에만 허용하고, allowed input과 같은 realpath를 가리키면 `PATH_OUTPUT_OVERLAPS_INPUT`으로 거부한다. input role은 verified source input 또는 RUN_DIR 내부 복사본만 허용하며, EoS table·`InitialConditions.file_name` 같은 읽기 전용 외부 입력을 포함한다. 또한 `.yml`/`.yaml` positional command arg를 검사해 검증된 YAML과 정확히 일치하지 않으면 `PATH_COMMAND_YAML_MISMATCH`로 거부하고, input copy 후 복사 YAML 기준으로 다시 검증한다.

한계는 YAML parser가 완전한 YAML이 아니라는 점이다. inline mapping은 fail-closed로 거부하고, path-like key/value만 검사한다. 실제 SWIFT YAML에서 false positive가 나오면 key hint를 조정하되, 검사를 끄지 않는다.

### 3.2 Timeout/Kill

`--timeout` 기본값은 `None`이다. `--kill-on-timeout`이 없으면 timeout 도달 시 `timeout_no_kill` event만 남기고 process를 유지한다. `--kill-on-timeout`이 있으면 SIGTERM→grace→SIGKILL 후 exit 124와 `TIMEOUT` failure를 기록한다. `suspected_stall`은 별도 진단이며 자동 kill/restart하지 않는다.

### 3.3 Binary identity

binary를 `O_RDONLY`로 열고 fd의 SHA와 `st_dev/st_ino/size/mtime_ns`를 확인한 뒤 `/proc/self/fd/N`으로 exec한다. 실행 후 path identity가 달라지면 `BINARY_CHANGED`를 기록한다. 경로 swap이 child 실행을 바꾸지 못한다는 것은 S11에서 확인했다.

### 3.4 남은 T8 Gate

- WSL ext4에서 Phase 2/3/safety 및 T14/T20/T25/T30 재실행.
- last-good revision 정책 결정.
- T14 outbox/Supabase schema와 실제 동기화 시험.
- 실제 Host Profile 생성, O-01 Registry/RUNS_ROOT bootstrap 승인.
- T8 완료 선언과 master push는 별도 승인.
