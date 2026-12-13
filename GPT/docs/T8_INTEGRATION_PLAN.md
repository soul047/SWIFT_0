# T8 Phase 2/3 GitHub 통합 계획

작성: 2026-12-12 (KST)  
대상: `soul047/SWIFT_0`, master, base HEAD `e911636911ea7b929d09c730da91eb981d756821`  
상태: **통합 후보 작성·검토 대기. commit/push 없음. 실제 WSL 적용 없음.**  
원칙: T12 마감 문서와 T8 코드 통합을 **별도 commit**으로 분리한다. T8 코드 통합은 O-01 실제 Registry/RUNS_ROOT 생성 승인과 같지 않다.

## 1. 결론

T8 Phase 2/3 구현은 GitHub master에 없다. 로컬 ZIP과 보고서에만 있다. 이번 후보는 다음을 정본 배치로 옮긴다.

- Phase 2 source 4개
- Phase 3 source 9개
- schema 2개
- 설계·시험 계획·Open Decisions·Phase 2/3 보고서·Test Results
- `phase3_results.json`, `phase2_regression.json`
- T24 read-only 검사 스크립트와 provenance

T8은 여전히 **OPEN**이다. 코드를 GitHub에 올리는 것과 WSL ext4에서 실제로 검증하는 것은 다르다. 이 통합 후보는 “코드와 시험 증거를 정본에 보존”하는 단계이며, 실제 Registry/RUNS_ROOT 생성·SWIFT 실행·Supabase 연동은 포함하지 않는다.

## 2. 배치표

> **역사 provenance 고지:** 아래 SHA-256은 2026-12-03 원본 전달 패키지의 값이다. path guard·YAML binding·schema 보완 전 파일이 포함되어 있으므로 **현재 source SHA로 사용하지 않는다**. 현재 값은 `GPT/evidence/T8_2026-12-12/clean_clone_46/T8_CLEAN_CLONE_REPORT.json`의 `source_hashes`를 따른다. 특히 Registry schema의 `quarantined` 누락 표기는 역사 기록이며, 현재 schema에는 반영되어 있다.

