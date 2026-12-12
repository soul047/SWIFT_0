# T8 Phase 2 — RUN 보호 시스템 사전 검증 보고서

작성: Manus  
작성일: 2026-12-03 21:14 KST  
상태: **Phase 2 격리 시험 완료. 실제 프로젝트 적용·Git 반영·SWIFT 재실행 없음.**  
승계: T4-1 **Engineering PASS / Scientific FAIL**, T4-2 **Engineering PASS / Scientific CONDITIONAL PASS**, T4 전체 **CONDITIONAL PASS**

---

## 1. 결론

Phase 2의 필수 테스트 **11/11 PASS**, 추가 테스트 **2/2 PASS**를 확인했다. Preflight Validator는 기존 RUN_DIR, 중복 RUN_ID, running/completed RUN 재사용, 입력 SHA 불일치, `--force` 시도를 모두 거부했다. Manifest Validator는 정상 Manifest와 `SHA256SUMS`를 PASS시키고, 필수 필드 누락·잘못된 JSON·산출물 SHA 불일치·`SHA256SUMS` 불일치를 모두 거부했다.

이번 시험은 `/tmp/t8_phase2_sandbox_20261203_210714/`에서만 수행했다. 실제 SWIFT 저장소, `DemoImpactRun3`, `DemoImpactRun4`, T4-1/T4-2 산출물, WSL 파일, Flask 서버는 수정하지 않았다. 실제 SWIFT 계산과 Git commit/push도 하지 않았다.

---

## 2. 제출물

| 산출물 | 경로 | SHA-256 |
|---|---|---|
| 공통 모듈 | `src/t8_common.py` | `5647bbf95aa1c29b10d0c633cdb5ee4a273507d1ab6b5c2ed0750744d26722cc` |
| Preflight Validator | `src/preflight_validator.py` | `311278581c6b40d9d5c159d3f7e7cc1288a997148e354eeac592fb284cb2b6fb` |
| Manifest Validator | `src/manifest_validator.py` | `4356581826faf41b1ee622a8aa8f21eed7c00ac9e191ccedd8d2076e44af4f46` |
| 테스트 러너 | `src/run_phase2_tests.py` | `f52fdd597e6f90b604811451cbf28a72743ed8ed9b009293320693bd16aecb40` |
| 전체 결과 JSON | `results/phase2_results.json` | `f14868517fde9bc48d392cf5e02a8fd17e42c31c110dad72a2fb2ff64390e183` |
| 결과표 | `results/TEST_RESULTS.md` | `312f2064f559857583a39a8e43b6e68643517d8a00de0f16148cf8ec73c45b16` |
| 안전성 스냅샷 | `results/safety.json` | `26b6b6a8b4d73b4e9edff4328c2a1dc596d1fc0af1e7d28fe0b134c57d79a331` |
| Git 전후 비교 | `git/compare.txt` | — |
| 전체 테스트 파일 SHA 목록 | `results/TEST_ARTIFACT_SHA256.txt` | — |

소스는 Python 3.12 표준 라이브러리만 사용했다. `py_compile`도 통과했다. 테스트 fixture는 `fixtures/` 아래에 있고, 정상 Manifest 기준 fixture는 `fixtures/T10_valid_manifest_sha/run/run_manifest.json`이다.

---

## 3. 테스트 결과

