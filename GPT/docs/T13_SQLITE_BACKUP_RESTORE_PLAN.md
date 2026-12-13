# T13 SQLite Backup API 및 Restore-to-Scratch 검증 계획

작성: 2026-12-13 (KST)  
상태: **PLAN ONLY. 실제 운영 DB backup/restore는 별도 승인 전 금지.**  
관련: T13 Issue #13, `T13_T14_OPERATIONAL_CUTOVER_PLAN.md`, `T14_RUNTIME_PROTOTYPE_DESIGN.md`

## 1. 목적

WSL ext4의 로컬 SQLite Registry+Outbox를 운영 후보로 유지하려면, 단순 파일 복사가 아니라 **SQLite backup API로 일관된 snapshot을 만들고, 그 snapshot을 새 scratch 디렉터리에서 복원·검증**할 수 있어야 한다. 이 문서는 그 절차와 합격 기준을 정의한다. 실제 운영 DB에는 아직 적용하지 않는다.

## 2. 원칙

- Control plane은 WSL ext4에 둔다. D:와 Google Drive는 control plane이 아니다.
- 원본 DB는 read-only로 열고, backup API로 새 파일에 쓴다.
- `.sqlite3-wal`과 `.sqlite3-shm`만 따로 복사하지 않는다.
- Backup 파일은 원본과 다른 디렉터리에 새 이름으로 만든다. 기존 파일을 덮어쓰지 않는다.
- Restore는 production DB를 교체하지 않고 **새 scratch 디렉터리**에서 검증한다.
- 원본 DB, WAL, Outbox, 기존 RUN_DIR을 삭제·이동·재작성하지 않는다.
- 실제 backup/restore 명령은 사용자 승인 후 한 단계씩 실행한다.

## 3. 사전 조건

| 조건 | 확인 |
|---|---|
| 원본 DB 경로 | WSL ext4의 승인된 SQLite 파일 1개 |
| 활성 writer | 없음. maintenance 상태 기록 |
| WAL 모드 | `PRAGMA journal_mode`로 확인 |
| 여유 공간 | snapshot + restore 사본 + 20% headroom |
| 백업 대상 | 원본과 다른 디렉터리. 기존 파일 없음 |
| Host/run 상태 | active attempt 0 또는 명시적 freeze |
| 권한 | 원본 read-only, backup 디렉터리 신규 생성 |
| 증거 | 원본/백업/restore의 bytes, SHA-256, schema version, counts |

## 4. Backup API 절차

### B0 — Freeze

새 reservation과 write를 중지한다. Outbox sync는 drain하되, 원본 DB를 수정하는 maintenance 명령은 별도 승인 범위에서만 실행한다. Active attempt가 있으면 종료를 기다리고, 자동 kill/restart는 하지 않는다.

### B1 — 원본 식별

```bash
sqlite3 "$T14_DB" "PRAGMA journal_mode; PRAGMA user_version; PRAGMA integrity_check;"
```

기록할 값:

- `journal_mode` (`wal` 예상)
- `user_version`
- `integrity_check` (`ok` 기대)
- DB bytes, SHA-256
- 마지막 canonical event의 `event_id`, `record_sha256`
- `outbox_events`, `sync_state`, `runs`, `run_attempts`, `reservations`, `incidents`, `quarantine_events` count

`$T14_DB`는 실제 운영 DB 경로를 공개 문서에 쓰지 않기 위한 환경변수다. 실제 실행 시 사용자 승인된 경로를 사용한다.

### B2 — Backup API snapshot

다음 Python 조각은 원본을 read-only로 열고, 새 파일에 SQLite backup API로 복사한다.

```python
import sqlite3
from pathlib import Path

source = Path(source_path).expanduser().resolve()
backup = Path(backup_path)
if backup.exists():
    raise SystemExit("backup path already exists")

src = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)
dst = sqlite3.connect(backup)
try:
    dst.execute("PRAGMA journal_mode=DELETE")
    src.backup(dst, pages=256, sleep=0.05)
    dst.commit()
    dst.execute("PRAGMA integrity_check").fetchone()
finally:
    dst.close()
    src.close()
```

`pages=256`과 `sleep=0.05`는 긴 backup 중 writer가 끼어들 여지를 줄이기 위한 값이다. 실제 DB 크기와 WAL 상태를 보고 조정한다. Backup API는 `.backup` 명령과 동등한 페이지 단위 snapshot을 만든다.

### B3 — Backup 검증

```bash
sha256sum "$T14_BACKUP"
sqlite3 "$T14_BACKUP" "PRAGMA integrity_check; PRAGMA foreign_key_check; PRAGMA user_version;"
```

Python으로도 다음을 확인한다.

- `PRAGMA integrity_check` = `ok`
- `PRAGMA foreign_key_check` 결과 0행
- `PRAGMA user_version`이 원본과 같음
- table별 count가 원본과 같음
- 마지막 event `event_id`/`record_sha256`/chain head가 원본과 같음
- backup bytes와 SHA-256 기록
- 원본과 backup의 SHA-256은 다를 수 있음(파일 레이아웃 차이). **데이터 일관성**은 count/chain/integrity로 판정한다.

