# T8 Evidence SHA Correction (2026-12-13)

## Why this correction exists

B1 staging re-ran the path-guard regression test in the working tree. The test
rewrote `T8_PATHGUARD_REGRESSION_FIX.json` with a new temporary fixture root.
The semantic result and PASS verdict did not change, but the committed bytes
became SHA-256 `b4a4e6b6b0c522fa3aa34a5a2722247f08d3bc681b1928c3b6b82bc813f9979f`
instead of the candidate original
`4fb290ffc72428905306c30ed0ab5c37b2dff2f2ab1c1233dc436d3c1f892557`.

Separately, the 42/42-era `README.md` had been replaced by the 46/46 README.
`SHA256SUMS_42` still referenced `README.md`, so its historical checksum
failed. The original 42/42 README bytes were still present in the earlier
candidate tree and are preserved here as `README_42.md`, SHA-256
`c97f0afc79388c247ada267777b1cd6758ccddb5643079d44192d05955cd0f37`.

## What changed

| File | Before | After | Reason |
|---|---:|---:|---|
| `T8_PATHGUARD_REGRESSION_FIX.json` | `b4a4e6b6...` | `4fb290ff...` | Restored candidate original bytes. No test result was edited. |
| `README_42.md` | absent | `c97f0afc...` | Preserved the 42/42-era README verbatim. |
| `SHA256SUMS_42` | `c757f680...` | new manifest hash | Changed only the README path from `README.md` to `README_42.md`; the README hash is unchanged. |
| `SHA256SUMS` | `eeb987af...` | new manifest hash | Rebuilt from the actual files in this directory, adding `README_42.md` and the B1 clean-clone evidence files. |

No T14 result, ChatGPT 42/42 JSON, 46/46 report, T12 evidence, or source file
was modified. No checksum was invented: every entry is computed from a file
present in this directory.

## Verification

- `T8_PATHGUARD_REGRESSION_FIX.json` `new_source.sha256` is
  `42149f807ac7548e03500bac193ba9ff508b7a441c4ca363250fb03eb3827e17`,
  matching `GPT/scripts/t8/phase3/t8_pathguard.py`.
- `README_42.md` matches the historical `SHA256SUMS_42` README hash.
- Both `sha256sum -c SHA256SUMS` and `sha256sum -c SHA256SUMS_42` pass after
  the manifest rebuild.
