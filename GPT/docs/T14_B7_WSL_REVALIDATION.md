# T14 B7.1 WSL 재검증 명령서

작성: 2026-12-13 (KST)
상태: **실행 대기. 실제 WSL 실행은 별도 승인 전 금지.**
대상 commit: `79017b165ddcf167d389e07768631133bc0f407b`

## 1. 목적

B7.1의 PID-only cleanup 제거, SQLite `running` commit 직후 `LAUNCH_GO` 누락 복구, 복수 `/proc` 일치 quarantine을 실제 WSL ext4와 `/proc`에서 재검증한다. 실제 SWIFT 계산, 운영 Registry/RUNS_ROOT, 실제 Supabase, 기존 T4-1/T4-2 원본은 사용하지 않는다.

이 명령서는 사용자 WSL의 `/tmp`가 tmpfs라는 전제를 반영한다. 모든 시험 산출물과 Python 임시 파일은 `/home/soulm/T8_WSL_VALIDATION` 아래 새 ext4 디렉터리에만 만든다.

## 2. 절대 금지

- 실제 SWIFT 실행
- 운영 Registry/RUNS_ROOT 생성 또는 전환
- 기존 RUN_DIR, HDF5, Restart, YAML, 로그 수정·이동·삭제
- 실제 Supabase 연결 또는 변경
- Flask 재시작
- `--force`, `git reset --hard`, `git clean -fd`
- `/tmp`에 시험 산출물 생성
- 실패한 ext4 시험 디렉터리 삭제

## 3. Source 경로와 commit 고정

WSL에서 아래 경로로 이동한다. 이 경로는 기존 B7 소스 확인에 사용한 경로다.

```bash
cd /home/soulm/T8_WSL_VALIDATION/source-b7
```

```bash
git status --short
```

출력이 비어 있어야 한다. 변경 파일이 있으면 중단하고 보고한다.

```bash
git rev-parse HEAD
```

정확히 `79017b165ddcf167d389e07768631133bc0f407b`여야 한다. 다르면 아래에서 GitHub 원격을 확인한 뒤 fast-forward만 한다.

```bash
git remote -v
```

아래 명령의 `github`는 이 저장소에서 GitHub를 가리키는 원격 이름이다. 출력에서 이름이 `origin`이면 `github` 대신 `origin`을 사용한다. 로컬 후보 저장소를 가리키는 원격은 사용하지 않는다.

```bash
git fetch github
```

```bash
git switch t8/phase3-safety-v2
```

로컬 branch가 없으면 다음으로 만든다.

```bash
git switch --track -c t8/phase3-safety-v2 github/t8/phase3-safety-v2
```

```bash
git merge --ff-only github/t8/phase3-safety-v2
```

`--ff-only`가 실패하면 강제로 맞추지 말고 중단한다.

```bash
git rev-parse HEAD
```

정확히 `79017b165ddcf167d389e07768631133bc0f407b`인지 다시 확인한다. 문서 commit이 뒤에 추가되어도 B7.1 코드·시험 기준은 이 SHA다.

## 4. Python과 pidfd 사전 확인

```bash
python3 --version
```

Python 3.10 이상이어야 한다.

```bash
python3 -c "import jsonschema; print(jsonschema.__version__)"
```

B5 시험에는 `jsonschema` 4.x가 필요하다. 없으면 시스템 Python을 함부로 수정하지 말고 중단한다.

```bash
python3 - <<'PY'
import os
import signal
print("pidfd_open", hasattr(os, "pidfd_open"))
print("pidfd_send_signal", hasattr(signal, "pidfd_send_signal"))
PY
```

두 값이 모두 `True`여야 한다. 하나라도 `False`이면 B7.1의 검증 종료를 안전하게 시험할 수 없으므로 중단한다. `terminate_verified_process()`는 pidfd가 없을 때 임의 PID에 신호를 보내지 않는다.

```bash
test -r /proc/sys/kernel/random/boot_id && echo BOOT_ID_OK
test -r /proc/self/stat && echo PROC_OK
test -r /proc/self/environ && echo ENVIRON_OK
```

세 줄 모두 OK여야 한다. `/proc` 또는 `/proc/self/environ`을 읽을 수 없으면 B7/B6를 실행하지 않는다.

## 5. ext4 시험 root 생성

`/tmp`는 사용하지 않는다. `T14_B7_TMP`는 매번 새 디렉터리다.

```bash
BASE=/home/soulm/T8_WSL_VALIDATION
T14_B7_TMP="$BASE/t14-b7-wsl-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$T14_B7_TMP/tmp"
export TMPDIR="$T14_B7_TMP/tmp"
printf 'T14_B7_TMP=%s\nTMPDIR=%s\n' "$T14_B7_TMP" "$TMPDIR"
```

```bash
case "$T14_B7_TMP" in
  "$BASE"/*) echo "TEST_ROOT_OK=$T14_B7_TMP" ;;
  *) echo "REFUSE_NON_EXT4_ROOT"; exit 1 ;;
esac
```

```bash
findmnt -T "$T14_B7_TMP" -o TARGET,FSTYPE,SOURCE,OPTIONS
```

`FSTYPE`가 `ext4`여야 한다. tmpfs, 9p, drvfs, overlay이면 중단한다.

```bash
test "$(findmnt -n -o FSTYPE -T "$T14_B7_TMP")" = "ext4" && echo EXT4_OK
```

