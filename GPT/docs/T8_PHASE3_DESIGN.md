# T8 Phase 3 설계서: 원자적 RUN 생성·상태별 Manifest·Registry

- 작성: Manus
- 작성일: 2026-12-03 (KST)
- 상태: **설계 확정안. 실제 구현·실행·Manifest 생성·Registry 생성·Git commit/push 없음.**
- 기준 문서: `T8_PHASE0_PLAN.md`, `T8_RUN_ID_REGISTRY.md`, `T4-1_OVERWRITE_INCIDENT_REPORT.md`, Phase 2 `PHASE2_REPORT.md`
- 관련 스키마: `GPT/scripts/t8/schemas/T8_MANIFEST_SCHEMA.json`, `GPT/scripts/t8/schemas/T8_REGISTRY_SCHEMA.json`
- 관련 시험: `T8_PHASE3_TEST_PLAN.md`
- 미결정 대장: `T8_OPEN_DECISIONS.md` (2026-12-12 정정: 이전 표기 `OPEN_DECISIONS.md`)

## 1. 결론 요약

Phase 3의 핵심은 **검사와 생성을 분리하지 않는 것**이다. Preflight는 사전 검증일 뿐이며, 최종 중복 방지는 다음 세 단계가 담당한다.

1. Registry lock 안에서 RUN_ID 예약과 중복 검사를 원자적으로 수행한다.
2. `os.mkdir(..., exist_ok=False)`로 RUN_DIR을 원자적으로 만든다. 이미 존재하면 빈 디렉터리라도 거부한다.
3. 같은 RUN_ID의 per-RUN lock을 `O_CREAT|O_EXCL`로 잡고, `run_manifest.json`을 `running`으로 원자적 생성한 뒤에만 SWIFT를 시작한다.

기존 RUN_DIR은 **읽기 전용 증거**다. 새 실행은 `RUNS_ROOT/<run_id>`에만 만들고, 기존 `DemoImpactRun3`·`DemoImpactRun4`를 재사용하지 않는다. `--force`, 빈 디렉터리 재사용, 완료 RUN 재사용은 모두 금지한다.

| 항목 | 공식 결정 |
|---|---|
| Registry 위치 | `PROJECT_ROOT/GPT/registry/RUN_REGISTRY.json` |
| Registry lock | `PROJECT_ROOT/GPT/registry/RUN_REGISTRY.lock` |
| Registry last-known-good | `PROJECT_ROOT/GPT/registry/RUN_REGISTRY.json.last-good` |
| planned 예약 기록 | `PROJECT_ROOT/GPT/registry/planned/<run_id>.json` |
| RUN별 lock | `PROJECT_ROOT/GPT/registry/locks/<run_id>.lock` |
| 신규 RUN_DIR | `RUNS_ROOT/<run_id>` (WSL 운영 기본 `RUNS_ROOT=/home/soulm/SWIFT/runs`; Sandbox 시험은 `T8_PHASE3_SCRATCH` 아래 임시 root) |
| Manifest | `<RUN_DIR>/run_manifest.json` |
| SHA 목록 | `<RUN_DIR>/SHA256SUMS` |
| 기존 RUN_DIR | 이름 변경·이동·삭제·덮어쓰기 금지. Registry에는 legacy로 등록 |

`PROJECT_ROOT`는 저장소 루트이며, 문서 안에서는 상대경로로 쓴다. `RUNS_ROOT`는 환경변수 `T8_RUNS_ROOT`로 바꿀 수 있지만, Phase 3 첫 구현에서는 기본값 하나만 허용한다. 이 기본값은 **WSL 운영 경로**이며, Sandbox 시험은 `T8_PHASE3_SCRATCH` 아래 임시 root를 사용한다. PC별 경로는 `T8_HOST_PROFILE_SCHEMA.json`의 Host Profile로 분리하고, 시험 코드에 사용자명·호스트명을 하드코딩하지 않는다.

## 2. A. RUN_ID Registry 설계

### 2.1 공식 파일과 Schema

