# T14 B7.1 실제 WSL 증거 독립 검증 보고서

작성: 2026-12-13 (KST)  
검증 대상 commit: `63926bc440ee587a221631303013667cf956040f`  
B7.1 코드·시험 commit: `79017b165ddcf167d389e07768631133bc0f407b`  
판정: **WSL_RUNTIME_PROTOTYPE_VALIDATED** / **OPERATIONAL_ADOPTION_DEFERRED**  
T8/T13/T14: **OPEN 유지**

## 1. 결론

사용자가 실제 WSL ext4에서 생성한 B7.1 증거 archive를 독립 검증했다. Archive SHA-256은 기대값과 정확히 일치했고, 안전한 추출, 7개 보고서, 158개 시험, SQLite 무결성·Foreign Key, canonical event bytes와 hash chain, Artifact 4개, Run/Attempt/Manifest/Summary, launch 4단계 증거, sync 7/7 및 incident/quarantine/orphan 0건이 모두 일치했다.

이 판정은 **WSL 런타임 프로토타입 증거의 독립 검증 통과**를 뜻한다. 운영 Registry/RUNS_ROOT 전환, 실제 SWIFT 계산, 실제 Supabase 연결, T13 storage semantics 검증을 완료했다는 뜻은 아니다. 따라서 운영 채택은 **DEFERRED**다.

| 항목 | 결과 |
|---|---|
| Archive SHA-256 | **MATCH** |
| 안전한 추출 | **PASS** (20 members, unsafe 0) |
| 7개 보고서 archive↔extracted SHA-256 | **7/7 MATCH** |
| T8 report 내부 source SHA-256 | **34/34 MATCH** |
| Schema/sample SHA-256 | **2/2 MATCH** |
| 전체 시험 | **158/158 PASS, failed 0** |
| SQLite `integrity_check` | **ok** |
| SQLite Foreign Key 위반 | **0** |
| Canonical event bytes/hash | **7/7** |
| Event hash chain | **7/7** |
| Artifact hash/size | **4/4** |
| `SHA256SUMS` 검증 | **3/3 OK** |
| Run/Attempt/Manifest/Summary | **일관성 PASS** |
| Launch 4단계 증거 | **일관성 PASS** |
| sync_state | **7/7 synced** |
| incident / quarantine / orphan | **0 / 0 / 0** |
| `swift_invoked` / `supabase_connected` | **false / false** |
| `auto_kill` / `auto_restart` | **false / false** |

## 2. 검증 대상과 경계

- Archive: `T14_B7_1_WSL_EVIDENCE_20261213.tar.gz`
- Archive size: **18,220 bytes**
- Archive SHA-256: `9974cf37a9bb2eff5e33b0bb66d10e42632a3f34a932270dcf652defec6cfdbf`
- Archive는 공개 저장소에 commit하지 않았다. 원본 SQLite, PID, boot ID, token, 절대경로도 공개하지 않았다.
- 검증은 archive를 새 격리 디렉터리에 안전하게 추출한 뒤 읽기 전용으로 수행했다. 원본 archive와 추출물은 수정하지 않았다.
- 이 검증은 **증거 패키지의 무결성**을 확인한다. 실제 WSL 커널·ext4·D: 물리 디스크 의미론을 새로 측정한 것은 아니다. 그 항목은 T13 1단계에서 별도로 조사한다.

## 3. 안전한 추출

| 확인 | 결과 |
|---|---|
| gzip 무결성 | PASS |
| Archive member 수 | 20 |
| 절대경로·`..` traversal | 0 |
| symlink / hardlink | 0 / 0 |
| device / FIFO | 0 / 0 |
| 추출 전용 디렉터리 사용 | PASS |
| 원본 archive 수정 | 없음 |

## 4. 내부 보고서 7개

Archive 안의 보고서 7개를 각각 추출본과 비교했다. **7/7 SHA-256 일치**했고 모두 JSON으로 parse됐다. 아래 hash는 archive 내부 bytes와 추출 bytes가 동일하다는 것을 확인한 값이다.

