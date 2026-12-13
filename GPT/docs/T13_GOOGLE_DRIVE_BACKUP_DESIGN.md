# T13 Google Drive 독립 백업 후보 설계

작성: 2026-12-13 (KST)  
상태: **CANDIDATE ONLY. 실제 업로드·재다운로드·복원은 별도 승인 전 금지.**  
관련: T13 Issue #13, `T13_SQLITE_BACKUP_RESTORE_PLAN.md`, `DATA_LIFECYCLE_POLICY.md`

## 1. 역할

Google Drive(또는 사용자가 “구글 클라우드 저장 공간”이라고 부르는 동일 계정의 저장소)는 WSL ext4와 D:와 물리적으로 분리된 **remote independent backup candidate**로 채택한다. 그러나 다음 이유로 아직 “독립 백업 완료”가 아니다.

- 실제 upload가 없다.
- 실제 re-download가 없다.
- SHA-256 비교가 없다.
- SQLite restore-to-scratch가 없다.
- Google 계정 탈취·실수 삭제·동기화 클라이언트 삭제 위험이 평가되지 않았다.

따라서 상태는 **CANDIDATE_ONLY**다.

## 2. 저장 구조

로컬 backup package:

```text
$HOME/T13_BACKUPS/<backup_id>/
  BACKUP_MANIFEST.json
  T14_RUNTIME.sqlite3
  SHA256SUMS
  SHA256SUMS.sha256
  events.jsonl                 # 선택: canonical export
  control/                     # 선택: host profile/reservation/attempt dump
```

Remote folder:

```text
gdrive:SWIFT_0_BACKUPS/<host_id>/<backup_id>/
  BACKUP_MANIFEST.json
  T14_RUNTIME.sqlite3
  SHA256SUMS
  SHA256SUMS.sha256
  events.jsonl
  control/
```

`backup_id`는 `T13_BACKUP_<UTC compact>_<short random>` 형식의 고유 값이다. 같은 ID를 재사용하지 않는다. `host_id`는 공개 가능한 논리 ID이며, Windows 사용자명·절대경로·PC serial을 넣지 않는다.

## 3. 버전 보존 원칙

| 원칙 | 구현 |
|---|---|
| 덮어쓰기 금지 | 모든 backup은 새 `backup_id` 디렉터리 |
| 원격 삭제 금지 | `rclone sync` 금지, `rclone delete`/`purge` 금지 |
| 업로드 불변성 | `rclone copy --immutable` 사용 |
| 최소 2세대 | cutover 전 1세대 + 직후 1세대 보존 |
| 자동 정리 금지 | 보존 기간·삭제는 사용자 수동 승인 |
| 무결성 | 로컬 SHA256SUMS + 재다운로드 SHA-256 비교 |
| 삭제 위험 | Google Drive 휴지통/버전 기록은 삭제 방지책이 아니다 |

Google Drive의 파일 버전 기록과 휴지통은 편의 기능이지 WORM(불변 저장)이 아니다. 계정 탈취, 공유 링크 오남용, 동기화 클라이언트의 실수, `rclone sync` 한 번으로 삭제될 수 있다. 따라서 “Google Drive에 있으니 안전하다”고 판정하지 않는다.

## 4. 업로드 절차

### G0 — Local snapshot 성공

`T13_SQLITE_BACKUP_RESTORE_PLAN.md`의 B0–B4를 통과한 로컬 package만 upload 후보로 인정한다. `BACKUP_MANIFEST.json`의 `restore.performed=true`가 아니면 upload하지 않는다.

### G1 — Local hash seal

```bash
cd "$LOCAL_BACKUP"
find . -type f ! -name SHA256SUMS ! -name SHA256SUMS.sha256 ! -name SHA256SUMS.new -print0 \
  | sort -z | xargs -0 sha256sum > SHA256SUMS.new
mv SHA256SUMS.new SHA256SUMS
sha256sum SHA256SUMS > SHA256SUMS.sha256
sha256sum -c SHA256SUMS
sha256sum -c SHA256SUMS.sha256
```

`SHA256SUMS`가 manifest와 DB를 검증하고, `SHA256SUMS.sha256`이 `SHA256SUMS`를 검증하는 detached seal 구조를 사용한다. manifest 안에 `SHA256SUMS`의 hash를 넣으면 manifest가 다시 바뀌어 순환하므로 넣지 않는다.

### G2 — Upload without deletion

```bash
rclone copy "$LOCAL_BACKUP" \
  "gdrive:SWIFT_0_BACKUPS/$HOST_ID/$BACKUP_ID" \
  --immutable \
  --checksum \
  --stats-one-line \
  --log-file "$HOME/T13_BACKUPS/logs/${BACKUP_ID}.upload.log"
```

