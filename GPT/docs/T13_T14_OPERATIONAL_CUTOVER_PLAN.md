# T13/T14 Operational Cutover, Backup, and Rollback Plan

작성: 2026-12-13 (KST)  
상태: **READ-ONLY DESIGN. 실행·승인 아님.**  
관련: T13 Issue #13, T14 Issue #14, `DECISION-T14-STORAGE-002`, `T14_SUPABASE_INTERFACE_CONTRACT.md` v1.1

## 1. 결론

T13/T14의 운영 전환은 한 번에 하지 않는다. **WSL ext4의 로컬 SQLite Registry+Outbox를 control plane으로 유지하고, D:는 data plane으로만 사용하며, Supabase는 검증된 event만 받는 remote ledger/projection으로 제한한다.** 전환은 “백업 검증 → shadow read-only → write freeze → SQLite cutover → fake runner 검증 → 필요 시 rollback” 순서로 진행한다. 어느 단계에서도 기존 JSONL/JSON 증거, T4-1/T4-2 원본, 완료 RUN_DIR을 수정·삭제·이동하지 않는다.

현재 판정은 **설계 완료, 운영 전환 DEFERRED**다. 실제 WSL ext4 의미론, 실제 Supabase schema/RPC/RLS, 실제 PC별 인증은 아직 검증되지 않았다.

## 2. 저장 역할과 금지선

| 계층 | 위치 | 역할 | 금지 |
|---|---|---|---|
| Control plane | WSL ext4 | SQLite Registry+Outbox, lock, reservation, attempt 상태, launch intent | D:/Windows 공유 폴더에 두지 않는다 |
| Data plane | `D:\SWIFT_DATA` (`/mnt/d/SWIFT_DATA`) | 대용량 staging, render work, final MP4, archive copy | scientific raw의 유일한 사본으로 쓰지 않는다 |
| Remote ledger | Supabase PostgreSQL | immutable event ledger, projection, incident, artifact reference | PC에서 직접 table upsert하지 않는다 |
| Independent backup | 별도 물리 볼륨/승인된 remote/offline | SQLite·manifest·control metadata의 복구 사본 | 같은 D: 볼륨의 다른 폴더를 독립 백업이라고 부르지 않는다 |

D:가 WSL ext4와 같은 물리 디스크이거나, mount semantics가 검증되지 않았거나, `flock`/rename/fsync가 보장되지 않으면 control plane으로 승격하지 않는다. 이 판정은 T13의 실제 측정 결과로만 뒤집을 수 있다.

## 3. 독립 백업 설계

### 3.1 백업 단위

| 단위 | 내용 | 생성 방식 | 검증 |
|---|---|---|---|
| SQLite snapshot | `T14_RUNTIME.sqlite3`의 일관된 사본 | SQLite backup API 또는 `VACUUM INTO`, WAL checkpoint 후 | `integrity_check`, `foreign_key_check`, schema version, table별 count |
| Event export | canonical JSONL export + 마지막 `record_sha256` | 읽기 전용 export | line count, event_id 중복 0, hash chain head 일치 |
| Control metadata | Host Profile, config version, reservation/attempt 목록 | 읽기 전용 dump | 원본과 count/ID 비교 |
| Artifact manifest | RUN_MANIFEST, SHA256SUMS, LAUNCH_INTENT, PROCESS_REGISTRATION | 파일 단위 copy | bytes/SHA-256 일치 |
| Restore report | 복구 절차·도구 version·검증 결과 | restore-to-scratch | 앱 수준 read-only query 성공 |

SQLite의 `.sqlite3-wal`/`.sqlite3-shm`만 따로 복사하지 않는다. 반드시 backup API 또는 checkpoint된 snapshot을 사용한다. 백업 파일은 원본과 다른 이름·다른 디렉터리에 만들고, 기존 파일을 덮어쓰지 않는다.

### 3.2 백업 package

```text
T14_BACKUP_<UTC>_<run_uid_prefix>/
  BACKUP_MANIFEST.json
  T14_RUNTIME.sqlite3
  events.jsonl
  control/
    host_profile.json
    reservations.json
    attempts.json
  artifacts/
    RUN_MANIFEST.json
    SHA256SUMS
  RESTORE_REPORT.json
  SHA256SUMS
```

