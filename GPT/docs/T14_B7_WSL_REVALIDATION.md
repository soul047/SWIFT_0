# T14 B7 WSL 재검증 명령서

작성: 2026-12-13 (KST)
상태: **실행 대기. 실제 WSL 실행은 별도 승인 전 금지.**
대상 commit: `8a3b40af778a728385923857aeb2497d036b3732` 이상

## 1. 목적

B7의 durable launch intent, child registration/`LAUNCH_GO` handshake, launch ambiguity quarantine, `/proc` adoption을 실제 WSL ext4와 `/proc`에서 재검증한다. 실제 SWIFT 계산, 운영 Registry/RUNS_ROOT, 실제 Supabase, 기존 T4-1/T4-2 원본은 사용하지 않는다.

## 2. 절대 금지

- 실제 SWIFT 실행
- 운영 Registry/RUNS_ROOT 생성 또는 전환
- 기존 RUN_DIR, HDF5, Restart, YAML, 로그 수정·이동·삭제
- 실제 Supabase 연결 또는 변경
- Flask 재시작
- `--force`, `git reset --hard`, `git clean -fd`
- 실패한 temp 디렉터리 삭제

## 3. 사전 확인

WSL에서 저장소 루트로 이동한 뒤 다음을 한 줄씩 실행한다.

```bash
cd /home/soulm/SWIFT_0
```

```bash
git status --short
```

출력이 비어 있어야 한다. 변경 파일이 있으면 중단하고 보고한다.

```bash
git rev-parse HEAD
```

```bash
python3 --version
```

Python 3.10 이상이어야 한다.

```bash
python3 -c "import jsonschema; print(jsonschema.__version__)"
```

B5 시험에는 `jsonschema` 4.x가 필요하다. 없으면 시스템 Python을 함부로 수정하지 말고 중단한다.

```bash
test -r /proc/sys/kernel/random/boot_id && echo BOOT_ID_OK
test -r /proc/self/stat && echo PROC_OK
```

두 줄 모두 OK여야 한다. `/proc`를 읽을 수 없으면 B7/B6를 실행하지 않는다.

## 4. Branch 확인

```bash
git fetch origin
```

```bash
git switch t8/phase3-safety-v2
```

로컬 branch가 없으면 다음으로 만든다.

```bash
git switch --track -c t8/phase3-safety-v2 origin/t8/phase3-safety-v2
```

```bash
git merge --ff-only origin/t8/phase3-safety-v2
```

`--ff-only`가 실패하면 강제로 맞추지 말고 중단한다.

```bash
git rev-parse HEAD
```

`8a3b40af778a728385923857aeb2497d036b3732` 이상이어야 한다.

## 5. Temp root 생성

```bash
export T14_B7_TMP="$(mktemp -d /tmp/t14-b7-wsl.XXXXXX)"
```

```bash
case "$T14_B7_TMP" in /tmp/*) echo "TMP_OK=$T14_B7_TMP" ;; *) echo "REFUSE_NON_TMP"; exit 1 ;; esac
```

이 디렉터리 밖에는 아무것도 만들지 않는다.

## 6. B7 시험

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_b7_tests.py \
  --scratch "$T14_B7_TMP/b7" \
  --report "$T14_B7_TMP/b7.json"
```

기대: **12/12 PASS**. 마지막에 `"overall_pass": true`가 나와야 한다.

## 7. B5 회귀

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_b5_tests.py \
  --scratch "$T14_B7_TMP/b5" \
  --report "$T14_B7_TMP/b5.json"
```

기대: **20/20 PASS**.

## 8. B6 회귀

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_b6_tests.py \
  --scratch "$T14_B7_TMP/b6" \
  --report "$T14_B7_TMP/b6.json"
```

기대: **12/12 PASS**.

## 9. B3/B4/Fault 회귀

```bash
PYTHONPATH=GPT/scripts/t8 python3 \
  GPT/scripts/t8/t14/tests/run_t14_runtime_tests.py \
  --scratch "$T14_B7_TMP/runtime" \
  --report "$T14_B7_TMP/runtime.json"
```

기대: **B3 12/12 + B4 25/25 + Fault 15/15 = 52/52 PASS**.

## 10. T8 회귀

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
import json, pathlib, sys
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
assert b7["passed"] == 12 and b7["overall_pass"]
assert b5["passed"] == 20 and b5["overall_pass"]
assert b6["passed"] == 12 and b6["overall_pass"]
assert rt["overall_pass"]
assert t8["overall_pass"]
assert wsl["status"] == "PASS"
print("WSL_B7_REVALIDATION=PASS")
PY
```

## 13. 실패 시

- 실패한 `$T14_B7_TMP`를 삭제하지 않는다.
- `b7.json`, `b5.json`, `b6.json`, `runtime.json`, `t8_reports/`, `wsl_dryrun.json`을 보존한다.
- 자동 kill, 자동 restart, DB 수동 수정, 기존 RUN_DIR 삭제를 하지 않는다.
- `PROCESS_START_TICKS_UNKNOWN`, `PROCESS_STATE_UNKNOWN`, `PROCESS_LAUNCH_AMBIGUOUS`, `OUTBOX_CHAIN_MISMATCH`가 나오면 원본 증거를 보존하고 중단한다.

## 14. 성공 후

```bash
tar -C "$T14_B7_TMP" -czf "/tmp/T14_B7_WSL_EVIDENCE_$(date -u +%Y%m%dT%H%M%SZ).tar.gz" .
```

```bash
sha256sum /tmp/T14_B7_WSL_EVIDENCE_*.tar.gz
```

이 archive에는 PID, boot ID, temp 경로, token이 들어갈 수 있다. 공개 GitHub에 commit하지 말고, Manus에 비공개로 전달해 sanitized summary만 증거로 남긴다.