| ID | 테스트 | 기대 | 실제 | 코드 | exit | 판정 |
|---|---|---|---|---|---:|---|
| T01 | 정상적인 신규 RUN_ID | PASS | PASS | `PASS` | 0 | **PASS** |
| T02 | 이미 존재하는 RUN_DIR | REJECT | REJECT | `RUN_DIR_EXISTS` | 2 | **PASS** |
| T03 | 중복 RUN_ID | REJECT | REJECT | `RUN_ID_DUPLICATE` | 2 | **PASS** |
| T04 | running 상태 RUN 재사용 | REJECT | REJECT | `RUN_ID_DUPLICATE` | 2 | **PASS** |
| T05 | completed 상태 RUN 재사용 | REJECT | REJECT | `RUN_ID_DUPLICATE` | 2 | **PASS** |
| T06 | 필수 Manifest 필드 누락 | REJECT | REJECT | `MANIFEST_FIELD_MISSING` | 2 | **PASS** |
| T07 | 잘못된 JSON | REJECT | REJECT | `INVALID_JSON` | 2 | **PASS** |
| T08 | 입력 SHA 불일치 | REJECT | REJECT | `INPUT_INVALID` | 2 | **PASS** |
| T09 | 산출물 SHA 불일치 | REJECT | REJECT | `OUTPUT_SHA_MISMATCH` | 2 | **PASS** |
| T10 | 정상적인 SHA 검증 | PASS | PASS | `PASS` | 0 | **PASS** |
| T11 | `--force` 사용 시도 | REJECT | REJECT | `FORCE_NOT_ALLOWED` | 2 | **PASS** |
| T12 | `SHA256SUMS` 산출물 SHA 불일치 (추가) | REJECT | REJECT | `OUTPUT_SHA_MISMATCH` | 2 | **PASS** |
| T13 | 빈 기존 RUN_DIR 기본 거부 (추가) | REJECT | REJECT | `RUN_DIR_EXISTS` | 2 | **PASS** |

상세 check 내역은 `results/TEST_RESULTS.md`와 `results/phase2_results.json`에 있다. 필수 11건과 추가 2건 모두 기대 코드와 exit code가 일치했다.

### 3.1 주요 거부 동작

- T02: 기존 비어 있지 않은 RUN_DIR를 `RUN_DIR_EXISTS`로 거부.
- T03–T05: Registry에 같은 RUN_ID가 `planned`/`running`/`completed` 중 어느 상태로 있어도 `RUN_ID_DUPLICATE`로 거부.
- T06: `run_manifest.json`에서 `run_id`를 제거했을 때 `MANIFEST_FIELD_MISSING`으로 거부.
- T07: 깨진 JSON을 `INVALID_JSON`으로 거부.
- T08: YAML 입력의 기대 SHA를 `0…0`으로 바꿨을 때 `INPUT_INVALID`로 거부.
- T09: `outputs.statistics.sha256`을 `0…0`으로 바꿨을 때 `OUTPUT_SHA_MISMATCH`로 거부.
- T11: `--force`를 붙였을 때 `FORCE_NOT_ALLOWED`로 거부. 강제 통과 경로는 없다.
- T12: `SHA256SUMS`의 `run.log` 줄을 변조했을 때 `OUTPUT_SHA_MISMATCH`로 거부.
- T13: 빈 기존 RUN_DIR도 기본값으로 거부. 빈 디렉터리 예외는 명시적 옵션 없이는 허용하지 않는다.

---

## 4. SHA-256 검증 결과

| 테스트 | 대상 | 기대 | 실제 | 결과 |
|---|---|---|---|---|
| T08 | `inputs.yaml` | `000…000` (고의 오류) | `d6acf853cbf0de801926d6d9908e9a2f5d05f5648f10e9a718f1fd2006c392c7` | REJECT |
| T09 | `outputs.statistics` | `000…000` (고의 오류) | `e56c6cc3571608df59c32be7e29e6afcbf193878999bcb41633a5160c5a3ea64` | REJECT |
| T10 | 정상 Manifest 전체 | Manifest 기재값 | 실제 파일 SHA와 일치 | PASS |
| T12 | `SHA256SUMS`의 `run.log` | `000…000` (고의 오류) | `4aa9ef0e5fe63b49107e7be12e94deb4ea4b7484930193f0dd7ffc99d27d285b` | REJECT |

T10의 정상 fixture는 YAML, combined HDF5, fake binary, snapshot 1개, statistics, restart, run.log, xmf를 만들고, Manifest의 입력·산출물 SHA와 `SHA256SUMS`를 모두 일치시켰다. `SHA256SUMS`에는 `run.log`까지 포함했다. 이 fixture가 PASS했다는 것은 **구조 검증과 개별 SHA 검증, ledger 검증이 함께 작동한다**는 뜻이다.

---

## 5. 안전성 검증