Registry는 **사람이 읽는 JSON 장부**이면서 **기계가 검사하는 중복 방지 인덱스**다. `T8_REGISTRY_SCHEMA.json`은 다음을 강제한다.

- 최상위 필수 필드: `schema_version`, `revision`, `updated_utc`, `last_known_good_sha256`, `runs`
- 각 RUN 필수 필드: `run_id`, `aliases`, `stage`, `body`, `legacy_dir`, `current_dir_content`, `run_dir`, `execution_status`, `data_status`, `scientific_verdict`, `manifest_scope`, `manifest_path`, `manifest_sha256`, `sha256sums_path`, `created_utc`, `status_history`
- `run_id` 정규식: `^swift0-(ic|settle|impact|analysis)-[0-9]{8}-[0-9]{2}(_(target|impactor|combined))?$`
- `manifest_scope`: `planned_reservation`, `run_dir`, `legacy`, `null`
- `execution_status`: `planned`, `running`, `completed`, `failed`, `aborted`, `quarantined`, `unknown`
- `data_status`: `intact`, `intact_unverified`, `partial`, `lost`, `unknown`
- `scientific_verdict`: T4-1 FAIL, T4-2 CONDITIONAL PASS, T10 PASS, 신규 `unverified`, 비판정 `not_applicable`

JSON Schema는 **레코드 간 중복**을 표현할 수 없다. 따라서 다음은 Schema가 아니라 validator가 강제한다.

- `run_id`는 Registry 전체에서 정확히 1회만 존재한다.
- `aliases`는 다른 RUN의 `run_id` 또는 alias와 겹치지 않는다.
- `legacy-impact-run2` 같은 legacy placeholder는 canonical `swift0-*`와 별도 namespace로 취급하되, canonical ID로 승격하지 않는다.

**Git 추적 주의:** 현재 저장소의 `.gitignore:427`이 `*.json`을 무시하므로 `T8_MANIFEST_SCHEMA.json`과 `T8_REGISTRY_SCHEMA.json`은 파일이 존재해도 Git 미추적 상태다. Phase 3 커밋 시 `git add -f GPT/scripts/t8/schemas/T8_MANIFEST_SCHEMA.json GPT/scripts/t8/schemas/T8_REGISTRY_SCHEMA.json`을 사용하거나, 별도 승인 후 `.gitignore`에 명시적 예외를 추가한다. 이번 설계 단계에서는 `.gitignore`를 수정하지 않는다.

### 2.2 Registry 갱신 절차

Registry 쓰기는 전부 다음 순서를 따른다. **락 없이 Registry를 쓰는 코드는 Phase 3에서 허용하지 않는다.**

```text
1. open(RUN_REGISTRY.lock, O_CREAT|O_RDWR, 0o600)
2. fcntl.flock(fd, LOCK_EX)                 # 동시 writer 직렬화
3. Registry 읽기
   - 없음: 최초 1회만 빈 Registry 생성 (별도 부트스트랩 승인)
   - JSON 오류/스키마 오류: corrupt 격리 후 last-good 복구
   - last-good도 없음: fail closed, 새 RUN 생성 금지
4. run_id/alias 중복 검사
5. 후보 JSON 생성 (revision + 1)
6. tmp 파일 쓰기 + fsync
7. 현재 Registry를 last-good으로 원자 교체
8. tmp를 os.replace로 Registry에 교체
9. 디렉터리 fsync
10. flock 해제
```

`revision`은 **성공한 Registry 교체마다 1 증가**한다. `updated_utc`는 교체 시각이다. `last_known_good_sha256`은 마지막으로 검증된 Registry 파일의 SHA-256이며, 새 파일을 교체하기 전에 계산한다. 교체 후 새 파일의 SHA는 다음 갱신에서 last-good이 된다.

### 2.3 동시 접근과 예약