금지:

- `rclone sync` (원격 삭제 발생)
- `rclone delete`, `rclone purge`
- `--drive-use-trash=false` 같은 위험 옵션
- 기존 `backup_id` 폴더에 덮어쓰기
- service account key/JSON을 repo나 로그에 저장

### G3 — Remote listing

```bash
rclone lsjson "gdrive:SWIFT_0_BACKUPS/$HOST_ID/$BACKUP_ID" \
  --hash --files-only > "$HOME/T13_BACKUPS/logs/${BACKUP_ID}.remote.json"
```

확인:

- 파일 이름·size가 local manifest와 일치
- `BACKUP_MANIFEST.json`, `T14_RUNTIME.sqlite3`, `SHA256SUMS`, `SHA256SUMS.sha256` 존재
- Google Drive가 제공하는 hash는 MD5일 수 있으므로 SHA-256으로 오인하지 않음

## 5. 재다운로드와 SHA-256 비교

### G4 — Download to new scratch

```bash
mkdir -p "$HOME/T13_RESTORE/$BACKUP_ID"
rclone copy \
  "gdrive:SWIFT_0_BACKUPS/$HOST_ID/$BACKUP_ID" \
  "$HOME/T13_RESTORE/$BACKUP_ID" \
  --immutable \
  --checksum
```

`$HOME/T13_RESTORE/$BACKUP_ID`는 새 디렉터리여야 한다. 기존 파일이 있으면 덮어쓰지 말고 중단한다.

### G5 — Local SHA-256 comparison

```bash
cd "$HOME/T13_RESTORE/$BACKUP_ID"
sha256sum -c SHA256SUMS
sha256sum -c SHA256SUMS.sha256
```

다운로드본의 SHA-256이 local `SHA256SUMS`와 모두 일치해야 한다. Google Drive의 MD5가 아니라 **다운로드 후 로컬에서 계산한 SHA-256**을 정본으로 사용한다.

### G6 — SQLite read-only verification

```bash
sqlite3 T14_RUNTIME.sqlite3 \
  "PRAGMA query_only=ON; PRAGMA integrity_check; PRAGMA foreign_key_check; PRAGMA user_version;"
```

추가 확인:

- table counts가 `BACKUP_MANIFEST.json`과 일치
- 마지막 event_id/record_sha256/chain head 일치
- runtime read-only query 성공
- schema version 일치

## 6. 삭제 위험 통제

| 위험 | 통제 |
|---|---|
| Google 계정 탈취 | 2FA, 전용 계정/폴더, 최소 OAuth scope, 복구 수단 보관 |
| 공유 링크 오남용 | 링크 공유 금지, 특정 계정만 접근 |
| `rclone sync` 실수 | `sync` 금지, `copy --immutable`만 사용 |
| 동기화 클라이언트 삭제 | Google Drive 데스크톱 동기화 폴더에 backup을 두지 않음 |
| 실수로 폴더 삭제 | 고유 backup_id, 2세대 보존, 삭제 전 수동 승인 |
| 공급자 장애 | local snapshot + 별도 offline 후보 유지 |
| 로그 유출 | rclone log에 token/credential 출력 금지, repo에 log commit 금지 |

## 7. 합격 기준

| Gate | 조건 |
|---|---|
| G0 | local backup API + restore-to-scratch PASS |
| G1 | local SHA256SUMS PASS |
| G2 | upload 중 원격 삭제 0 |
| G3 | remote listing 이름/size 일치 |
| G4 | 새 디렉터리로 re-download 성공 |
| G5 | SHA-256 전부 일치 |
| G6 | SQLite integrity/FK/count/chain 일치 |
| G7 | 사용자 검토 후 “backup verified” 기록 |

G7 전에는 “백업 완료”라고 표시하지 않는다. Google Drive upload 성공만으로는 G7이 아니다.

## 8. 보존·삭제 정책

- 최소 2세대를 유지한다.
- 자동 삭제하지 않는다.
- 삭제는 사용자 승인, 삭제 대상 목록, SHA-256, 사유, 날짜를 기록한 뒤 수동으로 한다.
- 원본 scientific data의 유일한 사본을 Google Drive에만 두지 않는다.
- Google Drive는 remote copy이며, WSL ext4/D:의 원본을 대체하지 않는다.

## 9. 승인 경계

이 문서는 설계다. 실제 rclone 설정, OAuth, upload, re-download, Google Drive 폴더 생성은 아직 하지 않았다. 자격증명은 repo·로그·채팅에 출력하지 않는다. 실제 upload/download는 로컬 SQLite backup/restore가 통과한 뒤 별도 승인을 받아 한 단계씩 수행한다.
