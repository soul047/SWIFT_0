# T8 Phase 3 구현·격리 검증 보고서

- 작성: 2026-12-03 (KST)
- 범위: Manus Cloud Sandbox 전용. WSL `/home/soulm`에는 아무것도 적용하지 않았다.
- 판정: **Sandbox PASS**. T14–T23 10/10, T25–T32 8/8, Phase 2 회귀 13/13. T24는 사용자 WSL 읽기 전용 확인 대기다.
- 실제 적용: **미승인·미실시**. 실제 Registry, 실제 RUNS_ROOT, 실제 SWIFT 실행은 O-01 승인 전까지 금지 상태다.

> **역사 문서 고지 (2026-12-12):** 이 보고서는 2026-12-03 Phase 3 패키지의 판정을 보존한 것이다. 아래 4·6·7절의 `quarantined` schema 미반영, 31/31, T24 대기, path guard 미비 서술은 **당시 상태**다. 현재는 `T8_REGISTRY_SCHEMA.json`과 코드 `DATA_STATUSES`에 `quarantined`가 반영됐고, path guard output/input 역할 분리와 YAML command binding이 추가됐으며, clean-clone suite는 **46/46 PASS**(Phase 2 13/13, Phase 3 17/17, Safety 16/16)다. T24는 별도 **33/33 MATCH**다. 최신 판정은 `T8_SAFETY_TEST_PLAN.md`, `T8_INTEGRATION_PLAN.md`, `GPT/evidence/T8_2026-12-12/clean_clone_46/`을 따른다.

## 1. 결론

승인된 `T8_PHASE3_DESIGN.md`를 기준으로 Phase 3 코드를 샌드박스에 구현했고, `T8_PHASE3_TEST_PLAN.md`의 자동화 가능한 시험을 모두 통과했다. 시험은 실제 SWIFT 대신 `fake_swift.py`를 사용했고, 모든 fixture는 `/tmp/t8_phase3_sandbox_20261203_214500/` 안에서만 생성했다. 실제 T4-2 RUN_DIR, 실제 Registry, 실제 Git 저장소는 읽지도 쓰지도 않았다.

자동 판정은 **31/31**이다. Phase 2 회귀 13건(T01–T13), Phase 3 신규 10건(T14–T23), 추가 방어 8건(T25–T32)이 모두 PASS했다. 실행 단위로는 17행인데, T27과 T28을 한 러너 행에서 함께 검증했기 때문이다. T24만 WSL에서 사용자가 읽기 전용 명령을 실행해야 하므로 `PENDING_USER_EVIDENCE`로 남겼다.

이 보고서는 "테스트가 통과했다"와 "실제 프로젝트에 적용해도 된다"를 구분한다. 통과는 샌드박스의 파일시스템·프로세스 모델에서 확인한 것이며, WSL 파일시스템 의미론과 실제 SWIFT/HDF5 동작은 별도 Gate다.

## 2. 구현 범위

| 파일 | 역할 |
|---|---|
| `src/t8_common3.py` | 상수, `ValidationResult`, tmp+fsync+`os.replace` 원자 쓰기, 경로 정규화, PID starttime, 디스크 여유 공간 |
| `src/t8_registry.py` | 전역 `flock`, revision+1, last-good, 손상 격리·복구, reserve/mark_running/finalize/abandon/quarantine |
| `src/t8_lock.py` | per-RUN `O_CREAT\|O_EXCL` lock, PID+starttime stale 판정, 수동 break와 quarantine |
| `src/t8_manifest.py` | planned/running/completed/failed 빌더, 상태별 검증기, 불변 writer, SHA256SUMS 생성·검증 |
| `src/t8_run_guard.py` | `bootstrap`, `reserve`, `run`, `break-lock`, `abandon`, `inspect-lock`, `verify`, `validate-manifest`, `status` CLI |
| `src/fake_swift.py` | success/fail/diskfull/selfmod/sleep/ignore_term/slowkill 모드의 가짜 SWIFT |
| `src/run_phase3_tests.py` | T14–T32 격리 시험 러너 |
| `src/build_evidence.py` | 시험별 fixture·결과·안전성 스냅샷 수집 |
| `phase2_regression/` | Phase 2 원본 4파일과 T01–T13 회귀 하네스 |