| 항목 | 결과 | 근거 |
|---|---|---|
| 테스트 파일이 `/tmp` 내부에만 생성됐는가? | PASS | `safety.json`: `sandbox_is_under_tmp=true`, `all_test_paths_under_sandbox=true` |
| 실제 저장소 Git 상태가 시작 전과 동일한가? | PASS | HEAD `c825736a…` 동일, `git status` 8줄 동일, `git diff --stat` 20줄 동일, 주요 문서 SHA 동일 |
| 기존 RUN_DIR에 쓰기가 발생했는가? | 없음 | Validator는 읽기 전용. fixture는 모두 `/tmp` 아래 |
| 실제 SWIFT 프로세스를 실행·종료했는가? | 없음 | `safety.json`: `swift_processes=[]` |
| Flask 서버를 재시작했는가? | 없음 | Flask 명령·포트 조작 없음 |
| T4-2 원본 산출물이 변경되지 않았는가? | **직접 확인 불가** | 이 샌드박스에 `/home/soulm`이 없고 `wsl_path_present=false`. WSL 명령을 실행하지 않았으므로 이번 작업이 변경을 유발할 경로는 없지만, 원본 SHA 재검증은 별도 WSL 읽기 전용 확인이 필요 |

### 5.1 T4-2 원본 확인의 한계

이번 Phase 2는 Manus 클라우드 샌드박스에서 수행됐고, WSL의 `/home/soulm`은 마운트되어 있지 않다. 따라서 T4-2 원본 SHA를 여기서 직접 재검증하지 않았다. 실제 변경 여부를 확인하려면 사용자가 WSL에서 다음 **읽기 전용** 명령을 실행해야 한다. 이 명령은 파일을 쓰지 않는다.

```bash
S=/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots
stat -c '%y | %s | %n' \
  "$S"/t4_impact_r99_box4_0000.hdf5 \
  "$S"/t4_impact_r99_box4_0013.hdf5 \
  "$S"/t4_impact_r99_box4_0024.hdf5
sha256sum \
  "$S"/t4_impact_r99_box4_0000.hdf5 \
  "$S"/t4_impact_r99_box4_0013.hdf5 \
  "$S"/t4_impact_r99_box4_0024.hdf5
```

기존 기록과 비교할 기대값은 `0000=e26ce6f8…`, `0013=8e4ac0e9…`, `0024=255feafc…`이다. 이번 단계에서는 이 명령을 실행하지 않았다.

### 5.2 Git 전후 비교

```text
HEAD before/after: c825736a7a112675a09cbbc54d42a25427cec8e1
branch: master
status before/after:
 M GPT/docs/EXECUTION_LOG.md
?? GPT/docs/T4-1_OVERWRITE_INCIDENT_REPORT.md
?? GPT/docs/T8_PHASE0_PLAN.md
?? GPT/docs/T8_PREFLIGHT_REPORT.md
?? GPT/docs/T8_PREFLIGHT_REPORT.pdf
?? GPT/docs/T8_RUN_ID_REGISTRY.md
?? GPT/docs/T8_WARN_ANALYSIS.md
?? GPT/docs/T8_WARN_ANALYSIS.pdf
diff stat before/after: GPT/docs/EXECUTION_LOG.md | 20 ++++++++++++++++++++
```

`EXECUTION_LOG.md`의 변경과 기존 untracked 문서는 Phase 0–1에서 생긴 상태이며, Phase 2가 새로 만든 프로젝트 변경은 없다. `safety.json`의 `repo_status_matches_before`도 `true`다.

---

## 6. 발견된 설계상 문제와 미결정 사항