| 원본 | 후보 경로 | SHA-256 | 비고 |
|---|---|---|---|
| `ref/t8_common.py` | `GPT/scripts/t8/phase2/t8_common.py` | `5647bbf95aa1c29b10d0c633cdb5ee4a273507d1ab6b5c2ed0750744d26722cc` | Phase 2 |
| `ref/preflight_validator.py` | `GPT/scripts/t8/phase2/preflight_validator.py` | `311278581c6b40d9d5c159d3f7e7cc1288a997148e354eeac592fb284cb2b6fb` | Phase 2 |
| `ref/manifest_validator.py` | `GPT/scripts/t8/phase2/manifest_validator.py` | `4356581826faf41b1ee622a8aa8f21eed7c00ac9e191ccedd8d2076e44af4f46` | Phase 2 |
| `ref/run_phase2_tests.py` | `GPT/scripts/t8/phase2/run_phase2_tests.py` | `f52fdd597e6f90b604811451cbf28a72743ed8ed9b009293320693bd16aecb40` | Phase 2 tests |
| `phase3/src/t8_common3.py` | `GPT/scripts/t8/phase3/t8_common3.py` | `72532bede88ff26052865102f35d99e758f885b4e6ba657e60b8a9a49025341e` | Phase 3 |
| `phase3/src/t8_registry.py` | `GPT/scripts/t8/phase3/t8_registry.py` | `763427f0ec69b2c4952e3bc79045fd010b56082c2e2be482b40b8e8d35c6cc8d` | Phase 3 |
| `phase3/src/t8_lock.py` | `GPT/scripts/t8/phase3/t8_lock.py` | `d0f7c5b0d7c829b530e4c1323d469a1a1f65d63f60f711fff612423530aa220e` | Phase 3 |
| `phase3/src/t8_manifest.py` | `GPT/scripts/t8/phase3/t8_manifest.py` | `465c90da2eb1c569a3391a1101fcee6b6b0f9a60b3960535885ada21a7012474` | Phase 3 |
| `phase3/src/t8_run_guard.py` | `GPT/scripts/t8/phase3/t8_run_guard.py` | `44f8ca3a11ba2b9dff90b0c93002e1a4e931c76976ed3403cac64318ab30bad3` | Phase 3 |
| `phase3/src/fake_swift.py` | `GPT/scripts/t8/phase3/fake_swift.py` | `368b3ec7238644c87755a70dae3f0362687ea43828508298fd616eb1a566dd5a` | test double |
| `phase3/src/run_phase3_tests.py` | `GPT/scripts/t8/phase3/run_phase3_tests.py` | `1c8eb38bed8b43b0ed224bf27b9e256ace3e2ef4a187efe5dca773ee6b76b119` | Phase 3 tests |
| `phase3/src/build_evidence.py` | `GPT/scripts/t8/phase3/build_evidence.py` | `bd9c133803d8e1a758cd64556381eb255a547a34e54c4c1a0f404eb37e79f2ad` | evidence builder |
| `ref/T8_MANIFEST_SCHEMA.json` | `GPT/scripts/t8/schemas/T8_MANIFEST_SCHEMA.json` | `1674c26a30eec3f9aa5cf1f87993ba0960cf9ef7082b6dea1ae02b3c54f4bee9` | JSON; `git add -f` |
| `ref/T8_REGISTRY_SCHEMA.json` | `GPT/scripts/t8/schemas/T8_REGISTRY_SCHEMA.json` | `d916cf902ff3f483a679e27be906e83394cce4b604add787a2499dfc3ee321fc` | JSON; `git add -f`; 2026-12-03 원본은 `quarantined` 누락, 현재는 반영 |
| `ref/T8_PHASE3_DESIGN.md` | `GPT/docs/T8_PHASE3_DESIGN.md` | `b78e8a0944a43e93ef4d30dcb921a5f2832f2d1e77656e6f8a50d02bb23072b4` | 설계 |
| `ref/T8_PHASE3_TEST_PLAN.md` | `GPT/docs/T8_PHASE3_TEST_PLAN.md` | `7c4b290d3a4b5821477f147a9c65a5d8a676dfaa3077b56deb3d6cdba0408326` | 시험 계획 |
| `ref/OPEN_DECISIONS.md` | `GPT/docs/T8_OPEN_DECISIONS.md` | `68d811f4aee0a4f895fa8dc32e2b23ecdd15d9d199a018c26dc7fa06cbe39b6f` | O-01/D-01–D-06 |
| `ref/PHASE2_REPORT.md` | `GPT/docs/T8_PHASE2_REPORT.md` | `88358e11da658f0f8103e7e7b2f8164942ef0d744c0e0f69ce87a177071c0cf9` | Phase 2 13/13 |
| `deliverables/PHASE3_REPORT.md` | `GPT/docs/T8_PHASE3_REPORT.md` | `48a89b0934437e12d9a573fe7f2fa353ef8d5c831db844c0f7e842708fa43964` | Phase 3 17/17 |
| `deliverables/TEST_RESULTS.md` | `GPT/docs/T8_TEST_RESULTS.md` | `d03358dc4bfabdfd4bbd8be21bd06c23cda65cad1792339ae2375f42e44e8d26` | 상세 결과 |
| `phase3/results/phase3_results.json` | `GPT/evidence/T8_2026-12-03/phase3_results.json` | `79e22fa485628218965c6539db95547516f01abbc011f66fd590b10be412952b` | 17/17 |
| `phase2_regression/results/phase2_regression.json` | `GPT/evidence/T8_2026-12-03/phase2_regression.json` | `51704edbd30264e5f7b87395a098e03ded85c8df43692e459957c32b5c0671ad` | 13/13 |
| `phase3/evidence/INDEX.md` | `GPT/evidence/T8_2026-12-03/EVIDENCE_INDEX.md` | `f26028d036dbae92a0bd3459e84044df798b1afa2506722bde351b432eb401f9` | evidence index |
| `phase3/evidence/SAFETY.json` | `GPT/evidence/T8_2026-12-03/SAFETY.json` | `a8025a52b51bd153f9995aceb6b982d5588bf0245e1846199041750e90339c09` | safety record |
| `T8_PHASE3_IMPLEMENTATION.zip.sha256` | `GPT/evidence/T8_2026-12-03/T8_PHASE3_IMPLEMENTATION.zip.sha256` | `93ede1014e76c7270e3466313ac82143bbba74a05917655171dfcbc16f043dcd` | ZIP hash |
| `T8_PHASE3_SHA256SUMS.txt` | `GPT/evidence/T8_2026-12-03/T8_PHASE3_SHA256SUMS.txt` | `b7132daebffbe4818be31ef3a1ac9f0720d45a6c6e3b7c71cda4b693e72c49e1` | provenance |
| `T24_WSL_CHECK.sh` | `GPT/scripts/t8/T24_WSL_CHECK.sh` | `f3ef587ea0f4e3cab400d6041e26c850b9b7320d24072a1ecd8a91f5448411d5` | read-only |
| `T24_WSL_CHECK.sh.sha256` | `GPT/scripts/t8/T24_WSL_CHECK.sh.sha256` | `6d1066b08af0067ed72a8aafdf106b5108dd9d89e4f8651ee125d995ca007bdc` | checksum |
> **출처 표기 각주 (2026-12-12):** `ref/OPEN_DECISIONS.md`는 원본 전달 패키지의 파일명이다. 현재 저장소의 실제 파일명은 `GPT/docs/T8_OPEN_DECISIONS.md`이며, 표의 두 번째 열이 정본 경로다. 역사적 provenance를 보존하기 위해 왼쪽 열은 바꾸지 않는다.