`BACKUP_MANIFEST.json`에는 최소한 다음을 기록한다.

- backup 생성 UTC, 도구 version, source host_id, schema version
- 원본 DB bytes/SHA-256, snapshot bytes/SHA-256
- `integrity_check`, `foreign_key_check`, event count, chain head
- artifact 파일 수와 bytes 합계
- restore 대상 경로(상대경로만), restore 결과
- 비밀정보·token·절대경로가 없다는 검사 결과

### 3.3 독립성 기준

| 기준 | 통과 조건 |
|---|---|
| 물리 독립성 | 원본 WSL ext4와 다른 physical disk, 또는 승인된 remote/offline destination |
| 논리 독립성 | 같은 볼륨의 단순 복사가 아님 |
| 접근 독립성 | 원본 PC 장애 시 다른 장치에서 읽을 수 있음 |
| 복구 가능성 | restore-to-scratch에서 `integrity_check=ok`, event count/chain 일치 |
| 보존성 | 최소 2세대, cutover 전 1세대 + 직후 1세대. 자동 삭제 금지 |

D:의 `06_BACKUPS`는 same-volume copy다. 이것만으로 independent backup을 대체하지 않는다. 외부 SSD, NAS, 승인된 object storage 중 하나를 T13에서 실제로 검증한 뒤에만 “독립 백업”으로 표시한다.

## 4. SQLite cutover 절차

### Phase C0 — 사전 동결과 증거

1. 새 reservation을 중지하고 maintenance 상태를 기록한다.
2. active attempt가 있으면 종료를 기다린다. **자동 kill/restart는 하지 않는다.**
3. outbox sync를 drain하고 마지막 chain head를 기록한다.
4. 기존 JSON Registry/JSONL을 읽기 전용으로 export하고 bytes/SHA를 기록한다.
5. SQLite snapshot과 독립 백업을 만든다.

통과 조건: `integrity_check=ok`, `foreign_key_check=[]`, event count/chain head 일치, 백업 SHA 일치, active attempt 0.

### Phase C1 — Shadow read-only

1. 실제 WSL ext4에서 Host Profile fixture와 fake runner를 사용한다. 실제 SWIFT는 호출하지 않는다.
2. 기존 JSONL과 SQLite export를 같은 event sequence로 비교한다.
3. reservation → prepared attempt → fake process → artifact → completion을 한 번 수행한다.
4. SyncWorker는 실제 Supabase가 아니라 FakeSupabase로만 검증한다.

통과 조건: event type/sequence/idempotency_key/record_sha256 전부 일치, duplicate/quarantine 0, transaction 밖의 write 0.

### Phase C2 — Write freeze와 최종 snapshot

1. C0 이후 새 write가 없는지 확인한다.
2. 최종 SQLite snapshot과 JSONL export를 만든다.
3. 최종 chain head, count, SHA를 `CUTOVER_EVIDENCE.json`에 기록한다.
4. 원본 JSONL/JSON은 read-only로 seal한다. 삭제·이동·재작성하지 않는다.

통과 조건: C0와 C2의 count/chain head가 같고, snapshot SHA가 backup manifest와 같다.

### Phase C3 — SQLite 단일 write 전환

1. runtime config의 Registry backend를 `sqlite`로 바꾼다. 경로는 WSL ext4의 새 파일 하나다.
2. 새 `run_uid` 예약 1건을 수행하고, `run_reserved` event 1건과 sync_state 1건이 같은 transaction에 commit되는지 확인한다.
3. event chain, immutable trigger, foreign key, backup/restore를 다시 확인한다.
4. 실패하면 즉시 C4 rollback으로 간다.

통과 조건: 새 DB에서 `integrity_check=ok`, `foreign_key_check=[]`, chain 1/1, trigger UPDATE/DELETE 차단, JSONL export와 동일 event 1건.

### Phase C4 — Rollback

Rollback은 “이전 JSONL로 되돌린다”가 아니라 **SQLite write를 멈추고, 전환 전에 seal한 control plane을 다시 읽기 전용으로 사용하는 것**이다.