### B4 — Restore-to-scratch

원본 DB를 교체하지 않는다. Backup 파일을 새 restore 디렉터리에 복사하고, read-only로 열어 동일한 검증을 수행한다.

```bash
mkdir -p "$T13_RESTORE_DIR"
cp --no-clobber "$T14_BACKUP" "$T13_RESTORE_DIR/T14_RUNTIME.restored.sqlite3"
sha256sum "$T13_RESTORE_DIR/T14_RUNTIME.restored.sqlite3"
sqlite3 "$T13_RESTORE_DIR/T14_RUNTIME.restored.sqlite3" \
  "PRAGMA query_only=ON; PRAGMA integrity_check; PRAGMA foreign_key_check;"
```

`cp --no-clobber`는 기존 restore 파일을 덮어쓰지 않는다. Restore 파일은 원본과 다른 이름을 사용한다. 검증이 끝나면 restore 파일을 production 경로로 이동하지 않는다.

### B5 — Application-level read-only query

SQLite CLI 검증만으로 끝내지 않는다. 실제 runtime 코드의 read-only query 또는 최소한 다음을 수행한다.

- `runs`/`run_attempts`/`artifacts`를 run_uid로 조회
- 마지막 event chain head 조회
- `sync_state` pending/synced count 조회
- Host Profile version 조회
- 예상 schema version과 다르면 중단

## 5. Backup manifest

각 backup 디렉터리에 `BACKUP_MANIFEST.json`과 `SHA256SUMS`를 만든다.

```json
{
  "schema_version": "t13.sqlite_backup.v1",
  "backup_id": "T13_BACKUP_<UTC>_<short_id>",
  "created_utc": "2026-12-13T00:00:00Z",
  "source_host_id": "<host>",
  "source_db_bytes": 0,
  "source_db_sha256": "<sha>",
  "snapshot_bytes": 0,
  "snapshot_sha256": "<sha>",
  "journal_mode": "wal",
  "user_version": 1,
  "integrity_check": "ok",
  "foreign_key_violations": 0,
  "table_counts": {},
  "last_event_id": "<uuid>",
  "last_record_sha256": "<sha>",
  "restore": {
    "performed": true,
    "restore_sha256": "<sha>",
    "integrity_check": "ok",
    "counts_match": true,
    "chain_head_match": true
  },
  "secrets_scan": "pass",
  "absolute_paths_published": false
}
```

`SHA256SUMS`는 snapshot, manifest, 필요하면 event export를 검증한다. Manifest에는 token, PID, boot ID, service-role key, 절대경로를 넣지 않는다.

## 6. 합격 기준

| Gate | 통과 조건 |
|---|---|
| B0 | active writer 0, freeze 기록 |
| B1 | 원본 `integrity_check=ok`, FK 0 |
| B2 | backup 파일 새로 생성, 기존 파일 덮어쓰기 0 |
| B3 | backup `integrity_check=ok`, FK 0, count/chain 일치 |
| B4 | restore `integrity_check=ok`, FK 0, count/chain 일치 |
| B5 | runtime read-only query 성공 |
| Manifest | SHA256SUMS 검증, 비밀정보·절대경로 없음 |
| 실패 시 | 원본 DB 유지, backup/restore는 quarantine, 자동 삭제 없음 |

## 7. 실패와 Rollback

- Backup API가 실패하면 원본 DB를 수정하지 않고 중단한다.
- Backup 검증이 실패하면 그 파일을 `FAILED_BACKUP`으로 표시하고, production에 사용하지 않는다.
- Restore 검증이 실패하면 restore 파일을 `QUARANTINED_RESTORE`로 표시하고, 원본 DB를 그대로 둔다.
- 원본 DB를 backup으로 덮어쓰는 자동 rollback은 하지 않는다.
- 실제 cutover rollback은 `T13_T14_OPERATIONAL_CUTOVER_PLAN.md`의 C4 절차를 따른다.
- 실패한 backup/restore 파일은 증거로 보존하고, 삭제는 별도 승인 후 수동으로 한다.

## 8. Google Drive handoff

이 문서의 snapshot이 성공한 뒤에만 Google Drive 독립 백업 후보로 넘긴다. 업로드·재다운로드·SHA-256 비교는 `T13_GOOGLE_DRIVE_BACKUP_DESIGN.md`를 따른다. Google Drive에 올라갔다는 사실만으로 backup 완료를 선언하지 않는다.

## 9. 승인 경계

이 계획은 아직 실행되지 않았다. 실제 운영 DB backup/restore, Google Drive upload, production DB 교체는 별도 승인 전 금지한다. Sandbox에서 synthetic DB로 backup API를 연습하는 것은 가능하지만, 그 결과를 운영 검증으로 표시하지 않는다.

Manus sandbox에서 synthetic SQLite DB로 위 B2 조각을 1회 연습했다. `integrity_check=ok`, `foreign_key_check=[]`, `runs/events` count 1/1이었다. 이는 조각의 문법·API 동작 확인일 뿐이며, 실제 운영 DB backup/restore나 T14 schema 검증이 아니다.