## 3. `GPT/scripts/t8/README.md`

새 README는 다음을 설명한다.

- 디렉터리 구조와 각 파일의 역할
- Phase 2/3 source SHA와 원본 ZIP SHA
- Phase 2 13/13 + Phase 3 17/17 + Safety 16/16 = 46/46, T24 33/33
- Sandbox 전용 시험 명령
- 실제 Registry/RUNS_ROOT/SWIFT를 건드리지 않는 안전 경계
- 10개 잔여 위험과 `T8_GAP_REVIEW.md` 링크

## 4. `quarantined` schema patch 후보

`T8_REGISTRY_SCHEMA.json`의 `data_status` enum에 `quarantined`를 추가한다. 2026-12-12 현재 이 항목은 현재 schema와 코드 `DATA_STATUSES`에 반영되어 있고, T31/schema validation도 통과했다. 아래 diff는 최초 후보의 역사 기록으로 남긴다.

```diff
--- a/GPT/scripts/t8/schemas/T8_REGISTRY_SCHEMA.json
+++ b/GPT/scripts/t8/schemas/T8_REGISTRY_SCHEMA.json
@@
         "data_status": {
           "enum": [
             "intact",
             "intact_unverified",
             "partial",
             "lost",
+            "quarantined",
             "unknown"
           ]
         },
```

`T8_PHASE3_DESIGN.md`의 `data_status` 표와 상태 전이 설명에도 `quarantined`가 명시되어 있다. 코드 내부 `DATA_STATUSES`와 schema file이 같은 enum을 쓰는지는 T31/schema validation test가 확인한다.

## 5. `.gitignore`와 JSON 파일

현재 `.gitignore`는 `*.json`을 제외한다. 따라서 다음 파일은 일반 `git add`로 들어가지 않는다.