| 보고서 | SHA-256 |
|---|---|
| B7.1 results | `5421a6fe77cd15dc49e9434b2ba1525523318cc146f067408e9ed8018ec511a9` |
| B5 results | `9cd86fcceb9056009aa77122f733f20f7e5ea1905fa6572e4bec935e86f627ca` |
| B6 results | `b93db3d3f409b9c83c23626fb3604226293e41dc5c562a3d59b4d7d66d458d92` |
| Runtime results | `1c52c52ef040cb20278030a8617385bdf2ca51ff0a2a9a8f42a7e0e58763c956` |
| T8 clean-clone report | `414bdbad9bc5516b340948aae19f069f735ad13fbfb5f1119b32f69da0d8a280` |
| T14 schema results | `aabfbcdf2181cc52d6b4a186e9717fb1b2b85e3e06cc4443f4801ef7f1d110d6` |
| WSL dry-run result | `6b78cd0602d614bc7d8d294b4fd4668440198f6250d21b0eb1f6d77532ad9cbb` |

추가로 T8 보고서가 기록한 source file SHA-256 **34/34**가 현재 저장소의 파일과 일치했고, T14 schema report의 schema/sample SHA-256도 **2/2** 일치했다. WSL 시험 ID도 저장소의 역사 시험 ID와 같았다: B7 17개, B5 20개, B6 12개, runtime 52개.

## 5. 158개 시험

| Suite | 결과 | 실패 |
|---|---:|---:|
| B7.1 | **17/17 PASS** | 0 |
| B5 | **20/20 PASS** | 0 |
| B6 | **12/12 PASS** | 0 |
| B3/B4/Fault runtime | **52/52 PASS** | 0 |
| T8 Phase 2/3/Safety | **46/46 PASS** | 0 |
| T14 schema positive/negative | **11/11 PASS** | 0 |
| **합계** | **158/158 PASS** | **0** |

T8 세부는 Phase 2 **13/13**, Phase 3 **17/17**, Safety **16/16**이다. T14 schema는 positive **4/4**, negative **7/7**이다. 모든 suite의 `overall_pass`/gate가 true였고, 실패 test는 0건이었다.

## 6. SQLite 무결성과 상태

| 확인 | 결과 |
|---|---|
| `PRAGMA integrity_check` | `ok` |
| `PRAGMA foreign_key_check` | **0 violations** |
| journal mode | `wal` |
| hosts / runs / run_attempts / reservations | 1 / 1 / 1 / 1 |
| outbox_events / sync_state | 7 / 7 |
| incidents / quarantine_events / sync_state_orphans | 0 / 0 / 0 |
| Run status | `completed` |
| Attempt status | `completed` |
| Reservation status | `committed` |

## 7. Canonical event bytes와 hash chain

Event 7건의 `canonical_bytes`를 다시 읽어 `record_sha256`를 재계산했고, 7/7 일치했다. `payload_json`과 `producer_json`도 canonical JSON bytes와 7/7 일치했다. 첫 event의 `prev_record_sha256`은 null이고, 마지막 event까지 chain이 끊기지 않았다.

Event type 순서:

1. `run_reserved`
2. `attempt_started`
3. `artifact_recorded`
4. `artifact_recorded`
5. `artifact_recorded`
6. `artifact_recorded`
7. `attempt_completed`

## 8. Artifact 4개

| Artifact | Size | SHA-256 | 결과 |
|---|---:|---|---|
| `RUN_MANIFEST.json` | 523 | `cc80f25a2a20332de8ca44fee5bbcecbc56b0db2c42567d0d2046baffec736ed` | MATCH |
| `inputs/input.json` | 211 | `0de84a974583d5f46edb947441b2381efb1dc2a00ee41ef7d3bba660f9d70876` | MATCH |
| `artifacts/fake_output.txt` | 41 | `1ab30fbf3018238befa590c72165cd8a2ab636b54a87d3274d010083a16cb153` | MATCH |
| `SHA256SUMS` | 260 | `cb2a647d876ce9cd42bbe0b860943e6d4a4a1594b153d35608c05b954f48325a` | MATCH |

`SHA256SUMS`에는 3개 entry가 있고, `sha256sum -c SHA256SUMS`가 **3/3 OK**였다. Artifact event 4건의 relative path, size, SHA-256도 실제 파일과 모두 일치했다.

## 9. Launch 4단계 증거