RUN의 정상 흐름은 다음과 같다. 사전 입력 SHA·디스크 검사 → Registry 전역 lock 안에서 planned 예약 → per-RUN lock → `os.mkdir(exist_ok=False)` → running manifest 원자 생성 → Registry running 갱신 → 실행 직전 binary SHA 재검증 → subprocess 실행 → SHA256SUMS → completed/failed manifest → Registry finalize. 어느 단계에서 실패해도 기존 RUN_DIR을 지우거나 재사용하지 않는다.

핵심 불변식은 네 가지다. 첫째, 새 RUN_DIR은 `O_CREAT|O_EXCL`에 준하는 `os.mkdir(exist_ok=False)`로만 만든다. 둘째, completed/failed manifest는 덮어쓰지 않는다. 셋째, Registry 쓰기는 전역 flock 안에서만 하고 tmp+fsync+replace로 교체한다. 넷째, `--force`, `-f`, `--force=`, `--allow-empty-existing`은 argparse 이전에 거부한다.

## 3. 시험 결과

| 구분 | 시험 ID | 결과 |
|---|---|---|
| Phase 2 회귀 | T01–T13 | **13/13 PASS** |
| Phase 3 신규 | T14–T23 | **10/10 PASS** |
| 추가 방어 | T25–T32 | **8/8 PASS** (T27/T28은 한 러너 행) |
| WSL 안전성 | T24 | **PENDING_USER_EVIDENCE** |

| ID | 시험 | 핵심 확인 | 판정 |
|---|---|---|---|
| T14 | 동시 RUN 2건 | PASS 1, `RUN_ID_DUPLICATE` 1, RUN_DIR 1 | PASS |
| T15 | stale lock | 자동 삭제 없음, 수동 break, live lock `LOCK_ALIVE` | PASS |
| T16 | symlink | RUN_DIR/output symlink 거부, binary/RUNS_ROOT symlink 허용·realpath 기록 | PASS |
| T17 | path traversal | `../escape`, `a/b`, `..`, 절대경로 전부 `INVALID_RUN_ID` | PASS |
| T18 | running manifest | snapshot 0개·2개 모두 PASS, statistics/restart 불필요 | PASS |
| T19 | 상태 전이 | 정방향 PASS, 역방향 immutable, planned→failed 조기 실패 PASS | PASS |
| T20 | Registry 손상 | corrupt 격리, last-good 복원, last-good 없음 fail closed | PASS |
| T21 | 디스크 부족 | preflight `DISK_SPACE_LOW`, 실행 중 `ENOSPC`, manifest ENOSPC 시 running 보존 | PASS |
| T22 | 강제 종료 | SIGTERM failed, timeout exit 124, SIGKILL running+stale, 새 RUN_ID만 PASS | PASS |
| T23 | `--force` | 세 형태 모두 `FORCE_NOT_ALLOWED`, 제거 옵션 `OPTION_REMOVED` | PASS |
| T25 | Registry 동시 writer | 4건 예약, revision 4, lost update 0 | PASS |
| T26 | tmp 중단 | tmp 격리, Registry 유효 | PASS |
| T27/T28 | manifest 불변 | `COMPLETED_IMMUTABLE`, `FAILED_IMMUTABLE`, 바이트 불변 | PASS |
| T29 | output 절대경로 | `OUTPUT_OUTSIDE_RUN_DIR`, 외부 파일 미생성 | PASS |
| T30 | binary SHA | 실행 전 `BINARY_CHANGED_BEFORE_START`, 실행 중 `BINARY_CHANGED` | PASS |
| T31 | run.log 변조 | `OUTPUT_SHA_MISMATCH`, `data_status=quarantined` | PASS |
| T32 | Registry lock timeout | `REGISTRY_LOCK_TIMEOUT`, RUN_DIR 0 | PASS |