- `GPT/scripts/t8/schemas/T8_MANIFEST_SCHEMA.json`
- `GPT/scripts/t8/schemas/T8_REGISTRY_SCHEMA.json`
- `GPT/scripts/t8/schemas/T8_HOST_PROFILE_SCHEMA.json`
- `GPT/scripts/t8/schemas/T14_OUTBOX_EVENT_SCHEMA.json`
- `GPT/evidence/T8_2026-12-03/phase3_results.json`
- `GPT/evidence/T8_2026-12-03/phase2_regression.json`
- `GPT/evidence/T8_2026-12-03/SAFETY.json`
- `GPT/evidence/T8_2026-12-12/**/*.json`
- `GPT/evidence/T8_2026-12-12/**/*.log`
- `GPT/evidence/T12_2026-12-12/*.csv`는 `*.csv`가 ignore되지 않으면 정상 add

이번 후보는 `.gitignore`를 수정하지 않는다. 대신 commit 후보 명령에서 schema/results JSON에 `git add -f`를 사용한다. `.gitignore` 예외 규칙을 추가하려면 별도 승인이 필요하다. 실제 Registry JSON이나 fixture JSON은 staging하지 않는다.

## 6. 통합 후 시험 계획

### 6.1 Sandbox 재시험

1. Phase 2: `python3 GPT/scripts/t8/phase2/run_phase2_tests.py` → 13/13 PASS.
2. Phase 3: `python3 GPT/scripts/t8/phase3/run_phase3_tests.py` → 17/17 PASS.
3. Safety: `python3 GPT/scripts/t8/safety/run_safety_tests.py` → 16/16 PASS.
4. 통합: `python3 GPT/scripts/t8/run_tests.py` → Phase 2 13/13 + Phase 3 17/17 + Safety 16/16 = 46/46 PASS.
5. schema validation: `T8_REGISTRY_SCHEMA.json`으로 T31 fixture를 검증 → PASS.
6. `T8_MANIFEST_SCHEMA.json`으로 T19 failed manifest를 검증 → PASS.
7. T14 계약: `T14_EVENT_SCHEMA_NEGATIVE_TEST.py` → positive 4/4 + negative 7/7 PASS.
8. `sha256sum -c`로 T12/T8 evidence와 Phase 2/3 source SHA 확인.

### 6.2 WSL ext4 재시험

실제 WSL에서는 다음만 temp/fixture 경로로 실행한다.

- T14 동시 예약: 1 PASS / 1 duplicate.
- T20 last-good 복구: 한 revision 손실 fixture 추가 후 PASS.
- T25 4 writers: revision +4, lost update 0.
- T30 symlink/TOCTOU: 복사 실행 또는 fd exec 적용 후 PASS.
- T31 quarantine: schema validation 포함 PASS.
- T02/T04/T05/T13/T23: 기존/빈 RUN_DIR, force 거부 PASS.

WSL 시험은 실제 `DemoImpactRun3/4`를 대상으로 하지 않는다. `/tmp` 또는 전용 test root만 사용한다. 실제 Registry/RUNS_ROOT 생성은 O-01 승인 후 별도 단계다.

## 7. Commit 후보 전략

T12 마감 문서와 T8 코드는 **한 commit에 섞지 않는다**. B1/B2 분리 원칙과 파일 목록은 이 문서 7절에 기록한다.

### Commit A — T12 closure

- Branch: `t12/closure-2026-12-12`
- Suggested message: `docs(t12): close recovery search and record 35/43 evidence baseline`
- Includes: T12 종료 문서 2개, `GPT/evidence/T12_2026-12-12/` 13개, T12/T4/T24 정정 블록, `.gitattributes`의 T12 evidence `-text`.
- T12 종료 시점 T8 시험 수 30/30은 역사값으로 남긴다. T8 코드·2026-12-12 증거·T14 계약은 넣지 않는다.

### Commit B — T8 development branch

