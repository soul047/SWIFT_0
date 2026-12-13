# T8 Phase 2/3 evidence — 2026-12-03

This directory preserves the machine-readable test results and provenance for the T8 Phase 2/3 implementation candidate. It contains no real Registry, RUNS_ROOT, HDF5, Restart, SWIFT output, or secret.

## 1. Confirmed counts

| Suite | Result | File |
|---|---:|---|
| Phase 2 | **13/13 PASS** | `phase2_regression.json`, `GPT/docs/T8_PHASE2_REPORT.md` |
| Phase 3 | **17/17 PASS** | `phase3_results.json`, `GPT/docs/T8_PHASE3_REPORT.md` |
| Execution total | **30/30 PASS** | 17 + 13 |
| T24 | **33/33 MATCH** | T12 evidence, separate from 30/30 |

The old “31/31” is not used. It combined 17 + 13 with the then-pending T24 item. T24 is now separately confirmed as 33/33 MATCH.

## 2. Files

| File | Meaning | SHA-256 |
|---|---|---|
| `phase3_results.json` | Phase 3 17/17, Phase 2 13/13, T24 pending marker | `79e22fa485628218965c6539db95547516f01abbc011f66fd590b10be412952b` |
| `phase2_regression.json` | Phase 2 13/13 regression result | `51704edbd30264e5f7b87395a098e03ded85c8df43692e459957c32b5c0671ad` |
| `EVIDENCE_INDEX.md` | Original evidence index | `f26028d036dbae92a0bd3459e84044df798b1afa2506722bde351b432eb401f9` |
| `SAFETY.json` | Safety flags from the original run | `a8025a52b51bd153f9995aceb6b982d5588bf0245e1846199041750e90339c09` |
| `T8_PHASE3_IMPLEMENTATION.zip.sha256` | Original ZIP hash | `93ede1014e76c7270e3466313ac82143bbba74a05917655171dfcbc16f043dcd` |
| `T8_PHASE3_SHA256SUMS.txt` | Original package SHA list | `b7132daebffbe4818be31ef3a1ac9f0720d45a6c6e3b7c71cda4b693e72c49e1` |
| `T8_SCHEMA_ENUM_EVIDENCE.txt` | Current vs patched schema validation | see `SHA256SUMS` |

Original ZIP SHA-256: `ec4ea236100c12d2ed4d6835919d9b853a21a80a59ada4ffad6db2fc983f9b7e`.

## 3. Interpretation limits

- Phase 2/3 were executed in a Manus Sandbox Linux filesystem. They were not executed in WSL ext4.
- `fake_swift.py` is a test double, not the real SWIFT binary.
- The 30/30 result does not cover actual HDF5 partial output, real restart behavior, ENOSPC injection, power-loss durability, multi-PC concurrency, or Supabase outage/resync.
- T24 is a separate T4-2 integrity result, not a T8 test case.
- The schema enum evidence is a synthetic validation object, not a real Registry.

## 4. Known gaps

1. `data_status=quarantined` is accepted by code but rejected by the published JSON Schema.
2. `last-good` is one revision behind; T20 does not test a one-revision-loss fixture.
3. Early input-copy failure can produce a failed manifest that is not validator-PASS.
4. Binary symlink validation and `Popen` leave a TOCTOU window.
5. WSL ext4, multi-PC RUN_ID uniqueness, durable outbox, Supabase resync, and PC profiles remain open.

See `GPT/docs/T8_GAP_REVIEW.md` and `GPT/docs/T8_INTEGRATION_PLAN.md`.

## 5. Verification

```bash
cd GPT/evidence/T8_2026-12-03
sha256sum -c SHA256SUMS
```

## 6. Safety

No real Registry, RUNS_ROOT, HDF5, Restart, YAML, log, SWIFT process, Flask server, Supabase project, or Git commit/push was created or changed by this evidence package.
