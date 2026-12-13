# T8 Phase 2/3 source, safety tests, and GitHub clean-clone runner

This directory is the **GitHub integration candidate** for T8. It contains the recovered Phase 2/3 source, schemas, a fixture-only safety suite, a clean-clone orchestrator, and provenance files. It does **not** contain a live Registry, RUNS_ROOT, HDF5, Restart, or SWIFT output.

## 1. Layout

| Path | Contents |
|---|---|
| `run_tests.py` | Clean-clone orchestrator: Phase 2 → adapter → Phase 3 → safety |
| `phase2/` | Phase 2 validators and regression test runner |
| `phase3/` | Phase 3 Registry, lock, manifest, path guard, run guard, fake SWIFT, test runner, evidence builder |
| `safety/` | S01–S16 fixture-only safety tests, including output/input role separation and YAML command binding |
| `schemas/` | T8 Manifest, Registry, and Host Profile JSON Schemas |
| `T24_WSL_CHECK.sh` | Read-only T4-2 SHA check script and its `.sha256` |
| `README_PHASE3.md` | Phase 3 package notes and current GitHub layout |

Design, test plans, decisions, reports, and evidence are under `GPT/docs/` and `GPT/evidence/`.

## 2. One-command clean-clone test

Run from the repository root. The default scratch directory is a unique directory under the system temp directory; no operational path is used.

```bash
python3 GPT/scripts/t8/run_tests.py
```

To keep a specific scratch and copy the four result JSON files to a report directory:

```bash
python3 GPT/scripts/t8/run_tests.py \
  --scratch /tmp/t8-clean-clone-run \
  --report-dir /tmp/t8-report
```

The orchestrator records each command, working directory, exit code, duration, stdout/stderr path, source SHA-256 values, and the three suite summaries in `T8_CLEAN_CLONE_REPORT.json`. It exits 0 only when all three gates pass.

The runner requires Python 3.10+ and the standard library only. It does not need `/home/soulm`, `/home/ubuntu/SWIFT_0`, a WSL mount, a fixed user name, a fixed host name, or an operational RUNS_ROOT.

## 3. Confirmed 2026-12-12 results

| Suite | Result | Source |
|---|---:|---|
| Phase 2 | **13/13 PASS** (11 required + 2 optional) | `GPT/evidence/T8_2026-12-12/T8_RERUN_2026-12-12_phase2_results.json` |
| Phase 3 | **17/17 PASS** | `GPT/evidence/T8_2026-12-12/T8_RERUN_2026-12-12_phase3_results.json` |
| Safety | **16/16 PASS** | `GPT/evidence/T8_2026-12-12/clean_clone_46/safety_results.json` |
| Overall | **46/46 PASS** | `GPT/evidence/T8_2026-12-12/clean_clone_46/T8_CLEAN_CLONE_REPORT.json` |
| T24 | **33/33 MATCH**, separate check | T12/T24 evidence |

The preserved 2026-12-03 evidence remains in `GPT/evidence/T8_2026-12-03/`. The 2026-12-12 rerun is a separate record and does not overwrite it.

## 4. What changed in this candidate

| Area | Change |
|---|---|
| Portability | Phase 2/3 runners use the GitHub `phase2/` or `phase3/` directory as the source root and `T8_PHASE2_SCRATCH` / `T8_PHASE3_SCRATCH` for fixtures. Hardcoded `/home/ubuntu/SWIFT_0` and `/home/soulm` dependencies were removed. |
| Path safety | `t8_pathguard.py` checks YAML path-like scalars, command arguments, absolute paths, `..`, symlinks, and existing RUN_DIRs before execution. |
| Timeout policy | No default timeout and no automatic kill. A timeout is diagnostic unless `--kill-on-timeout` is explicit. Heartbeat, last-progress source, CPU/IO, log freshness, and suspected-stall evidence are recorded. |
| Early failure | Input-copy failure writes a failed manifest with `manifest_scope=early_failure`, which the manifest validator accepts. |
| Binary identity | The binary is opened read-only, hashed, and executed through `/proc/self/fd/N` (with `/dev/fd/N` fallback). Pre/post `st_dev`, `st_ino`, size, `mtime_ns`, and SHA-256 are recorded. |
| Schemas | Manifest and Registry schemas include `early_failure`, `execution.monitor`, and `quarantined` where the code writes them. |
| Safety tests | S01–S16 cover YAML escape, traversal, existing RUN_DIR, symlink escape, command arguments, timeout no-kill, explicit kill, stall diagnostics, early failure, fd identity, post-start path swap, enum consistency, output/input role separation, and YAML command binding. |

## 5. Direct suite commands

These create fixtures only under a temp directory or the directory named by the suite's scratch environment variable.

```bash
python3 GPT/scripts/t8/phase2/run_phase2_tests.py
python3 GPT/scripts/t8/phase3/run_phase3_tests.py
python3 GPT/scripts/t8/safety/run_safety_tests.py
```

Prefer `run_tests.py`; it supplies the required scratch isolation and the Phase 2 adapter consumed by Phase 3.

## 6. Known gaps and boundaries

The following are **not** resolved by the Sandbox results:

1. `last-good` recovery is one revision behind; one-revision-loss recovery is not tested.
2. Multi-PC global RUN_ID/attempt ID allocation, durable local outbox, Supabase outage/resynchronization, and PC-specific profile loading are contract-level work, not implemented T8 runtime behavior.
3. WSL ext4, Windows drive paths, and a second physical PC have not been tested.
4. fd execution is Linux-specific; the `/dev/fd` fallback is not exercised on this host.
5. The path guard is a YAML/argv heuristic and may need per-project allowlists for unusual scientific configuration values.
6. Sandbox PASS is not WSL or multi-PC operational PASS.

See `GPT/docs/T8_GAP_REVIEW.md`, `GPT/docs/T8_MULTI_PC_CONTRACT.md`, and `GPT/docs/T8_SAFETY_TEST_PLAN.md`.

## 7. Safety boundary

- Do not create a real Registry or RUNS_ROOT from this directory without explicit approval.
- Do not run SWIFT from these tests.
- Do not modify existing T4-1/T4-2 HDF5, YAML, logs, or Restart files.
- Do not commit generated fixtures, real registry JSON, HDF5, or run outputs.
- `.gitignore` excludes `*.json`; schema and evidence JSON files need `git add -f` or an explicit `.gitignore` exception. This candidate does not modify `.gitignore`.