- Branch: `t8/phase3-safety-v2` (T12 merge 후 분기)
- B1 message: `feat(t8): add path guard, YAML binding, and 46-test safety suite`
- B1 includes: `GPT/scripts/t8/` code and T8 Manifest/Registry schema, T8 설계·시험·결과·Gap·통합·Safety 문서, `GPT/evidence/T8_2026-12-03/`, `GPT/evidence/T8_2026-12-12/` 중 T14 계약 파일을 제외한 T8 evidence, ChatGPT 독립 42/42 원본 JSON, T8 ticket/상태 문서.
- B2 message: `docs(t14): define UUIDv7 local outbox contract and storage decision`
- B2 includes: `GPT/docs/T14_*.md`, `T14_OUTBOX_EVENT_SCHEMA.json`, T14 sample/negative-test evidence, `T8_MULTI_PC_CONTRACT.md`, `T8_HOST_PROFILE_SCHEMA.json`. Host Profile 계약은 T14 전역 ID/Outbox 계약과 같은 데이터 계약 묶음으로 취급한다.
- 현재 `quarantined`는 schema에 이미 반영되어 있으므로 별도 “schema patch Commit C”를 만들지 않는다. schema 변경은 B1에 포함한다.

정확한 staging 목록, `git add -f` 대상, 공유 문서 hunk 분리, 승인 Gate는 이 문서 7절과 `GPT/tickets/T8.md`의 B1/B2 기록을 따른다.

## 8. 제외 항목

다음은 이번 GitHub 통합 후보에 넣지 않는다.

- `T8_PHASE3_IMPLEMENTATION.zip` 본체: 481KB binary. SHA와 provenance만 넣고, 필요하면 Release asset으로 별도 보관.
- Phase 3 fixture 디렉터리 전체: 테스트가 재생성 가능. `EVIDENCE_INDEX.md`와 `SAFETY.json`만 포함.
- 실제 `RUN_REGISTRY.json`, `planned/*.json`, lock file, `RUNS_ROOT` 디렉터리.
- T4-1/T4-2 HDF5, Restart, YAML, log, MP4.
- Supabase schema/secret/API key.
- 생성된 `SHA256SUMS` 중 실제 run 산출물 목록.

## 9. 수용 기준

T8 통합 후보는 다음을 만족할 때 commit 후보로 승인 가능하다.

- Phase 2 13/13 PASS, Phase 3 17/17 PASS, Safety 16/16 PASS, 합계 46/46 PASS 재현.
- B1 source SHA가 `clean_clone_46_b1_20261213/T8_CLEAN_CLONE_REPORT.json`의 `source_hashes`와 일치. `clean_clone_46/`은 B2 schema까지 포함한 2026-12-12 후보-tree 역사 증거로 보존한다.
- `quarantined` enum이 schema와 코드에 반영되고 T31/schema validation이 PASS.
- path guard old-code 재현과 new-code 거부 증거가 보존됨.
- T14 계약 positive 4/4 + negative 7/7 PASS.
- 실제 Registry/RUNS_ROOT/SWIFT 산출물이 staging되지 않음.
- `T8_GAP_REVIEW.md`의 10개 항목과 Gate가 문서에 존재.
- WSL ext4 시험은 별도 Gate로 남아 있음.
- `.gitignore` 수정 없이 `git add -f` 대상이 명시됨.

## 10. 예상 반론

**“코드를 GitHub에 올리면 T8이 완료 아닌가?”**  
아니다. GitHub 반영은 코드 보존·리뷰 단계다. WSL ext4 시험, schema 수정, last-good/early failure/TOCTOU 정책, O-01 승인이 남아 있다.

**“ZIP을 그대로 올리면 간단하지 않은가?”**  
ZIP은 diff·리뷰·테스트가 어렵고 binary가 커진다. Source tree와 결과 JSON을 올리고 ZIP은 SHA/provenance만 남기는 편이 낫다.

**“schema patch를 지금 적용하면 되지 않은가?”**  
적용 자체는 간단하지만, T31 재실행과 설계 문서 갱신이 필요하다. 코드 회수 commit과 계약 수정 commit을 분리해야 원인 추적이 쉽다.

**“T8 outbox가 없는데 통합해도 되나?”**  
T8의 로컬 실행 안전과 T14의 중앙 장부는 분리한다. 다만 outbox event contract는 T8 문서에 고정하고, 구현은 T14로 넘긴다.

