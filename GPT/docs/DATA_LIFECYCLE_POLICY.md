# SWIFT Data Lifecycle & D: Storage Policy

기준일: 2026-12-04 (T13 1단계 결과 반영: 2026-12-13)  
상태: design baseline + **READONLY WSL baseline recorded**. C:/D: physical separation, `/mnt/d` 9p mount, and WSL ext4 `/dev/sdd` 950 GiB guest free space are recorded. D: write semantics, SQLite backup/restore, and Google Drive verification are still pending.

## 1. Storage roles

- WSL ext4: source, build, virtual environments, local run-control registry, locks, manifests/outbox control data.
- D:\\SWIFT_DATA (expected WSL path /mnt/d/SWIFT_DATA): large data staging, raw archive, render work, final video export, manifests and failed-job evidence.
- Supabase PostgreSQL: metadata, run/event/incident records, metrics summaries and artifact references.
- Independent backup: separate physical volume or approved remote/offline destination. Another folder on D: is not an independent backup.

D: is an artifact data plane, not the lock/transaction control plane. Do not put flock-based reservation or the authoritative local Registry database on /mnt/d before proving the required filesystem semantics.

## 2. Directory layout

D:\\SWIFT_DATA\\
- 00_STAGING\\ — active or not-yet-verified artifacts
- 01_RAW_ARCHIVE\\ — verified original scientific data and sealed RUN packages
- 02_RENDER_WORK\\ — temporary render workspace
- 03_VIDEO_EXPORTS\\ — validated final MP4
- 04_MANIFESTS\\ — run/artifact/render manifests and SHA256SUMS
- 05_FAILED_JOBS\\ — partial output and diagnostic evidence
- 06_BACKUPS\\ — same-volume copy only; never label as independent backup

Each run/job uses a unique directory. Existing paths are never reused. No overwrite flag or automatic replacement.

## 3. Artifact tiers

### Tier 1 — Scientific raw (immutable)
Input HDF5, SWIFT snapshots, Restart, original YAML, EOS table identity/hash, binary identity/hash, original logs/statistics, run manifest and validation evidence. Preserve exact bytes. Never edit or compress in place.

### Tier 2 — Derived/published
Analysis summaries, selected preview images, final MP4, renderer config and job manifest. Preserve approved outputs and their source hashes.

### Tier 3 — Temporary/re-creatable
Frame buffers, temporary PNGs, render caches, intermediate conversion files and scratch outputs. May be cleaned only after final MP4, ffprobe, visual QA, SHA-256 and manifest registration all pass.

### Failed/partial jobs
Partial MP4, logs, stderr, process snapshots, error reports and incomplete manifests remain incident evidence. Do not auto-delete.

## 4. Compression

- First inspect HDF5 internal compression/chunking and benchmark read/write cost. Do not recompress blindly.
- Keep raw HDF5 immutable. Any external gzip/zstd archive is a separate artifact.
- Do not compress/move a live Restart file.
- Compress completed logs/CSV losslessly when useful; retain original until compressed copy can be restored and its restored SHA equals the original SHA.
- Do not use lossy compression for scientific raw arrays.
- For rendered video, H.264 is a derived lossy presentation artifact, not a replacement for HDF5.
- Record algorithm, level, original bytes, compressed bytes, original SHA and restore verification.

## 5. Safe copy/archive protocol

1. Write into a unique staging path.
2. Close all writers and confirm process exit.
3. Generate inventory and SHA-256.
4. Copy to a unique archive path without overwrite.
5. Verify copied file size and SHA-256.
6. Perform a restore-to-scratch test for selected or critical artifacts.
7. Register archive URI and verification evidence in local Registry and Supabase.
8. Only after independent backup verification can retention/cleanup be considered.
9. Never delete source artifacts automatically.

## 6. WSL/Windows validation required by T13

Before using D: for active SWIFT outputs:
- Identify filesystem, volume free space, volume serial and physical disk relation.
- Verify /mnt/d mount options and permissions.
- Test create/read/write/copy/rename/fsync behavior using scratch files only.
- Test symlink behavior, concurrent writers and interrupted copies.
- Benchmark large sequential IO and many-small-file metadata IO against WSL ext4.
- Test HDF5 open/read and archive-copy SHA equality.
- Decide active output placement from evidence; D: may be used for final artifacts even if ext4 is faster for active writes.

## 7. Capacity and retention guards

- Check free space before every run/render job; reserve headroom for snapshots, Restart and temporary outputs.
- Distinguish WSL ext4 guest free space (950 GiB reported by `df`) from Windows host free space (C: 73.200 GiB, D: 914.765 GiB). The host bytes are the physical constraint.
- Stop before starting if projected output exceeds the configured safe threshold.
- Render work has a separate quota and retention policy.
- Cleanup is an explicit operation, recorded as an event with operator, paths, hashes, approval and reason.
- Raw/archive folders are excluded from automated cleanup.