- **전역 Registry lock**: 모든 Registry writer가 공유한다. Preflight의 중복 검사만으로는 부족하므로, 예약 시점에도 이 lock을 잡는다.
- **per-RUN lock**: 같은 RUN_ID를 두 프로세스가 동시에 만들지 못하게 한다. 전역 lock과 별개로 유지한다.
- **예약 순서**: 전역 lock → planned 예약 기록 → per-RUN lock → `mkdir` → running manifest → Registry running 갱신.
- **Reader**: Registry를 읽는 분석 도구는 lock을 잡지 않아도 되지만, 읽은 `revision`과 파일 SHA를 기록해야 한다. 쓰기 중인 tmp 파일은 읽지 않는다.

### 2.4 손상 복구 정책

| 상황 | 처리 | 데이터 보존 |
|---|---|---|
| JSON parse 실패 | `RUN_REGISTRY.corrupt.<UTC>.json`으로 rename, last-good 복원 | 손상 원본 보존 |
| Schema 검증 실패 | 동일. 복원 후 validator 재검증 | 손상 원본 보존 |
| `revision` 감소/중복 | 자동 수정 금지. fail closed | 현재 파일 보존 |
| last-good 없음 | 빈 Registry로 **자동 초기화 금지** | 모든 파일 보존 |
| 복원 성공 | `status_history`에 `registry_recovered` 기록 | corrupt 파일 보존 |
| 복원 실패 | 새 RUN 생성 중단. 수동 복구 안내 | 아무것도 삭제하지 않음 |

빈 Registry 자동 생성은 **최초 부트스트랩 승인**에서만 허용한다. 손상된 Registry를 빈 파일로 바꾸는 것은 금지한다.

### 2.5 상태 전이

```text
planned ──mkdir+manifest──> running ──exit 0+SHA PASS──> completed
   │                           │
   │                           ├──exit != 0 / signal──> failed
   │                           └──crash / stale──────> failed (manual confirm)
   └──reservation abandoned────────────────────────────> failed (manual confirm)

failed: 종료. 같은 RUN_ID 재사용 금지. 재개는 새 RUN_ID.
completed: 종료. 읽기 전용. 재실행 금지.
aborted: failed의 부분집합 (failure.kind=aborted).
quarantined: Registry data_status/검토 표시. 실행 상태를 대체하지 않음.
```

`completed`에서 `failed`로 되돌리는 자동 전이는 없다. 증거 오류가 발견되면 `status_history`에 수동 정정 이벤트를 추가하고 `data_status=quarantined`로 표시하되, 기존 manifest는 덮어쓰지 않는다.

## 3. B. Manifest 상태별 Schema

### 3.1 파일 위치와 scope

| scope | 파일 | 목적 |
|---|---|---|
| `planned_reservation` | `GPT/registry/planned/<run_id>.json` | RUN_DIR 생성 전 예약. `planned` 상태. |
| `run_dir` | `<RUN_DIR>/run_manifest.json` | 실제 실행. `running`/`completed`/`failed`. |

`planned`는 RUN_DIR 안에 만들지 않는다. RUN_DIR이 없는데 manifest를 만들면 “빈 디렉터리 예외”와 같은 혼동이 생기기 때문이다. planned 예약은 Registry lock 안에서만 만들고, RUN_DIR 생성 후에는 **불변 증거로 남긴다**. Registry의 `manifest_path`는 running 시점부터 `run_dir` manifest를 가리킨다.

`schema_version`은 Phase 2 구현과의 호환을 위해 `1.0`을 유지한다. Phase 3 validator는 1.0을 받되, `manifest_scope`와 상태별 조건을 추가로 강제한다. Phase 2 코드와 결과는 변경하지 않는다.

### 3.2 네 상태의 필수 필드