1. 새 runtime을 중지하고 maintenance 상태를 유지한다.
2. SQLite를 `CUTOVER_FAILED`로 seal한다. 삭제하지 않는다.
3. config를 이전 backend/path로 되돌린다.
4. 전환 전 JSONL/JSON과 마지막 chain head를 재검증한다.
5. SQLite에서 발생한 event를 수동 reconciliation queue로 옮긴다. 자동 재작성·자동 merge는 금지한다.
6. rollback 사유, 시각, 실패 단계, 보존 파일 SHA를 incident로 기록한다.

Rollback trigger는 다음과 같다.

| Trigger | 조치 |
|---|---|
| `integrity_check` 실패 | 즉시 rollback |
| chain head/count 불일치 | 즉시 rollback |
| event 누락, 중복, 설명되지 않는 quarantine | 즉시 rollback |
| reservation/attempt가 2개 이상의 source에 존재 | 즉시 rollback |
| WAL checkpoint/backup 실패 | cutover 중단 |
| `/mnt/d`가 control plane 경로로 사용됨 | cutover 중단 |
| sync가 실제 Supabase에 연결됨 | cutover 중단, incident |
| active attempt를 자동 kill해야만 진행 가능 | cutover 중단 |

## 5. Supabase 인터페이스 원칙

상세 RPC/auth/오류 계약은 `GPT/docs/T14_SUPABASE_INTERFACE_CONTRACT.md` v1.1을 정본으로 사용한다. 이 절은 cutover 관점의 요약이다.

### 5.1 단일 ingest RPC

PC는 Supabase table에 직접 `insert`/`upsert`하지 않는다. 오직 하나의 RPC, 예를 들어 `ingest_run_event(event jsonb)`만 호출한다.

RPC는 다음을 한 transaction에서 수행한다.

1. `event_id` unique 확인
2. 같은 `event_id` + 같은 canonical payload → `duplicate`
3. 같은 `event_id` + 다른 payload → `conflict`/quarantine
4. remote ledger append
5. run/attempt/artifact projection 갱신
6. remote sequence/ack 반환

RPC는 `SECURITY DEFINER`로 고정된 `search_path`를 사용하고, 입력의 host_id/run_uid/attempt_uid를 서버 측에서 검증한다. PC가 임의로 projection을 덮어쓰는 경로를 만들지 않는다.

### 5.2 Remote ledger와 projection의 원자성

Remote ledger는 append-only다. Projection은 같은 transaction 안에서만 갱신한다. Ledger와 projection이 어긋나면 projection을 ledger에서 재구성할 수 있어야 하며, PC가 projection을 직접 수정하는 API는 제공하지 않는다.

### 5.3 PC-scoped limited auth

| 원칙 | 구현 방향 |
|---|---|
| PC별 제한 인증 | host별 Supabase Auth user 또는 host_id claim이 있는 제한 JWT |
| RLS | `host_id = auth.jwt()->>'host_id'` 범위만 허용 |
| 최소 권한 | ingest RPC 실행 권한만 부여. table direct write 권한 없음 |
| Service role 금지 | PC 환경변수·스크립트·로그에 service-role key를 두지 않는다 |
| Key 분리 | public anon key와 제한 JWT를 사용하고, secret은 OS keychain/secret store에 둔다 |
| 감사 | RPC 호출 host_id, event_id, 결과(accepted/duplicate/conflict)를 기록 |

Service-role key는 서버 측 migration/운영 작업에만 사용하고, PC runtime에는 절대 배포하지 않는다. PC가 탈취돼도 다른 host의 ledger를 읽거나 projection을 바꿀 수 없어야 한다.

### 5.4 Direct upsert 우회 금지

다음은 금지한다.

- PC에서 `runs`, `run_attempts`, `outbox_events`, `artifacts` table에 직접 `upsert`
- service-role key를 PC config에 저장
- RPC를 거치지 않고 projection만 갱신
- conflict를 `on conflict do update`로 조용히 덮어쓰기
- remote ledger event를 삭제하거나 payload를 재작성

### 5.5 Local-first와 장애 시

