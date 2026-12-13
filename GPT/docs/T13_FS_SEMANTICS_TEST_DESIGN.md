# T13 WSL ext4 vs D: DrvFs 파일시스템 의미론 시험 설계

작성: 2026-12-13 (KST)  
상태: **DESIGN + SCRIPT READY. 실제 사용자 PC 쓰기 시험은 별도 승인 전 금지.**  
관련: T13 Issue #13, `T13_STORAGE_READONLY_STAGE1.md`, `T13_T14_OPERATIONAL_CUTOVER_PLAN.md`

## 1. 목적

WSL ext4와 `/mnt/d` DrvFs가 같은 POSIX 동작을 제공한다고 가정하지 않기 위해, 두 환경에서 동일한 격리 시험을 수행해 차이를 기록한다. 목표는 D:를 control plane으로 승격하는 것이 아니라, D:를 data plane으로 쓸 때 어떤 보호가 필요한지 결정하는 것이다.

이 시험은 다음을 측정한다.

- exclusive file creation
- atomic rename
- overwrite protection
- `flock` 및 `lockf`의 프로세스 간 잠금
- file fsync와 directory fsync
- symlink와 hardlink
- 파일 권한
- 대소문자 구분
- SHA-256 무결성
- 제한된 용량의 순차 읽기·쓰기 성능

## 2. 하지 않는 것

- 실제 SWIFT 계산
- 기존 HDF5, Restart, YAML, 로그, RUN_DIR 수정·이동·삭제
- 운영 Registry/RUNS_ROOT 생성·전환
- WSL VHDX 이동·축소·압축
- 실제 Supabase 변경
- 실제 Google Drive 업로드
- 시스템 전원 손실 시험
- 자동 삭제·자동 정리 정책

이 시험은 **파일시스템 API 동작**을 기록한다. `fsync`가 성공했다는 사실만으로 전원 손실 내구성이 입증됐다고 판정하지 않는다.

## 3. 시험 경로와 격리

| 환경 | 허용 root 예시 | 금지 |
|---|---|---|
| WSL ext4 | `$HOME/T13_SCRATCH` | `$HOME/SWIFT_0`, `$HOME/SWIFT`, 기존 RUN_DIR |
| D: DrvFs | `/mnt/d/SWIFT_DATA/T13_SCRATCH` | `D:\SWIFT_DATA` root 자체, 기존 archive/staging |

스크립트는 root basename이 `T13_SCRATCH` 또는 `T13_SCRATCH_...`인 경우만 허용한다. `SWIFT`, `SWIFT_0`, `RUNS_ROOT`, `registry`, `DemoImpactRun*` 같은 보호 구성요소가 canonical 경로에 있으면 즉시 중단한다. 실제 실행 시 `T13_SCRATCH` 아래에 `run-<UTC>-<random>` 디렉터리를 새로 만들고, 그 안에서만 쓴다.

출력 JSON도 별도로 검증한다. 출력 경로가 이미 존재하거나, scratch root 내부이거나, 보호 구성요소를 포함하거나, 부모 디렉터리가 symlink/비정상 경로이면 쓰기 전에 중단한다. 부모는 canonical path로 해석하고, 출력 파일은 `O_EXCL` 임시 파일에 쓴 뒤 fsync와 `os.replace`로 교체한다. `--plan`은 root와 출력 부모가 이미 존재하는지만 확인하며 파일이나 디렉터리를 만들지 않는다.

각 scratch 디렉터리에는 `.t13_owner.json` marker를 만든다. 기본값은 정리하지 않는다. `--cleanup`을 명시한 경우에도 marker의 `run_id`와 owner가 일치할 때만 그 실행의 디렉터리를 제거한다. 기존 파일은 건드리지 않는다.

## 4. 최대 사용 용량

스크립트는 쓰기 전에 다음을 계산한다.

```text
estimated_max_bytes = (perf_mib + 32 MiB) * 1024^2
max_total_bytes     = max_total_mib * 1024^2
```