| 필드 | planned | running | completed | failed |
|---|---|---|---|---|
| `manifest_scope` | `planned_reservation` | `run_dir` | `run_dir` | `run_dir` |
| `run_dir` | `null` | 절대경로 | 절대경로 | 절대경로 |
| `execution.status` | `planned` | `running` | `completed` | `failed` |
| `execution.start_utc` | `null` | 필수 | 필수 | 가능하면 기록 |
| `execution.pid` | `null` | 필수 | 필수 | 가능하면 기록 |
| `execution.end_utc` | `null` | `null` | 필수 | `null` 허용 |
| `execution.exit_code` | `null` | `null` | `0` | 정수/null |
| `execution.wall_seconds` | `null` | 0 이상 | 필수 | 정수/null |
| `outputs.snapshots.count` | `0` | 실제 생성 수(0 허용) | 실제 수 | 부분 수 허용 |
| `outputs.snapshots.sha256sums` | `null` | `null` | 필수 | 선택 |
| `outputs.statistics` | 없음 | **비필수** | 필수 | 선택 |
| `outputs.restart` | 없음 | **비필수** | `restart_enabled=true`일 때 필수 | 선택 |
| `outputs.run_log` | 없음 | 선택(진행 중) | 필수 | 선택 |
| `verification.preflight` | `PENDING` | `PASS` | `PASS` | `PASS`/`FAIL` |
| `verification.postflight` | `NOT_RUN` | `PENDING` | `PASS` | `FAIL` |
| `backup.status` | `pending` | `pending` | `pending`/`complete` | `pending`/`failed` |
| `failure` | 없음 | 없음 | 없음 | **필수** |
| `reservation` | **필수** | 없음 | 없음 | 없음 |

핵심은 **running 상태에서 아직 생성되지 않은 snapshot·statistics·restart를 필수로 요구하지 않는 것**이다. running manifest는 “현재까지 관측된 것”만 기록하고, `outputs.snapshots.count=0`도 정상이다. completed가 되기 전에는 `sha256sums`를 확정하지 않는다.

### 3.3 completed의 추가 조건

- `execution.exit_code=0`
- `outputs.snapshots.sha256sums`가 실제 파일을 가리키고 `sha256sum -c` 상당 검증을 통과
- `outputs.statistics` 존재 및 SHA 검증
- `execution.restart_enabled=true`이면 `outputs.restart` 존재
- `verification.postflight=PASS`
- `outputs.run_log`가 있으면 `SHA256SUMS`에 포함

`snapshots.count`는 `.hdf5` 파일 수만 센다. `.xmf`는 별도 `outputs.xmf`로 기록하며 snapshot count에 넣지 않는다. partial snapshot은 running/failed에서 count에 포함될 수 있지만, completed에서는 기대 수와 실제 수가 일치해야 한다.

### 3.4 `run.log`와 `SHA256SUMS`의 관계

- 실행 중 `run.log`는 계속 커진다. running manifest의 `outputs.run_log.sha256`은 `null`이어야 한다.
- 프로세스 종료 후 `run.log`를 닫고, 그때 SHA를 계산한다.
- `SHA256SUMS`는 **종료 후 한 번만** 생성한다. 실행 중 생성하지 않는다.
- `SHA256SUMS`에는 `run.log`, YAML, 결합 HDF5, 모든 `.hdf5`, `statistics.txt`, restart 파일, `.xmf`를 넣는다.
- `run_manifest.json`은 자기 자신의 SHA를 포함하지 않는다. Registry의 `manifest_sha256`에 별도 기록한다.
- completed 후 `run.log`나 `SHA256SUMS`가 바뀌면 postflight 검증 실패로 `data_status=quarantined` 처리한다. 파일을 자동 수정하지 않는다.

## 4. C. 원자적 RUN 생성

### 4.1 전체 순서

```text
[read-only preflight]
  입력 SHA, 경로, 디스크, Git, RUN_ID 형식 확인
        │
        ▼
[Registry lock]
  run_id/alias 중복 확인 → planned 예약 기록 → unlock
        │
        ▼
[per-RUN lock]
  O_CREAT|O_EXCL로 locks/<run_id>.lock 생성
  PID, host, token, process_start_ticks 기록
        │
        ▼
[atomic mkdir]
  os.mkdir(RUNS_ROOT/<run_id>, 0o700, exist_ok=False)
  FileExistsError → 즉시 거부. 빈 디렉터리도 재사용 금지.
        │
        ▼
[manifest running]
  run_manifest.json.tmp 작성 → fsync → os.replace
        │
        ▼
[Registry running]
  manifest_path, manifest_sha256, started_utc 갱신
        │
        ▼
[SWIFT 실행]
  cwd=RUN_DIR, stdout/stderr → run.log
        │
        ▼
[종료]
  exit code/signal 기록 → SHA256SUMS 생성·검증
  → manifest completed/failed → Registry 갱신
```

