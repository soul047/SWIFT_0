# T14 B7.1 격리 증거 (2026-12-13)

상태: **Sandbox 전용 증거. 운영 WSL 적용 아님. T8/T14 OPEN 유지.**

## 1. 기준

- Branch: `t8/phase3-safety-v2`
- B7 base commit: `9811bed107730ca09a4eef98c12e308da97903c3`
- B7.1 code/test commit: `79017b165ddcf167d389e07768631133bc0f407b`
- Kernel: Linux aarch64
- Python: 3.12.3
- 시험 scratch: `/tmp/b71_*` (Sandbox 내부 전용)

## 2. 결과

| 시험 | 결과 | 내용 |
|---|---:|---|
| B7.1 신규 포함 B7 | **17/17 PASS** | 기존 B7-01~B7-12 + B7-13~B7-17 |
| B7 historical subset | **12/12 PASS** | 기존 B7 기준만 별도 재실행 |
| B5 | **20/20 PASS** | 정합성·동기화 회귀 |
| B6 | **12/12 PASS** | Runner crash window 회귀 |
| B3/B4/Fault | **52/52 PASS** | 12 + 25 + 15 |
| T8 Phase 2/3/Safety | **46/46 PASS** | 13 + 17 + 16 |
| T14 schema | **11/11 PASS** | positive 4 + negative 7 |
| **역사 회귀 합계** | **153/153 PASS** | B7 historical 12 + B5 20 + B6 12 + 52 + 46 + 11 |
| WSL temp-only dry-run | **PASS** | run/attempt `completed` |

B7.1 신규 시험:

- B7-13: 신원이 맞지 않는 PID에 pidfd 신호를 보내지 않는다.
- B7-14: `running` commit 후 `LAUNCH_GO`가 없을 때 검증된 live process에 gate를 1회만 공개한다.
- B7-15: live이지만 launch identity를 검증할 수 없는 running process를 gate 없이 quarantine한다.
- B7-16: `/proc`에서 2개 이상 일치하면 첫 PID를 채택하지 않고 `PROCESS_LAUNCH_AMBIGUOUS_MULTIPLE`로 quarantine한다.
- B7-17: gate 공개가 fsync + hard-link로 idempotent하다.

## 3. 안전 경계

- 실제 SWIFT binary를 실행하지 않았다.
- 운영 Registry/RUNS_ROOT/Host Profile을 만들지 않았다.
- 실제 Supabase endpoint/key/DB에 연결하지 않았다. `FakeSupabase` in-process adapter만 사용했다.
- 기존 T4-1/T4-2 HDF5, YAML, 로그, Restart를 수정·이동·삭제하지 않았다.
- 기존 B1~B7 및 T12 역사 증거를 수정하지 않았다.
- master merge, force push, T8/T14 완료 선언은 하지 않았다.
- 비밀정보/PII를 증거에 포함하지 않았다.

## 4. 파일

| 파일 | 내용 |
|---|---|
| `B7_1_RESULTS.json` | B7 17개 시험의 status/detail |
| `HISTORICAL_153_SUMMARY.json` | 기존 153개 회귀 집계 |
| `TEST_COMMANDS.txt` | 실제 실행 명령 |
| `SOURCE_SHA256SUMS` | B7.1 소스·문서 SHA-256 |
| `SHA256SUMS` | 이 디렉터리 증거 파일 SHA-256 |