기본값은 `perf_mib=64`, `max_total_mib=256`이므로 실행당 추정 최대 사용량은 **96 MiB**다. 스크립트는 `perf_mib`를 1~224 MiB, `max_total_mib`를 33~512 MiB로 제한한다. 두 환경을 각각 한 번씩 실행해도 최대 512 MiB를 넘지 않는다. 실제 파일 수는 16개 내외이며, 대부분은 수 KiB이고 성능 파일만 64 MiB다.

쓰기 전에 두 종류의 여유 공간을 확인한다.

- guest `statvfs`: `available < estimated + 64 MiB`이면 중단한다.
- Windows host: `--host-free-bytes`가 주어지면 `host_free_bytes < estimated + 64 MiB`일 때 중단한다. 값이 없으면 `NOT_RECORDED`로 표시하고, guest 여유만으로 Windows host 여유를 추정하지 않는다.

2026-12-13 기준 C: 여유는 `78,598,094,848` bytes, D: 여유는 `982,221,049,856` bytes다. WSL ext4의 `950 GiB`는 guest 가상 여유이며, VHDX가 있는 C:의 실제 여유와 같지 않다. 따라서 ext4 시험에는 C: 값을, D: DrvFs 시험에는 D: 값을 `--host-free-bytes`로 넘긴다. D:는 915G 여유로 이 조건을 충분히 만족하지만, 실제 실행은 별도 승인 후 한다.

실행 중에는 scratch tree의 실제 bytes를 주기적으로 계산해 `max_total_bytes`를 넘으면 `ABORTED_CAPACITY`로 중단한다. 추정치만 믿고 끝까지 쓰지 않는다.

## 5. 시험 항목과 예상

스크립트: `GPT/scripts/t13/t13_fs_semantics.py`

| ID | 동작 | WSL ext4 예상 | D: DrvFs 예상 | 안전 실패 조건 |
|---|---|---|---|---|
| `exclusive_create` | 두 번째 `O_CREAT\|O_EXCL` | `EEXIST` | `EEXIST` 예상 | 두 번째 생성 성공 |
| `rename_new_path` | 새 경로로 rename | 성공, bytes 동일 | 성공 예상 | 파일 소실·손상 |
| `replace_existing` | 기존 대상에 `os.replace` | 덮어쓰기(`OBSERVED`) | 덮어쓰기 또는 거부(`OBSERVED`) | 예상 밖 bytes |
| `hardlink_overwrite_protection` | 기존 대상에 hardlink | `EEXIST` | `EEXIST` 또는 `UNSUPPORTED` | 기존 대상 변경 |
| `renameat2_noreplace_existing` | `RENAME_NOREPLACE`, 대상 존재 | `EEXIST` | `UNSUPPORTED` 가능 | 기존 대상 덮어씀 |
| `renameat2_noreplace_new` | `RENAME_NOREPLACE`, 대상 없음 | 성공 | `UNSUPPORTED` 가능 | 파일 소실·손상 |
| `flock_process_lock` | 부모 `flock`, 자식 시도 | 자식 차단 | 차단 또는 `UNSUPPORTED` | 부모 lock 중 자식 획득 |
| `lockf_process_lock` | 부모 `lockf`, 자식 시도 | 자식 차단 | 차단 또는 `UNSUPPORTED` | 부모 lock 중 자식 획득 |
| `fsync_file` | 파일 fsync | 성공 | 성공 예상 | 오류 |
| `fsync_directory` | directory fsync | 성공 | `UNSUPPORTED` 가능 | 오류 |
| `symlink` | symlink 생성·해석 | 성공 | `UNSUPPORTED` 가능 | 잘못된 대상 |
| `hardlink` | hardlink inode 공유 | 성공 | 성공 또는 `UNSUPPORTED` | inode 불일치 |
| `permissions` | `0600` 생성, `0640` chmod | mode 반영 | 가상화 가능 | 권한 오류 |
| `case_sensitivity` | `caseprobe.txt` vs `CaseProbe.txt` | 구분 | 대소문자 무시 가능 | 기존 파일 덮어씀 |
| `sha256_integrity` | write/read/copy/rename | SHA 동일 | SHA 동일 | SHA 불일치 |
| `sequential_io` | 64 MiB 순차 write+fsync/read | 측정 | 측정 | SHA 불일치 |