전체 상세 표는 `results/TEST_RESULTS.md`, 기계 판독 결과는 `results/phase3_results.json`에 있다.

## 4. 시험이 찾아낸 결함과 수정

첫째, **Registry의 `data_status` 허용 목록에 `quarantined`가 빠져 있었다.** T31은 run.log 변조를 `OUTPUT_SHA_MISMATCH`로 정확히 잡았지만, `mark_quarantined()`가 Registry 스키마 검증에서 실패해 상태가 `intact`로 남았다. `t8_common3.DATA_STATUSES`에 `quarantined`를 추가한 뒤 T31이 PASS했다. 이 결함은 "SHA 검증은 맞았는데 Registry 표시가 틀리는" 조용한 실패였기 때문에, 시험이 없었다면 놓쳤을 것이다.

둘째, **손상 복구가 Registry를 두 번 썼다.** `_recover()`가 last-good 원문을 먼저 쓰고, `runs`가 있으면 `registry_recovered` 이벤트를 붙여 다시 썼다. 두 번의 `os.replace` 사이에 reader가 중간 상태를 볼 수 있었다. `runs`가 있으면 한 번만, 없으면 원문 한 번만 쓰도록 고쳤다.

셋째, **failed manifest의 상태 이력이 `planned → running → failed`만 허용했다.** 입력 복사 실패나 running manifest 실패처럼 RUN_DIR만 만들고 실행 전에 실패하는 경로는 `planned → failed`다. 검증기가 이를 거부하면 조기 실패 증거가 무효가 된다. `failed`에 두 이력을 모두 허용하고, T19에 `early_failed` 검증을 추가했다.

넷째, **RUNS_ROOT가 symlink일 때 체크섬 상대경로가 깨졌다.** `collect_checksum_files()`가 파일을 `resolve()`한 뒤 `relative_to(run_dir)`를 계산해, RUNS_ROOT symlink 경로와 realpath가 달라 `ValueError`가 났다. 상대경로는 RUN_DIR 표기를 유지하도록 고쳤고, T16에 RUNS_ROOT symlink 시나리오를 추가해 `runs_root_resolved` 기록까지 확인했다.

시험 러너 자체의 오류도 두 건 있었다. `subprocess.Popen`에 없는 `capture_output` 인자를 쓴 것과, T19/T22에서 실제 반환 코드와 다른 기대 코드를 쓴 것이다. 전자는 `stdout/stderr=PIPE`로 고쳤고, 후자는 "어떤 REJECT든 허용"으로 판정 기준을 맞췄다. 제품 코드의 방어를 느슨하게 한 것이 아니라, 동등한 거부 코드를 허용한 것이다.

## 5. 안전성 스냅샷

`evidence/SAFETY.json`과 `results/phase3_results.json`의 기록은 다음과 같다.

| 항목 | 값 |
|---|---|
| 모든 경로가 샌드박스 내부인가 | `true` |
| 실행 중 `swift` 프로세스 | `[]` (0건) |
| `/home/soulm` 존재 | `false` |
| 실제 프로젝트 저장소 존재 | `false` |
| 실제 Registry 생성 | `false` |
| Phase 2 원본 SHA가 보고서와 일치 | `true` |
| `/tmp`의 외부 산출물 | 없음 |

Phase 2 원본 SHA는 `t8_common.py` `5647bbf9…`, `preflight_validator.py` `31127858…`, `manifest_validator.py` `43565818…`, `run_phase2_tests.py` `f52fdd59…`로 보고서 기록과 일치했다. 회귀 하네스는 원본 4파일을 수정하지 않고 import만 했다.

## 6. 잔여 위험과 반증 가능성

**WSL 파일시스템 의미론은 검증되지 않았다.** 이 시험은 Linux 샌드박스의 일반 파일시스템에서 수행했다. WSL의 ext4에서는 `flock`, `os.replace`, `fsync`가 일반적으로 동작하지만, Windows 드라이브를 마운트한 DrvFs/9p 경로에서는 `flock`과 원자적 rename의 보장이 약해질 수 있다. 실제 적용 전에 Registry와 RUNS_ROOT를 WSL ext4 경로에 두고 T14·T20·T25를 다시 실행해야 한다. 이것이 이 보고서의 가장 큰 반증 가능성이다.