### 4.2 TOCTOU 해결

Phase 2 Preflight의 `run_dir.exists()` 검사와 실제 생성 사이에는 창이 있다. Phase 3에서는 **Preflight 결과를 생성 권한으로 사용하지 않는다.** 최종 판정은 `os.mkdir(exist_ok=False)`의 성공/`FileExistsError`다.

- 검사 후 다른 프로세스가 먼저 만들면 `mkdir`이 실패한다. 이때 절대 기존 디렉터리를 재사용하지 않는다.
- Registry 예약은 중복을 줄이지만, `mkdir`이 최종 방어선이다.
- `os.makedirs`는 사용하지 않는다. 중간 디렉터리 자동 생성은 경로 오류를 숨긴다.
- `RUNS_ROOT`는 사전에 존재해야 하며, wrapper가 자동 생성하지 않는다.

### 4.3 per-RUN lock과 stale 처리

Lock 파일 내용:

```json
{
  "run_id": "swift0-impact-20261204-01",
  "pid": 12345,
  "host": "minhoo",
  "token": "uuid4",
  "created_utc": "2026-12-04T01:00:00Z",
  "process_start_ticks": 123456789
}
```

- PID만으로 stale을 판정하지 않는다. PID 재사용을 피하기 위해 `/proc/<pid>/stat`의 start time을 함께 비교한다.
- PID가 살아 있고 start time이 일치하면 **절대 break하지 않는다**.
- PID가 없거나 start time이 다르면 stale 후보. 자동 삭제하지 않고 `locks/quarantine/<run_id>.<UTC>.lock`으로 이동한다.
- 자동 break는 금지한다. 수동 `--break-lock --run-id <id> --confirm-run-id <id> --reason <text>`만 허용하며, 실행 전후 Registry와 manifest를 기록한다.
- 24시간 경과는 **경고 조건**일 뿐 자동 break 조건이 아니다.

### 4.4 비정상 종료 복구

| 중단 지점 | 남는 증거 | 복구 |
|---|---|---|
| planned 기록 후 mkdir 전 | planned JSON, per-RUN lock | PID 확인 후 failed/aborted로 정리. RUN_DIR 없음 |
| mkdir 후 manifest 전 | 빈 RUN_DIR, lock | 자동 삭제 금지. `quarantined` 표시 후 수동 검토 |
| running manifest 후 SWIFT 전 | running manifest, run.log | PID 없으면 failed로 마감. 재사용 금지 |
| SWIFT 실행 중 | running manifest, partial outputs | PID/exit 확인 후 failed. 부분 산출물 보존 |
| 종료 후 SHA 전 | running manifest, 완성 outputs | SHA 재생성 가능. completed로 마감 |
| Registry 갱신 실패 | manifest는 최신, Registry는 이전 | manifest를 기준으로 수동 재동기화. 덮어쓰기 금지 |

## 5. D. 파일시스템 안전성

### 5.1 경로 정규화와 symlink

- 모든 경로는 `Path.resolve(strict=False)`와 `os.path.realpath`로 정규화한다.
- `RUNS_ROOT` 자체가 symlink이면 realpath를 기록하고, 그 realpath가 허용된 루트인지 확인한다.
- `RUN_DIR`은 `RUNS_ROOT`의 **직계 자식**이어야 한다. `RUN_DIR.parent.resolve() == RUNS_ROOT.resolve()`를 확인한다.
- `RUN_DIR`이 symlink이면 거부한다. `lstat`로 `S_ISLNK`를 먼저 검사하고, 그 다음 `stat`을 본다.
- 출력 파일도 같은 방식으로 검사한다. `run_dir` 밖으로 resolve되는 symlink는 거부한다.
- 가능하면 `os.open(..., O_NOFOLLOW)`와 `dir_fd` 기반 상대 열기를 사용한다. 최소 구현에서도 `lstat` + realpath 검사를 생략하지 않는다.

