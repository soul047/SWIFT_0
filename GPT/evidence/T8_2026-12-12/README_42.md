# T8 2026-12-12 rerun evidence

This directory is a new rerun record. It does not overwrite the preserved
`GPT/evidence/T8_2026-12-03/` 30/30 evidence.

## Contents

| File | Meaning |
|---|---|
| `T8_RERUN_2026-12-12_phase2_results.json` | Phase 2 11 required + 2 optional results |
| `T8_RERUN_2026-12-12_phase3_results.json` | Phase 3 17/17 results |
| `T8_RERUN_2026-12-12_safety_results.json` | S01–S12 safety results |
| `T8_RERUN_2026-12-12_CLEAN_CLONE_REPORT.json` | orchestrator commands, exit codes, durations, source SHA |
| `T8_RERUN_2026-12-12_TEST_RESULTS.md` | consolidated result tables |
| `T8_RERUN_2026-12-12_VERIFICATION.txt` | environment and safety verification |
| `CHATGPT_INDEPENDENT_VERIFICATION.md` | user-provided ChatGPT review of the previous candidate ZIP |
| `SHA256SUMS` | hashes of the files in this directory |

## Reproduction

From the repository root:

```bash
python3 GPT/scripts/t8/run_tests.py --scratch /tmp/t8-clean-clone-run --report-dir /tmp/t8-report
```

The orchestrator creates a unique tempfile scratch by default if `--scratch` is omitted.
It reads sources from this GitHub directory and does not require `/home/ubuntu/SWIFT_0`,
`/home/soulm`, a WSL mount, or an operational RUNS_ROOT.

The 2026-12-12 report in this directory was produced by applying the T12 patch and
then the T8 patch to a clean clone of `e911636911ea7b929d09c730da91eb981d756821`,
followed by the one-command test above.

The ChatGPT review is an external record. It reports 8/8 T8 evidence files,
12/12 original source SHA values, and 12/12 syntax checks. It does not cover
the new path guard, orchestrator, safety suite, WSL, or multi-PC operation.

The 8/8 count refers to the previous package. This package adds
`CHATGPT_INDEPENDENT_VERIFICATION.md`, so the current directory has 9 files
(8 hashed entries plus `SHA256SUMS`).

## Boundary

The tests use `fake_swift.py` only. They do not execute real SWIFT, create an
operational Registry/RUNS_ROOT, touch T4-1/T4-2 HDF5/Restart/YAML/log, connect
to Supabase, restart Flask, or modify the master branch.