`OBSERVED`는 “예상과 다른 의미론을 관찰했다”는 뜻이며 자동 실패가 아니다. `UNSUPPORTED`는 해당 기능이 커널/파일시스템에서 제공되지 않는다는 뜻이다. 다만 위 표의 “안전 실패 조건”에 해당하면 `FAIL`로 기록하고 즉시 중단한다.

## 6. 실행 순서

실제 사용자 PC에서 쓰기 시험은 **한 번에 한 환경만** 실행한다. 먼저 ext4에서 스크립트가 정상 동작하는지 확인하고, 결과를 검토한 뒤 D: DrvFs 시험을 별도로 승인한다.

`T13_SCRATCH`와 `T13_reports` 디렉터리 생성도 쓰기 작업이다. 아직 없으면 사용자 승인 후에 한 번만 만들고, 그다음 `--plan`을 실행한다. `--plan`은 이미 존재하는 root와 output parent만 사용하며 파일이나 디렉터리를 만들지 않는다. 아래 plan 명령에는 `mkdir`을 넣지 않는다.

### 6.1 WSL ext4 — plan only

```bash
cd "$HOME/SWIFT_0"
python3 GPT/scripts/t13/t13_fs_semantics.py \
  --root "$HOME/T13_SCRATCH" \
  --label wsl-ext4 \
  --output "$HOME/T13_reports/t13_fs_ext4_plan.json" \
  --perf-mib 64 \
  --max-total-mib 256 \
  --host-free-bytes 78598094848 \
  --plan
```

`--plan`은 root 검증, mount/free space, 예상 사용량만 출력하고 파일을 만들지 않는다. 출력이 정상이고 사용자가 승인한 뒤에만 아래의 `--plan` 없는 명령을 실행한다.

### 6.2 WSL ext4 — write test (approval required)

```bash
python3 GPT/scripts/t13/t13_fs_semantics.py \
  --root "$HOME/T13_SCRATCH" \
  --label wsl-ext4 \
  --output "$HOME/T13_reports/t13_fs_ext4_$(date -u +%Y%m%dT%H%M%SZ).json" \
  --perf-mib 64 \
  --max-total-mib 256 \
  --host-free-bytes 78598094848
```

### 6.3 D: DrvFs — plan only (after ext4 review)

```bash
python3 GPT/scripts/t13/t13_fs_semantics.py \
  --root /mnt/d/SWIFT_DATA/T13_SCRATCH \
  --label wsl-drvfs \
  --output "$HOME/T13_reports/t13_fs_drvfs_plan.json" \
  --perf-mib 64 \
  --max-total-mib 256 \
  --host-free-bytes 982221049856 \
  --plan
```

D:에서 `--plan` 없는 쓰기 시험은 ext4 결과 검토와 **별도 사용자 승인** 후에만 실행한다.

## 7. 중단 조건

다음 중 하나면 즉시 중단하고, 새 파일을 더 만들지 않는다.