`EXT4_OK`가 나오지 않으면 시험을 시작하지 않는다. `TMPDIR`은 Python `tempfile`, SQLite 임시 파일, tar 임시 파일이 `/tmp`로 가지 않도록 명시했다.

## 6. B7.1 시험: 17/17

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_b7_tests.py \
  --scratch "$T14_B7_TMP/b7" \
  --report "$T14_B7_TMP/b7.json"
```

기대: **17/17 PASS**. 마지막에 `"overall_pass": true`가 나와야 한다. B7-01~B7-12는 기존 B7 역사 시험이고, B7-13~B7-17이 B7.1 신규 시험이다.

B7-11은 runner subprocess를 실제 `SIGKILL`로 종료하고, 남은 child는 pidfd와 검증된 신원으로 정리한다. B7-13은 신원이 맞지 않는 PID에 신호를 보내지 않는지 확인한다.

## 7. B5 회귀: 20/20

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_b5_tests.py \
  --scratch "$T14_B7_TMP/b5" \
  --report "$T14_B7_TMP/b5.json"
```

기대: **20/20 PASS**.

## 8. B6 회귀: 12/12

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_b6_tests.py \
  --scratch "$T14_B7_TMP/b6" \
  --report "$T14_B7_TMP/b6.json"
```

기대: **12/12 PASS**.

## 9. B3/B4/Fault 회귀: 52/52

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_runtime_tests.py \
  --scratch "$T14_B7_TMP/runtime" \
  --report "$T14_B7_TMP/runtime.json"
```

기대: **B3 12/12 + B4 25/25 + Fault 15/15 = 52/52 PASS**.

## 10. T8 회귀: 46/46

```bash
python3 GPT/scripts/t8/run_tests.py \
  --scratch "$T14_B7_TMP/t8" \
  --report-dir "$T14_B7_TMP/t8_reports"
```

기대: **Phase 2 13/13 + Phase 3 17/17 + Safety 16/16 = 46/46 PASS**.

## 11. WSL temp-only dry-run

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/t14_wsl_dryrun.py \
  --root "$T14_B7_TMP/wsl_dryrun" \
  --report "$T14_B7_TMP/wsl_dryrun.json"
```

기대: `status=PASS`, `run_status=completed`, `attempt_status=completed`, `swift_invoked=false`, `supabase_connected=false`.

## 12. 결과 요약 확인

```bash
python3 - "$T14_B7_TMP" <<'PY'
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
b7 = json.loads((root / "b7.json").read_text())
b5 = json.loads((root / "b5.json").read_text())
b6 = json.loads((root / "b6.json").read_text())
rt = json.loads((root / "runtime.json").read_text())
t8 = json.loads((root / "t8_reports/T8_CLEAN_CLONE_REPORT.json").read_text())
wsl = json.loads((root / "wsl_dryrun.json").read_text())
print("B7", b7["passed"], "/", b7["total"], b7["overall_pass"])
print("B5", b5["passed"], "/", b5["total"], b5["overall_pass"])
print("B6", b6["passed"], "/", b6["total"], b6["overall_pass"])
print("RUNTIME", rt["counts"], rt["overall_pass"])
print("T8", t8["phase2"]["passed"], t8["phase3"]["passed"], t8["safety"]["passed"], t8["overall_pass"])
print("WSL_DRYRUN", wsl["status"], wsl["run_status"], wsl["attempt_status"], wsl["swift_invoked"], wsl["supabase_connected"])
assert b7["passed"] == 17 and b7["overall_pass"]
assert b5["passed"] == 20 and b5["overall_pass"]
assert b6["passed"] == 12 and b6["overall_pass"]
assert rt["overall_pass"]
assert t8["overall_pass"]
assert wsl["status"] == "PASS"
print("WSL_B7_1_REVALIDATION=PASS")
PY
```

## 13. 실패 시

- 실패한 `$T14_B7_TMP`를 삭제하지 않는다.
- `b7.json`, `b5.json`, `b6.json`, `runtime.json`, `t8_reports/`, `wsl_dryrun.json`을 보존한다.
- 자동 kill, 자동 restart, DB 수동 수정, 기존 RUN_DIR 삭제를 하지 않는다.
- `PROCESS_IDENTITY_UNVERIFIED`, `PROCESS_LAUNCH_AMBIGUOUS_MULTIPLE`, `PROCESS_STATE_UNKNOWN`, `OUTBOX_CHAIN_MISMATCH`가 나오면 원본 증거를 보존하고 중단한다.
- `pidfd_open=False` 또는 `pidfd_send_signal=False`이면 B7.1 시험을 억지로 통과시키지 말고 중단한다.

## 14. 성공 후 증거 보존

archive는 시험 root와 같은 ext4 아래에 만든다. `/tmp`에 만들지 않는다.

```bash
EVIDENCE_ARCHIVE="$BASE/T14_B7_WSL_EVIDENCE_$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
tar -C "$T14_B7_TMP" -czf "$EVIDENCE_ARCHIVE" .
sha256sum "$EVIDENCE_ARCHIVE"
```

```bash
printf 'EVIDENCE_ARCHIVE=%s\n' "$EVIDENCE_ARCHIVE"
```

이 archive에는 PID, boot ID, ext4 경로, token이 들어갈 수 있다. 공개 GitHub에 commit하지 말고, Manus에 비공개로 전달해 sanitized summary만 증거로 남긴다.