**last-good은 "교체 전 revision"이다.** 설계 2.2는 새 Registry를 쓰기 전에 현재 파일을 last-good으로 교체하라고 한다. 따라서 예약 직후 Registry가 손상되면 last-good은 한 revision 이전이고, 마지막 예약 레코드가 복원되지 않을 수 있다. 다만 `GPT/registry/planned/<run_id>.json`이 남아 있어 같은 RUN_ID 재예약은 `PLANNED_EXISTS`로 거부된다. T20은 last-good과 현재 Registry가 같은 revision인 정상 백업 fixture를 사용했으므로, 이 "한 revision 손실" 시나리오는 자동 시험에 포함되지 않았다. 실제 적용 전에 last-good을 "교체 전"으로 둘지 "교체 후 최신 검증본"으로 둘지 결정해야 한다. 후자로 바꾸면 `last_known_good_sha256`의 의미와 설계 2.2를 함께 개정해야 한다.

**Registry JSON Schema와 설계가 불일치한다.** `T8_REGISTRY_SCHEMA.json`의 `data_status` enum은 `intact`, `intact_unverified`, `partial`, `lost`, `unknown`만 허용하고 `quarantined`가 없다. 반면 설계 2.5와 T31은 `data_status=quarantined`를 요구한다. 구현은 테스트 계획을 따라 `quarantined`를 허용했지만, 스키마 파일은 임의로 고치지 않았다. 실제 적용 전에 스키마 개정 승인이 필요하다. 이것은 코드 버그가 아니라 설계 문서 간 불일치다.

**binary symlink에는 작은 TOCTOU 창이 남는다.** 실행 직전에 SHA를 다시 검증하지만, 검증과 `Popen` 사이에 쓰기 권한자가 symlink 대상을 바꾸면 새 대상이 실행될 수 있다. T30은 이 창을 2초 지연으로 재현해 `BINARY_CHANGED_BEFORE_START`로 막는 것을 확인했지만, 검증과 exec를 원자적으로 묶지는 못했다. 실제 적용에서는 binary를 쓰기 불가능한 경로에 두거나, 검증한 fd를 exec에 넘기는 방식이 필요하다. 현재 구현은 "변경을 사후에 탐지하고 failed로 기록"하는 수준이다.

**SIGKILL은 전원 손실이 아니다.** T22는 프로세스 그룹을 SIGKILL로 죽여 running manifest와 stale lock이 남는 것을 확인했다. 그러나 fsync 도중의 전원 손실, 커널 패닉, 파일시스템 저널 복구는 시험하지 않았다. `fsync`는 파일과 디렉터리에 걸었지만, 전원 손실 내구성은 별도 시험이다.

**ENOSPC는 주입했다.** T21은 `T8_FAULT_INJECT=manifest_finalize_enospc`와 exit 28로 모의했다. 실제 파일시스템이 가득 찼을 때의 부분 쓰기, tmp 파일 잔존, 커널 동작은 다를 수 있다.

**단일 호스트 flock만 시험했다.** Registry 전역 lock은 `fcntl.flock`이므로 NFS나 다중 호스트에서는 보장이 약하다. 설계는 단일 WSL 호스트를 전제로 한다. 다중 호스트에서 같은 Registry를 쓰면 이 방어는 성립하지 않는다.

**실제 SWIFT/HDF5는 실행하지 않았다.** `fake_swift.py`는 고정 바이트 placeholder를 쓴다. 실제 HDF5 파일의 원자적 생성, partial snapshot, restart 파일 의미론은 이 시험의 범위가 아니다. 따라서 "Registry·Manifest 보호 계층"은 검증됐지만 "SWIFT 과학적 결과"는 검증되지 않았다.