| ID | OPEN 항목 | 현재 구현 | 필요한 결정 |
|---|---|---|---|
| OPEN-01 | 실제 `RUN_REGISTRY.json`의 경로·schema | 테스트용 `{"schema_version":"1.0","runs":[]}`만 사용 | 실제 Registry 위치, lock, append/update 방식 |
| OPEN-02 | 빈 기존 RUN_DIR + `--new-run` 예외 | 기본은 거부. `--allow-empty-existing`를 함께 줘야만 빈 디렉터리 허용 | 예외를 유지할지, 완전히 금지할지 |
| OPEN-03 | `--force` 처리 | 플래그를 인식한 뒤 `FORCE_NOT_ALLOWED`로 거부 | “인식 후 거부”와 “미지원 옵션” 중 무엇을 표준으로 할지 |
| OPEN-04 | Manifest P0/P1/P2 필수 범위 | `verification`·`backup`까지 요구 | running/failed run에서 어디까지 필수로 할지 |
| OPEN-05 | RUN_ID와 RUN_DIR 이름 일치 | 강제하지 않음 | 새 RUN_DIR 이름을 canonical ID로 고정할지 |
| OPEN-06 | `run.log`와 Manifest outputs 연결 | `SHA256SUMS`에는 포함, Manifest 개별 항목에는 없음 | `outputs.run_log`를 정식 필드로 둘지 |
| OPEN-07 | binary 외부 절대경로 | `inputs.binary`는 RUN_DIR 외부 허용 | 실제 바이너리 경로 정책·이식성·보안 |
| OPEN-08 | 동시성·symlink·TOCTOU | 단일 프로세스 읽기 전용 검증만 | atomic `mkdir`, lock, `os.replace` 정책 |
| OPEN-09 | failed/aborted/quarantined 상태 | 구조 검증만 하고 재사용은 Registry 중복으로 거부 | 상태 전이·복구·수동 승인 절차 |
| OPEN-10 | snapshot count 정의 | `.hdf5` 파일 수만 계산 | `.xmf` 포함 여부, partial snapshot 처리 |

특히 **Preflight의 검사와 실제 디렉터리 생성 사이에는 TOCTOU 창이 있다.** Phase 2 Validator는 “검사만” 하고 디렉터리를 만들지 않는다. Phase 3에서 `os.mkdir(..., exist_ok=False)`와 같은 원자적 생성, 그리고 같은 RUN_ID에 대한 lock이 필요하다. 이번 Phase 2의 PASS를 실제 동시 실행 안전성 PASS로 해석하면 안 된다.

---

## 7. Phase 3 진행 권고

1. **Preflight → atomic create → manifest running → SWIFT 실행 → manifest completed** 순서의 wrapper를 만든다.
2. 새 RUN_DIR은 `os.mkdir`/`exist_ok=False`로 원자적으로 만들고, 생성 직후 `run_manifest.json`을 `running`으로 기록한다.
3. Registry 갱신은 임시 파일 + `os.replace` 또는 `fcntl` lock으로 수행한다. 검사와 등록 사이의 경쟁 조건을 없애야 한다.
4. 실행 로그는 `run.log`에 tee하고, 시작 시각·PID·종료 시각·exit code·wall time을 기록한다.
5. 종료 후 `SHA256SUMS`를 생성하고 `sha256sum -c`에 해당하는 읽기 전용 검증을 수행한다.
6. `failed`/`aborted`/`running` 상태에서 재사용을 거부하고, 수동 상태 전이 절차를 문서화한다.
7. Phase 3 테스트에는 running Manifest, 빈 디렉터리 예외, 잘못된 RUN_ID, path traversal, symlink, 동시 Preflight 2건을 추가한다.
8. OPEN-01~OPEN-10을 먼저 결정한 뒤 실제 저장소에 적용한다. 실제 `DemoImpactRun3`/`Run4`에는 아직 아무 파일도 쓰지 않는다.

---

## 8. 한계

- 실제 SWIFT 계산을 실행하지 않았다.
- 실제 WSL `/home/soulm`에 접근하지 않았다. T4-2 원본 SHA의 독립 재검증은 이 환경에서 불가능하다.
- 실제 `RUN_REGISTRY.json`을 만들거나 실제 RUN_DIR에 `run_manifest.json`/`SHA256SUMS`를 쓰지 않았다.
- Archive 복사, 복구 시험, Restart 재개 시험은 하지 않았다.
- Git commit/push를 하지 않았다.

---

## 9. 재현 명령

```bash
cd /tmp/t8_phase2_sandbox_20261203_210714
python3 -m py_compile src/t8_common.py src/preflight_validator.py src/manifest_validator.py src/run_phase2_tests.py
python3 src/run_phase2_tests.py
cat results/TEST_RESULTS.md
cat results/safety.json
```

*이 보고서는 Phase 2 격리 시험 결과다. 실제 저장소 적용과 T8 완료 판정은 별도 승인 후 진행한다. T4-2 CONDITIONAL PASS와 T4 전체 CONDITIONAL PASS를 유지한다.*