### 5.2 Path traversal

- RUN_ID는 정규식만 허용하고 `/`, `\`, `..`, null byte를 거부한다.
- manifest의 모든 경로는 **RUN_DIR 상대경로**만 허용한다. 절대경로, `..`, 빈 문자열, `.`만 있는 경로는 거부한다.
- `outputs.*.path`가 `RUN_DIR` 밖으로 resolve되면 `OUTPUT_OUTSIDE_RUN_DIR`로 거부한다.
- `inputs.*.path`는 입력 정책에 따라 RUN_DIR 밖 절대경로를 허용하지만, realpath·regular file·SHA를 검증한다.

### 5.3 외부 절대경로 binary

- `inputs.binary.path`는 **절대경로만** 허용한다. 상대경로와 `..`는 거부한다.
- realpath가 regular file이고 실행 권한이 있어야 한다.
- symlink는 realpath로 해석해 `resolved_path`를 별도 기록한다. 링크 자체와 대상이 실행 중 바뀌지 않았는지 SHA를 실행 전후로 비교한다.
- binary SHA가 manifest 작성 시점과 실행 시점에 다르면 시작하지 않는다.
- `/usr/bin/env` 같은 간접 실행은 허용하지 않는다. 실제 실행 파일 경로를 기록한다.

### 5.4 기존 빈 디렉터리

**정책: 빈 디렉터리도 거부한다.** Phase 2의 `--allow-empty-existing` 예외는 Phase 3에서 폐지한다.

이유:

- 빈 디렉터리와 “mkdir 직후 중단된 RUN”을 구분할 수 없다.
- 빈 디렉터리를 허용하면 같은 경로를 두 번의 RUN이 공유할 수 있다.
- 수동 삭제·재사용은 감사 추적을 끊는다.

빈 디렉터리가 발견되면 `quarantined`로 표시하고, 운영자가 별도 RUN_ID를 발급한다. 기존 디렉터리를 자동 삭제하지 않는다.

### 5.5 부분 생성 snapshot

- SWIFT는 실행 중 `.hdf5`를 직접 만든다. Phase 3는 SWIFT 소스를 수정하지 않는다.
- running manifest는 현재 `.hdf5` 수를 기록하되 `sha256sums=null`로 둔다.
- 프로세스가 비정상 종료하면 부분 `.hdf5`를 삭제하지 않는다. `data_status=partial`로 표시한다.
- completed 판정은 기대 snapshot 수, 마지막 snapshot, `SHA256SUMS` 검증이 모두 맞을 때만 한다.
- `.xmf`는 별도 파일로 취급하고 snapshot count에 넣지 않는다.

### 5.6 강제 종료

- SIGINT/SIGTERM은 wrapper가 잡아 `failed`, `signal`, `exit_code=130/143`을 기록하고 부분 산출물을 보존한다.
- SIGKILL은 잡을 수 없다. 다음 실행은 running manifest + stale lock을 발견하고 **자동 재사용 없이** 수동 확인을 요구한다.
- 어떤 경우에도 기존 RUN_DIR을 삭제하거나 새 실행으로 덮어쓰지 않는다.

## 6. E. 예외 처리: 절대 덮어쓰기 금지

| 상황 | 정책 | 기록 | 복구 |
|---|---|---|---|
| SWIFT 실행 중 시스템 종료 | 재부팅 후 running manifest와 PID를 확인. PID 없으면 failed | `failure.kind=crash` | 부분 산출물 보존, 새 RUN_ID |
| Manifest 기록 중 오류 | tmp 쓰기 실패 시 기존 manifest 유지. completed로 가장하지 않음 | stderr/run.log | 수동 재기록, 자동 덮어쓰기 금지 |
| SHA 검증 실패 | completed 갱신 거부, `data_status=quarantined` | `failure.kind=sha_mismatch` | 원본 보존, 원인 조사 |
| Restart 생성 실패 | completed 거부, failed 기록 | `failure.kind=restart_error` | restart 없이 새 RUN_ID, 재개는 새 디렉터리 |
| Registry 갱신 실패 | SWIFT 시작 전이면 시작 금지. 시작 후면 manifest 기준으로 복구 | `failure.kind=registry_error` | last-good/수동 재동기화 |
| 디스크 공간 부족 | Preflight 임계값 미달이면 시작 금지. 실행 중이면 즉시 중단·failed | `failure.kind=disk_full` | 부분 산출물 보존, 공간 확보 후 새 RUN_ID |

공통 원칙:

- 새 파일은 `O_CREAT|O_EXCL` 또는 `os.replace`로만 만든다.
- completed/failed manifest는 **불변**이다. 수정이 필요하면 새 파일과 status history를 사용한다.
- 실패한 실행의 산출물은 삭제하지 않는다. 실패도 증거다.
- `--force`는 parser 이전 단계에서 거부한다. “인식 후 거부”를 표준으로 하여 오타·자동화 실수를 조기에 잡는다.

## 7. Phase 3 구현 경계

이 문서는 설계다. 다음은 **아직 하지 않는다.**

- `t8_run_guard.py` 등 실제 코드 작성
- 실제 `RUN_REGISTRY.json` 생성·수정
- 실제 `run_manifest.json`/`SHA256SUMS` 생성
- `DemoImpactRun3`/`DemoImpactRun4` 변경
- SWIFT 실행·Restart 시험
- Git commit/push

Phase 3 구현은 별도 승인 후 `T8_PHASE3_TEST_PLAN.md`의 격리 시험을 먼저 통과해야 한다. 실제 프로젝트 적용은 그 다음 Gate다.

## 8. T4 판정 승계

이 설계는 T4의 과학적 판정을 바꾸지 않는다.

- T4-1: Engineering PASS / Scientific FAIL
- T4-2: Engineering PASS / Scientific CONDITIONAL PASS
- T4 전체: CONDITIONAL PASS
- 90% 비결합 기준 완화 금지
- T4-2 원본 HDF5·YAML·로그·Restart·SHA 보호

Registry의 `scientific_verdict`는 실행 상태와 독립이다. `completed`가 과학적 PASS를 뜻하지 않는다.

## 12. 2026-12-12 보완 설계 — Path Guard, Timeout Policy, FD Exec

### 12.1 Path Guard

`t8_pathguard.py`는 reserve/run 전과 input copy 후 두 번 실행한다. 2026-12-12 후속 수정에서 YAML path를 **input role**, **output role**, **neutral role**로 분리했다. output role은 새 RUN_DIR 내부에만 존재해야 하며, allowed input과 같은 realpath를 가리키면 `PATH_OUTPUT_OVERLAPS_INPUT`으로 거부한다. input role은 verified source input 또는 RUN_DIR 내부 복사본만 허용하고, 그 외는 `PATH_INPUT_NOT_ALLOWED`다. `InitialConditions.file_name`과 EoS table처럼 읽기 전용 외부 입력은 input role로 분류하고, `Snapshots`/`Restarts`/`Statistics`의 `basename`·`subdir` 같은 출력 키는 output role로 분류한다.

SWIFT parameter file은 command line의 positional argument다. `validate_command_paths`는 `.yml`/`.yaml` basename도 path-like로 검사하며, 검증된 YAML과 정확히 하나의 positional YAML이 일치해야 한다. 불일치는 `PATH_COMMAND_YAML_MISMATCH`, 누락은 `PATH_COMMAND_YAML_REQUIRED`, 복수는 `PATH_COMMAND_YAML_AMBIGUOUS`다. input copy 후에는 복사된 YAML을 기준으로 command args를 다시 검증한다. 그 밖의 오류 코드는 `PATH_OUTSIDE_RUN_DIR`, `PATH_TRAVERSAL`, `PATH_SYMLINK_ESCAPE`, `PATH_EXISTING_RUN_DIR`, `PATH_WINDOWS_DRIVE_UNSUPPORTED`, `PATH_COMMAND_OPTION_UNSUPPORTED`, `PATH_COMMAND_UNEXPECTED_PATH`, `YAML_READ_FAILED`다. CWD는 항상 새 RUN_DIR로 고정한다.

### 12.2 Timeout/Kill Policy

`--timeout` 기본값은 없다. `--kill-on-timeout`이 명시된 경우에만 SIGTERM→grace→SIGKILL을 수행하고 exit 124/TIMEOUT을 기록한다. `suspected_stall`은 `stall_warning_seconds` 기준의 진단 신호이며, 확인된 실패나 자동 재시작 트리거가 아니다. `diagnostics/guard_heartbeat.jsonl`, `guard_stall.json`, `guard_summary.json`에 heartbeat, last progress, log freshness, snapshot count, CPU/IO, timeout/kill 상태를 남긴다.

### 12.3 Binary FD Exec

pre-exec SHA 검증 후 binary를 `O_RDONLY`로 열어 fd 자체를 hash하고 `st_dev/st_ino/size/mtime_ns`를 기록한다. child는 `/proc/self/fd/N`(fallback `/dev/fd/N`)으로 exec하며, 실행 후 path identity가 달라지면 `BINARY_CHANGED`를 기록한다. 이 방식은 검증과 exec 사이의 path swap을 실행 대상에 반영하지 않는다.

### 12.4 Early Failure Manifest

input copy 실패 시 `manifest_scope=early_failure`, status failed, `execution.monitor` 기본값으로 failed manifest를 쓴다. validator는 early_failure에서 RUN_DIR 내부 input 존재를 요구하지 않는다. RUN_DIR과 reservation/lock은 증거로 보존하고 삭제하지 않는다.

## 13. 2026-12-12 경로 계층과 PC별 profile 적용 원칙

### 13.1 운영 경로와 Sandbox 시험 경로 분리

| 계층 | 경로 | 용도 |
|---|---|---|
| WSL 운영 제어 루트 | Host Profile의 `control_root` | lock, reservation, local Registry, outbox, manifest |
| WSL 운영 RUNS_ROOT | Host Profile의 `runs_root` (기본 예시 `/home/soulm/SWIFT/runs`) | 새 RUN_DIR |
| Sandbox 시험 root | `T8_PHASE2_SCRATCH`, `T8_PHASE3_SCRATCH` 또는 tempfile | fixture, test Registry, fake RUNS_ROOT |
| Windows 데이터 루트 | Host Profile의 `windows.data_root` (`D:\SWIFT_DATA`) | render work, 대용량 임시, 최종 MP4 |

운영 기본값은 문서와 profile에만 존재하고, 시험 runner는 그 값을 사용하지 않는다. `run_tests.py`는 tempfile 또는 명시된 scratch만 사용하며, `/home/soulm`, `/home/ubuntu/SWIFT_0`, 고정 `/tmp/t8_*`에 의존하지 않는다.

### 13.2 PC별 profile 적용

민후 PC와 부모 PC는 같은 GitHub 코드를 사용하지만 다음 값은 `T8_HOST_PROFILE_SCHEMA.json`으로 분리한다.

- `host_id`: hostname이 아닌 영구 고유 ID
- `swift.impact_binary`, `swift.settling_binary`
- `swift.python`, `swift.eos_path`
- `wsl.control_root`, `wsl.runs_root`, `wsl.registry_path`, `wsl.outbox_path`
- `windows.data_root`, `windows.render_root`, `windows.final_video_root`
- `resources.cpu_threads`, `resources.memory_limit_gib`, `resources.viewer_port`
- `render.backend`, `render.gpu_device`, `gpu.physics_device`, `gpu.render_device`, `gpu.shared`

`run_uid`/`attempt_uid`는 profile과 독립인 UUIDv7 전역 ID다. `display_run_id`는 사람이 읽는 표시명이며, 다중 PC uniqueness key로 사용하지 않는다. `event_id`도 UUIDv7로 통일하며, ULID와 UUIDv4 이하 버전은 새 기록에서 사용하지 않는다. 상세 계약은 `GPT/docs/T8_MULTI_PC_CONTRACT.md`를 따른다.