- root가 `T13_SCRATCH`가 아니거나 보호 경로 구성요소가 포함됨
- root 또는 출력 경로가 symlink이거나 canonical 검증을 통과하지 못함
- 여유 공간이 `estimated + 64 MiB`보다 작음
- host 여유가 `--host-free-bytes` 기준보다 작거나, 실제 scratch bytes가 `max_total_bytes`를 초과함
- 출력 JSON이 이미 존재하거나 scratch root 내부에 있음
- `exclusive_create`의 두 번째 생성이 성공함
- rename 후 bytes/SHA가 다르거나 대상이 사라짐
- 부모가 lock을 잡은 동안 자식이 lock을 획득함
- SHA-256이 하나라도 불일치함
- 예상치 못한 경로에 파일이 생성됨
- 권한/IO 오류 후 남은 파일의 위치를 설명할 수 없음
- 기존 `D:\SWIFT_DATA` 파일 수가 0에서 증가함
- cleanup 시 marker의 run_id/owner/uid, root device/inode, canonical 경로가 하나라도 맞지 않음
- child lock 시험이 15초 안에 끝나지 않아 process group 종료가 필요함

중단 시 새 파일을 자동 삭제하지 않는다. scratch 경로와 출력 JSON을 보존하고, 어떤 파일을 스크립트가 만들었는지 marker와 JSON으로 확인한 뒤 사용자 승인 하에 수동 정리한다.

## 8. 결과 해석

- ext4 결과는 POSIX 기준선이다.
- DrvFs 결과는 “D:에서 가능한 것/불가능한 것”의 목록이다.
- `UNSUPPORTED`가 많다고 D:를 무조건 버리지 않는다. 다만 `flock`, atomic rename, overwrite protection, SHA-256 중 하나라도 안전하지 않으면 D:를 control plane으로 쓰지 않는다.
- 성능 수치는 참고값이며, 파일시스템의 정확성을 판정하는 기준이 아니다.
- 전원 손실 내구성은 별도 하드웨어 시험 없이 판정하지 않는다.

## 9. 승인 경계

이 문서와 스크립트는 준비물이다. 실제 사용자 PC에서 `--plan` 없는 쓰기 시험을 실행하려면 별도 승인이 필요하다. 승인 전에는 `--plan`만 실행하거나, 아무것도 실행하지 않는다. D: 시험은 ext4 시험 결과를 검토한 뒤 별도로 승인한다.

## 10. 후속 검증

- SQLite backup API와 restore-to-scratch: `T13_SQLITE_BACKUP_RESTORE_PLAN.md`
- Google Drive 독립 백업: `T13_GOOGLE_DRIVE_BACKUP_DESIGN.md`
- 실제 시험 결과가 나오면 `GPT/evidence/T13_2026-12-13/`에 비식별화 JSON과 SHA256SUMS를 추가한다.

## 11. Manus sandbox 사전 검증

스크립트 자체는 Manus sandbox ext4에서 `--perf-mib 64`, `--max-total-mib 256`, `--host-free-bytes 78598094848`로 한 번 실행해 검증했다. 결과는 **14 PASS + 2 OBSERVED, FAIL 0, ERROR 0**이었고, 실제 scratch 사용량은 **85,988,632 bytes**(약 82.0 MiB), `capacity_limit_exceeded=false`였다. OBSERVED 2건은 POSIX `os.replace`의 기존 대상 덮어쓰기와 ext4의 대소문자 구분이다.

Safety guard는 **9종 PASS**다: 기존 output, scratch root 내부 output, 보호 output, 보호 root, 작은 host free, 작은 max-total, symlink root, `--plan` 무파일 생성, cleanup marker 불일치 거부. `--cleanup`은 ownership marker가 일치하는 scratch만 제거했고 `cleanup.verified=true`였다. child `flock`/`lockf` 시험은 `Popen` + 15초 timeout + process-group kill로 고립됐다.

현재 스크립트 SHA-256은 **`f3ea43be8fa3f5a8059f06b26663b6df19b7a248dd2cf2626510e408d86aff1e`**다. 이 값은 위 Sandbox 증거 JSON과 `SHA256SUMS`에도 기록한다.

이 결과는 **Manus sandbox ext4 script validation**이며, 사용자 WSL ext4나 D: DrvFs 측정이 아니다. 증거는 `GPT/evidence/T13_2026-12-13/SANDBOX_SCRIPT_VALIDATION.json`에 분리했다.