Supabase 장애는 로컬 실행을 막지 않는다. event는 SQLite Outbox에 durable하게 남고, `sync_state`는 pending/retry/dead-letter를 구분한다. 네트워크 복구 후 같은 `event_id`로 재전송하며, RPC가 idempotent하게 duplicate를 반환해야 한다. 응답 유실 시에도 재전송 결과가 같아야 한다. 로컬 Outbox를 지우는 것은 remote ack와 검증이 끝난 뒤 별도 승인으로만 가능하다.

## 6. T13 storage validation과의 연결

T13에서 다음을 실제 WSL/Windows 환경에서 측정한 뒤 C1을 시작한다.

| 항목 | 측정 |
|---|---|
| mount | `/mnt/d` mount option, DrvFs/9p 여부, permission |
| filesystem | WSL ext4와 D:의 filesystem/volume serial/physical disk 관계 |
| capacity | free space, projected output headroom |
| IO | large sequential, many-small-file, HDF5 read/write benchmark |
| semantics | create/read/write/copy/rename/fsync/symlink/concurrent writer/interrupted copy |
| HDF5 | open/read, archive copy 후 SHA 동일성 |
| backup | restore-to-scratch, `integrity_check`, chain replay |

이 측정 전에는 D:를 control plane으로 쓰지 않는다. 측정 결과가 좋아도 “D:가 ext4보다 빠르다”는 이유만으로 SQLite를 D:로 옮기지 않는다. Control plane은 WSL ext4에 둔다는 기본 원칙을 유지한다.

B7 launch 경로의 실제 WSL 재검증 명령은 `GPT/docs/T14_B7_WSL_REVALIDATION.md`에 분리했다. 이 명령은 temp-only이며 실제 WSL 실행은 별도 승인 전 금지다.

### 6.1 T13 1단계 — 읽기 전용 하드웨어·저장소 조사 (2026-12-13)

T13의 첫 단계는 운영 전환이 아니라 현재 PC의 저장 구조를 기록하는 **읽기 전용 조사**다. 상세 절차와 중단 조건은 `GPT/docs/T13_STORAGE_READONLY_STAGE1.md`에 작성했다. 이 단계에서는 파일 생성·이동·삭제, 디스크/파티션/mount 변경, `fsck`/`mkfs`, WSL 배포판 이전, 운영 Registry/RUNS_ROOT 생성, SWIFT 실행, Supabase 변경을 하지 않는다.

확인 범위는 Windows 물리 디스크와 C:/D: 파티션의 DiskNumber 관계, 볼륨 파일시스템과 여유 공간, WSL VHDX 위치, WSL ext4의 `findmnt`/`df`/`lsblk`, `/mnt/d`의 FSTYPE·mount options·여유 공간이다. 모든 출력은 채팅으로만 전달하고 파일로 저장하지 않는다.

첫 번째 명령은 다음 하나다. 실행 전에 WSL 터미널인지 확인하고, 출력이 끝난 뒤 다음 명령으로 넘어간다.

```bash
powershell.exe -NoProfile -Command "Get-Disk | Select-Object Number,FriendlyName,SerialNumber,Size,PartitionStyle,BusType,HealthStatus,OperationalStatus | Format-Table -AutoSize"
```

1단계 종료 판정은 `READONLY_BASELINE_RECORDED`, `PARTIAL_READONLY_BASELINE`, 또는 `BLOCKED`다. C:와 D:가 같은 DiskNumber이면 `C_D_SAME_PHYSICAL_DISK`으로 기록하고, D:를 독립 백업으로 부르지 않는다. WSL ext4 FSTYPE가 `ext4`가 아니거나 Avail이 5 GiB 미만이면 2단계로 넘어가지 않는다. 1단계 통과는 운영 전환 승인이 아니며, G0는 사용자가 기록표를 검토한 뒤에만 갱신한다.

### 6.2 T13 1단계 실제 결과 — 2026-12-13

사용자가 실제 Windows/WSL에서 읽기 전용으로 확인한 결과는 `GPT/evidence/T13_2026-12-13/`에 기록했다. Manus가 사용자 PC에서 실행한 것은 아니다.