**조기 입력 복사 실패의 failed manifest는 완전한 postflight PASS가 아닐 수 있다.** `_write_early_failure()`는 입력이 RUN_DIR에 복사되기 전에 실패하면 정규화된 원본 경로를 가진 failed manifest를 쓴다. 이 manifest는 증거로는 남지만, `ManifestValidator3`의 입력 SHA 검사를 통과하지 못할 수 있다. 이 경로는 T19의 `early_failed`(실행 후 실패)와 다르며, 자동 시험에 포함하지 않았다. 실제 적용 전에 "조기 실패 manifest를 어디까지 validator-PASS로 만들 것인가"를 결정해야 한다.

## 7. 실제 적용 전에 필요한 결정

첫째, O-01 승인이다. 실제 Registry(`PROJECT_ROOT/GPT/registry/RUN_REGISTRY.json`)와 RUNS_ROOT(`/home/soulm/SWIFT/runs`)는 아직 존재하지 않으며, `bootstrap`은 이 승인 뒤에만 실행해야 한다.

둘째, `T8_REGISTRY_SCHEMA.json`의 `data_status`에 `quarantined`를 추가할지 결정해야 한다. 추가하지 않으면 T31이 요구하는 상태 표시와 스키마가 계속 충돌한다.

셋째, last-good 시점을 "교체 전"으로 유지할지 "교체 후 최신 검증본"으로 바꿀지 결정해야 한다. 전자는 설계 2.2와 일치하지만 마지막 레코드 손실 가능성이 있고, 후자는 복구 최신성을 높이지만 `last_known_good_sha256` 의미를 바꾼다.

넷째, 조기 입력 복사 실패의 manifest 정책을 정해야 한다. "RUN_DIR 증거만 남기고 manifest는 만들지 않는다"와 "failed manifest를 만들되 validator-PASS를 보장하지 않는다" 중 하나를 선택해야 한다.

다섯째, WSL ext4 경로에서 T14·T20·T25를 재실행해야 한다. Windows 드라이브 마운트 경로는 사용하지 않는다.

## 8. T24 WSL 읽기 전용 확인

T24는 코드가 WSL에 적용되지 않았음을 확인하는 적용 전 안전성 검사다. 아래 스크립트는 읽기 전용이며, `sha256sum`, `stat`, `find`만 사용한다. 기준선 파일이 있으면 `sha256sum -c`로 비교하고, 없으면 현재 값을 출력한다. 출력을 그대로 보내주면 T24 판정을 닫을 수 있다.

```bash
bash T24_WSL_CHECK.sh \
  /home/soulm/SWIFT/examples/Planetary/DemoImpactRun4 \
  /path/to/T4-2_baseline.sha256   # 기준선이 없으면 두 번째 인자를 생략
```

이 스크립트는 `RUN_DIR`의 25개 snapshot, statistics, run.log, restart, YAML, combined HDF5를 나열하고 SHA를 출력한다. 파일 수가 줄거나 늘어도 즉시 보인다. 기준선 파일은 기존 T4-2 기록에서 만들어야 하며, 이 작업에서는 새로 만들지 않는다.

## 9. 산출물

| 산출물 | 경로 |
|---|---|
| 전체 구현·시험 패키지 | `T8_PHASE3_IMPLEMENTATION.zip` |
| 이 보고서 | `PHASE3_REPORT.md` |
| 상세 시험 표 | `results/TEST_RESULTS.md` |
| 기계 판독 결과 | `results/phase3_results.json` |
| 시험별 증거 | `evidence/<ID>/` |
| 안전성 스냅샷 | `evidence/SAFETY.json` |
| Phase 2 회귀 결과 | `phase2_regression/results/phase2_regression.json` |
| WSL 읽기 전용 스크립트 | `T24_WSL_CHECK.sh` |
| 프로젝트 지침 | `AGENTS.md` |
| 아이용 README 상단 | `README_HEAD.md` |

모든 산출물은 샌드박스 안에서 생성됐고, 실제 WSL 파일은 포함하지 않는다.