`LAUNCH_INTENT.json`, `PROCESS_REGISTRATION.json`, `PROCESS_STARTING.json`, `LAUNCH_GO`가 모두 존재했고 서로 일관됐다.

- `LAUNCH_GO`는 정확히 3 bytes였고 SHA-256은 `c2fc355f2b52e01ea670dc8b27f1c8f3a268d68b4b399a0cf91544cb975792df`다.
- `LAUNCH_INTENT.json`의 SHA-256은 SQLite attempt의 `launch_intent_sha256`와 일치했다.
- Intent와 attempt의 run/attempt/attempt_no/command SHA-256/launch nonce/launcher가 일치했다.
- `PROCESS_STARTING.json`의 command canonical SHA-256은 intent, registration, attempt의 command SHA-256과 같았다.
- `PROCESS_REGISTRATION.json`의 PID, boot ID, process start ticks, run/attempt, nonce는 `PROCESS_STARTING.json`과 일치했다. PID·boot ID·token 값 자체는 이 보고서에 기록하지 않는다.
- Registration의 token SHA-256은 starting evidence의 token에서 재계산한 값과 일치했다.

## 10. Run/Attempt/Manifest/Summary

- SQLite run row와 `RUN_MANIFEST.json`의 run UID, display ID, host ID, stage, body, relative run path가 일치했다.
- Manifest의 command와 input SHA-256이 실제 input file과 일치했다.
- Manifest file SHA-256은 attempt row, reservation row, summary의 `manifest_sha256`과 모두 같았다.
- `RUN_SUMMARY.json`의 attempt UID, status, snapshot count 0, scientific computation false, `sha256sums_sha256`가 실제 파일과 일치했다.
- Summary의 `completed_event_id`는 outbox의 마지막 `attempt_completed` event ID와 같았다.
- Dry-run report의 status PASS, run/attempt completed, artifact count 4, manifest/SHA256SUMS hash, sync 7/7, remote run_events 7, artifacts 4, incidents 0, rejected 0이 SQLite와 일치했다.

## 11. Sync와 사고·격리

| 항목 | 결과 |
|---|---:|
| `sync_state` synced | **7/7** |
| chain_ok | **true** |
| retries / dead_letter / local_only | 0 / 0 / 0 |
| incidents | **0** |
| quarantine_events | **0** |
| sync_state_orphans | **0** |

FakeSupabase sync report의 `considered=7`, `sent=7`, `synced=7`도 일치했다. 실제 Supabase endpoint/key에는 연결하지 않았고, `supabase_connected=false`를 확인했다.

## 12. 안전 경계와 잔여 위험

- 실제 SWIFT 계산은 호출되지 않았다. `swift_invoked=false`다.
- 운영 Registry/RUNS_ROOT/Host Profile은 생성·전환하지 않았다.
- 기존 T4-1/T4-2 과학 원본과 완료 RUN_DIR은 수정·이동·삭제하지 않았다.
- 자동 kill/restart는 없었다. `auto_kill=false`, `auto_restart=false`다.
- Raw archive, SQLite, PID, boot ID, token, 절대경로는 이 증거 디렉터리에 포함하지 않았다.
- 이 검증은 사용자가 전달한 증거의 내부 무결성을 확인한 것이다. WSL ext4의 전원 손실·fsync 순서, `/proc` 권한, 실제 D: 물리 독립성, SQLite backup API restore는 아직 T13에서 측정해야 한다.
- T8/T13/T14는 계속 **OPEN**이다.

## 13. 재현성

검증 결과는 `WSL_VERIFICATION_RESULT.json`에 45개 check로 기록했다. `checks_passed=45`, `checks_failed=0`, `overall=true`다. 이 디렉터리의 `SHA256SUMS`는 README, 결과 JSON, 7개 report hash 목록을 검증한다.

## 14. 다음 단계

T13 1단계는 **읽기 전용 하드웨어·저장소 조사**다. 상세 절차는 `GPT/docs/T13_STORAGE_READONLY_STAGE1.md`에 작성했다. 이 단계에서는 파일 생성·이동·삭제, SWIFT 실행, Registry/RUNS_ROOT 생성, Supabase 변경을 하지 않는다. 첫 번째 명령만 실행하고 출력이 확인된 뒤 다음 단계로 진행한다.
