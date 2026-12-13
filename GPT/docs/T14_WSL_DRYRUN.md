# T14 WSL Dry-Run 사용 안내

작성: 2026-12-13 (KST)

상태: **준비 완료. 실제 WSL ext4 실행은 별도 승인 전 금지.**

## 1. 목적

B6 `Runner`가 durable reservation → 새 RUN_DIR → manifest/input → prepared attempt → fake process → PID/boot/start ticks 확인 → running → finish/artifact 순서를 실제 Linux 파일시스템에서 수행하는지 확인한다. 실제 SWIFT 계산, 운영 Registry/RUNS_ROOT, 실제 Supabase는 사용하지 않는다.

## 2. 안전 경계

- 실행 루트는 반드시 시스템 temp 디렉터리 아래의 **새 디렉터리**여야 한다.
- 스크립트는 `/home/soulm/SWIFT_0`, `/home/soulm/SWIFT`, `/mnt/d/SWIFT_DATA` 아래 경로를 거부한다.
- 비어 있지 않은 루트를 거부한다.
- 실제 Host Profile 파일을 읽거나 만들지 않는다. fixture dict만 사용한다.
- 실제 운영 Registry/RUNS_ROOT를 만들지 않는다.
- SWIFT binary를 호출하지 않는다. fake process는 `time.sleep()`만 실행한다.
- Supabase endpoint/key에 접속하지 않는다.
- 기존 T4-1/T4-2 HDF5, YAML, 로그, Restart를 읽거나 수정하지 않는다.

## 3. 사전 확인

WSL에서 다음을 확인한다.

```bash
python3 --version
test -r /proc/sys/kernel/random/boot_id && echo BOOT_ID_OK
test -r /proc/self/stat && echo PROC_OK
```

Python 3.10 이상이어야 한다. `/proc`를 읽을 수 없으면 B6 PID/boot/start ticks 검증을 실행하지 않는다.

## 4. 실행 명령

저장소 루트에서 다음 한 줄을 실행한다.

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/t14_wsl_dryrun.py \
  --report /tmp/T14_WSL_DRYRUN_RESULT.json
```

스크립트가 `/tmp/t14-wsl-dryrun-*` 새 디렉터리를 만들고, 그 안에서만 시험한다. 실행 루트를 직접 지정하려면 **비어 있는 새 temp 경로**만 허용된다.

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/t14_wsl_dryrun.py \
  --root /tmp/t14-wsl-dryrun-manual-01 \
  --report /tmp/T14_WSL_DRYRUN_RESULT.json
```

## 5. 정상 결과

콘솔에 다음과 비슷한 JSON이 나오고 종료 코드가 0이어야 한다.

```json
{
  "status": "PASS",
  "root": "/tmp/t14-wsl-dryrun-...",
  "run_status": "completed",
  "attempt_status": "completed"
}
REPORT=/tmp/T14_WSL_DRYRUN_RESULT.json
```

보고서에는 다음이 포함된다.

- `run_uid`, `attempt_uid`
- `manifest_sha256`, `sha256sums_sha256`
- `artifact_event_count` (4)
- FakeSupabase sync 결과
- `auto_kill=false`, `auto_restart=false`
- `swift_invoked=false`, `supabase_connected=false`

## 6. 실패 시 대응

| 증상 | 확인 | 조치 |
|---|---|---|
| `refusing non-temp dry-run root` | `--root`가 temp 밖 | `/tmp/...` 새 경로 사용 |
| `refusing non-empty dry-run root` | 기존 디렉터리 재사용 | 새 디렉터리 사용. 기존 파일 삭제 금지 |
| `PROCESS_START_TICKS_UNKNOWN` | `/proc/<pid>/stat` 판독 실패 | WSL `/proc` 상태 확인, 실행 중단 |
| `RUN_DIR_EXISTS` | 같은 이름의 RUN_DIR 존재 | 새 display ID 사용. 기존 RUN_DIR 삭제·이동 금지 |
| `PROCESS_NOT_LIVE` | fake process가 즉시 종료 | `PROCESS_STARTING.json`과 `/proc` 확인. 자동 kill/restart 금지 |
| `OUTBOX_CHAIN_MISMATCH` | 로컬 outbox chain 손상 | 원본 보존, sync 중단, 수동 조사 |
| `REMOTE_LOCAL_ONLY_REJECTED` | local_only event를 원격에 전송 | 정상 방어. 코드 수정 전 재실행 금지 |

실패 시 temp 루트를 삭제하지 말고 그대로 보존한다. `WSL_DRYRUN_RESULT.json`, `control/`, `RUN_DIR`을 증거로 남긴다.

## 7. 실제 WSL ext4 시험 승인 조건

다음은 별도 승인 후에만 수행한다.

1. WSL ext4에서 동일 스크립트를 여러 번 실행해 PID 재사용·crash window를 확인한다.
2. 같은 RUN_DIR 이름 재사용이 거부되는지 확인한다.
3. fake process를 SIGKILL한 뒤 recovery가 `interrupted`로 봉인하고 자동 재시작하지 않는지 확인한다.
4. `PROCESS_STARTING.json` evidence와 SQLite commit 사이의 전원 손실/fsync 순서를 확인한다.
5. 기존 T4-2 읽기 전용 SHA가 전후 동일한지 확인한다.

이 단계는 실제 SWIFT 계산, 운영 Registry 전환, Supabase 변경, master merge와 분리한다.

## 8. B7 재검증

B7의 durable launch intent, child registration/`LAUNCH_GO`, launch ambiguity quarantine, `/proc` adoption은 `GPT/docs/T14_B7_WSL_REVALIDATION.md`의 temp-only 명령으로 별도 검증한다. 이 문서의 기존 B6 dry-run 명령과 섞지 않는다.