| 항목 | 결과 |
|---|---|
| C: | Disk 1, TS512GSSD370S, SATA SSD, NTFS, 475.347 GiB, free 73.200 GiB |
| D: | Disk 0, WDC WD10EZEX-22MFCA0, SATA HDD, NTFS, 931.496 GiB, free 914.765 GiB |
| C:/D: 물리 관계 | **`C_D_DIFFERENT_PHYSICAL_DISK`** |
| `/mnt/d` | FSTYPE `9p`, `rw,noatime,...` |
| `D:\SWIFT_DATA` | 존재, 파일 0개, `du` 0, `df` 932G/17G/915G/2% |
| WSL ext4 | `/dev/sdd`, target `/`, FSTYPE `ext4`, 1007G/6.4G/950G/1% |
| 1단계 판정 | **`READONLY_BASELINE_RECORDED`** |

WSL ext4의 950G는 **guest 가상 여유 공간**이며, Windows host의 실제 여유 C: 73.200 GiB, D: 914.765 GiB와 구분한다. D:는 data plane 후보로는 충분한 여유가 있지만, D:의 POSIX 의미론은 아직 측정되지 않았다. 따라서 D:를 control plane으로 승격하지 않는다. 다음 순서는 다음과 같다.

1. WSL ext4에서 `findmnt -T "$HOME"`와 `df -hT "$HOME"`를 읽기 전용으로 확인한다. **완료: `/dev/sdd`, ext4, 950G avail.**
2. `GPT/scripts/t13/t13_fs_semantics.py`를 ext4에서 `--plan`으로 먼저 검증한다.
3. 사용자 승인 후 ext4 write test를 실행한다.
4. ext4 결과를 검토한 뒤 D: DrvFs에서 `--plan`과 별도 승인된 write test를 실행한다.
5. SQLite backup API와 restore-to-scratch, Google Drive 재다운로드 검증으로 넘어간다.

시험 설계는 `GPT/docs/T13_FS_SEMANTICS_TEST_DESIGN.md`, SQLite 계획은 `GPT/docs/T13_SQLITE_BACKUP_RESTORE_PLAN.md`, Google Drive 설계는 `GPT/docs/T13_GOOGLE_DRIVE_BACKUP_DESIGN.md`에 있다. 어떤 단계도 아직 운영 전환이 아니다.

## 7. 승인 Gate

| Gate | 조건 | 담당 |
|---|---|---|
| G0 | T13 Stage 1 read-only baseline 기록 + write semantics 완료 (read-only baseline 완료, write semantics pending — 현재 **PARTIAL**) | Manus/사용자 |
| G1 | 독립 백업 restore 성공 | Manus |
| G2 | SQLite cutover shadow 검증 | Manus |
| G3 | Supabase schema/RPC/RLS 적용 | ChatGPT |
| G4 | 실제 DB read-only dry-run → 1건 ingest → duplicate replay | Manus/ChatGPT |
| G5 | 사용자 운영 전환 승인 | 사용자 |
| G6 | 실제 WSL 운영 적용 후 rollback rehearsal | Manus |

G5 전에는 운영 Registry/RUNS_ROOT를 만들지 않는다. G6 전에는 “운영 전환 완료”라고 선언하지 않는다. T8/T14는 계속 OPEN이다.

## 8. 하지 않는 것

이 문서는 설계다. 실제 SQLite 파일, 운영 Registry/RUNS_ROOT, 실제 Host Profile, 실제 Supabase schema/RPC/RLS, 실제 SWIFT 계산, D: migration, Flask 재시작을 수행하지 않는다. 기존 T4-1/T4-2 원본, 완료 RUN_DIR, T12 evidence, JSONL/JSON bytes를 수정·이동·삭제하지 않는다.

`GPT/scripts/t13/t13_fs_semantics.py`는 준비됐지만 사용자 PC에서 쓰기 시험을 실행하지 않았다. `T13_SQLITE_BACKUP_RESTORE_PLAN.md`와 `T13_GOOGLE_DRIVE_BACKUP_DESIGN.md`도 계획/설계이며, 실제 backup·restore·upload·download는 별도 승인 전 금지한다.
