# T8 2026-12-12 evidence

This directory records the 2026-12-12 T8/T14 verification work. It does not
overwrite `GPT/evidence/T8_2026-12-03/` or the earlier 2026-12-12 42/42 rerun.
The tests use synthetic fixtures and `fake_swift.py` only. They do not execute
real SWIFT, create an operational Registry/RUNS_ROOT, touch T4-1/T4-2
HDF5/Restart/YAML/log, connect to Supabase, restart Flask, or modify master.

## Contents

| File or directory | Meaning |
|---|---|
| `clean_clone_46/` | Latest fresh clean-clone working-tree run: Phase 2 13/13, Phase 3 17/17, safety 16/16, overall 46/46 PASS. Includes report, suite results, logs, and environment identity. |
| `T8_PATHGUARD_REGRESSION_FIX.json` | Old-versus-new path-guard comparison on synthetic fixtures. |
| `T8_PATHGUARD_REGRESSION_TEST.py` | Reproduces the comparison; loads the preserved old module and the current module. |
| `pre_fix_t8_pathguard.py` | Pre-fix source snapshot, SHA-256 `1e15df659eab91c2ab25fc2c7d5b00ba45fb77e26ba45408e378ef1a4c87abad`. Evidence only; never imported by production. |
| `T14_SAMPLE_EVENTS.jsonl` | Four T14 envelope samples retained for reproducible validation. |
| `T14_EVENT_SCHEMA_NEGATIVE_TEST.py` | Evidence harness for schema and cross-field semantic checks. |
| `T14_EVENT_SCHEMA_NEGATIVE_TESTS.json` | Positive 4/4 and negative 7/7 results, including ULID/UUIDv4 rejection, idempotency semantic mismatch, and record-hash tamper. |
| `T8_RERUN_2026-12-12_*` | Earlier 2026-12-12 rerun evidence (42/42, safety 12/12). Historical record; not overwritten by the 46/46 rerun. |
| `CHATGPT_INDEPENDENT_VERIFICATION.md` | User-provided summary of ChatGPT's review of the previous candidate ZIP. The actual JSON report named in that review was not uploaded to this workspace. |

## Latest clean-clone result

The latest run used a clone of `e911636911ea7b929d09c730da91eb981d756821`
plus a working-tree copy of the candidate changes. The source and test roots
are recorded in `clean_clone_46/TEST_IDENTITY.txt`.

| Suite | Result |
|---|---:|
| Phase 2 | 13/13 |
| Phase 3 | 17/17 |
| Safety S01-S16 | 16/16 |
| Overall | **46/46 PASS** |

The earlier 42/42 result and its safety 12/12 count remain as historical
evidence because S13-S16 did not exist then.

## Path-guard regression

`T8_PATHGUARD_REGRESSION_FIX.json` records the defect reproduction:

- old code accepted a YAML output field that aliased an allowed input;
- old code returned `command_paths_checked=0` for `wrong.yml`;
- new code rejects those cases with `PATH_OUTPUT_OVERLAPS_INPUT` and
  `PATH_COMMAND_YAML_MISMATCH`;
- new code accepts the matching YAML.

Reproduce from the repository root:

```bash
python3 GPT/evidence/T8_2026-12-12/T8_PATHGUARD_REGRESSION_TEST.py
```

## T14 envelope checks

The JSON Schema is
`GPT/scripts/t8/schemas/T14_OUTBOX_EVENT_SCHEMA.json`. The schema validates
shape and UUIDv7 patterns. It cannot enforce exact idempotency-key binding or
recompute `record_sha256`; those are runtime checks assigned to T14-P2.

Reproduce with a temporary environment that has `jsonschema` 4.x:

```bash
python3 GPT/evidence/T8_2026-12-12/T14_EVENT_SCHEMA_NEGATIVE_TEST.py
```

Expected summary: positive 4/4, negative 7/7, overall `true`.

The duplicate policy is recorded, not implemented: same `event_id` with the
same canonical payload is a normal duplicate; same `event_id` with a different
payload is `OUTBOX_EVENT_ID_CONFLICT` and must be quarantined without
overwriting the original line.

## SHA256SUMS

`SHA256SUMS` covers the files in this directory except itself and generated
`__pycache__` entries. Use `sha256sum -c SHA256SUMS` from this directory.