## 11. 2026-12-12 보완 반영

이번 후보는 위 2절의 원본 SHA 표를 역사적 기록으로 유지하고, 아래 파일을 추가·수정했다.

### 11.1 추가 파일

| 파일 | 역할 |
|---|---|
| `GPT/scripts/t8/run_tests.py` | clean-clone orchestrator. tempfile scratch, Phase 2→adapter→Phase 3→safety, 명령/exit code/SHA 기록 |
| `GPT/scripts/t8/phase3/t8_pathguard.py` | YAML/command/symlink/existing RUN_DIR 경로 검사 |
| `GPT/scripts/t8/safety/run_safety_tests.py` | S01–S16 safety suite |
| `GPT/scripts/t8/schemas/T8_HOST_PROFILE_SCHEMA.json` | T11 Host Profile 계약 |
| `GPT/docs/T8_MULTI_PC_CONTRACT.md` | 전역 ID/outbox/Supabase 데이터 계약 |
| `GPT/docs/T8_SAFETY_TEST_PLAN.md` | safety 시험 계획·결과 |
| `GPT/evidence/T8_2026-12-12/` | 2026-12-12 46/46 rerun, path guard 회귀, T14 envelope 시험 |

### 11.2 수정 파일

- `t8_run_guard.py`: 기본 timeout 제거, `--kill-on-timeout`, heartbeat/stall diagnostics, path guard, fd exec, early failure.
- `t8_manifest.py`: `manifest_scope=early_failure`, `execution.monitor`, validator.
- `t8_registry.py`: finalize `manifest_scope`.
- `t8_common3.py`: `MANIFEST_SCOPES`에 `early_failure`.
- `T8_MANIFEST_SCHEMA.json`: early failure, monitor.
- `T8_REGISTRY_SCHEMA.json`: `quarantined`, `early_failure`.
- Phase 2/3 runners: clone-relative source, tempfile scratch, hardcoded path 제거.
- `fake_swift.py`: positional YAML 요구, `T8_FAKE_MODE` 기반 success/failure fixture.

### 11.3 Clean clone 재현 명령

```bash
# 1) 빈 디렉터리에 정본 clone
git clone https://github.com/soul047/SWIFT_0.git /tmp/SWIFT_0_clean
cd /tmp/SWIFT_0_clean

# 2) T12 patch, T8 patch를 순서대로 적용 (파일은 검토 후 제공)
git apply --check /path/to/T12_CLOSURE.patch
git apply /path/to/T12_CLOSURE.patch
git apply --check /path/to/T8_INTEGRATION.patch
git apply /path/to/T8_INTEGRATION.patch

# 3) 전체 시험
python3 GPT/scripts/t8/run_tests.py \
  --scratch /tmp/t8-clean-clone-run \
  --report-dir /tmp/t8-clean-clone-report

# 4) 결과 확인
python3 -c "import json;d=json.load(open('/tmp/t8-clean-clone-run/T8_CLEAN_CLONE_REPORT.json'));print(d['overall_pass'],d['phase2'],d['phase3'],d['safety'])"
```

기대 결과는 Phase 2 13/13, Phase 3 17/17, safety 16/16, overall **46/46 `True`**다. 이 명령은 실제 SWIFT, WSL, Supabase, 운영 Registry/RUNS_ROOT를 사용하지 않는다. 최신 증거는 `GPT/evidence/T8_2026-12-12/clean_clone_46/`에 있다.

### 11.4 Commit 분리

T12 patch는 T12 문서·증거만, T8 patch는 T8 scripts/docs/evidence만 포함한다. T8 patch는 T12 patch 뒤에 적용한다. master commit/push는 별도 승인 전 수행하지 않는다. 2026-12-12 최신 파일 목록·branch 이름·`git add -f` 대상·공유 문서 hunk 분리 원칙은 이 문서 7절과 `GPT/tickets/T8.md`에 기록한다.
