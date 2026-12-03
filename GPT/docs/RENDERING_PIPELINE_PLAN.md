# FHD Offline Streaming Renderer Plan

기준일: 2026-12-04  
상태: planned; no new render job executed.

## 1. Goal

Replace the T7 functional demonstration video with a repeatable offline renderer that reads existing SWIFT HDF5 snapshots read-only, renders at FHD, and streams frames directly into FFmpeg. Do not retain thousands of intermediate PNG files by default.

## 2. Default output profile

- Resolution: 1920×1080 (FHD)
- Codec: H.264
- Pixel format: yuv420p
- Encoded frame rate: 24 or 30 fps
- Initial CRF trial: 18–20, selected by visual QA and file-size comparison
- Output root: D:\\SWIFT_DATA\\03_VIDEO_EXPORTS
- Scratch: D:\\SWIFT_DATA\\02_RENDER_WORK
- Unique render_job_id; never overwrite an existing output.

4K remains a later optional profile using the same pipeline. It is not the default and does not require re-running physics if the source HDF5 data is sufficient.

## 3. Critical distinction: physical states vs encoded FPS

The T7 MP4 is H.264 1280×720 at 30 encoded FPS and approximately 31.3 seconds, but it was based on only 25 unique SWIFT snapshots. It is a functional visualization result, not a 30-new-physical-states-per-second scientific animation.

Every render manifest must separately record:
- source snapshot count and IDs
- unique physical state count
- simulation-time range and snapshot cadence
- encoded FPS and output frame count
- playback speed/time mapping
- whether any interpolation was used

Frame interpolation is synthetic visualization and must never be presented as newly calculated SWIFT physics.

Higher temporal sampling requires a separate simulation plan and approval because more snapshots increase SWIFT I/O and storage. Do not modify T4-2 or rerun it to improve the movie.

## 4. Streaming design

1. Open source HDF5 read-only.
2. Load one snapshot/state at a time and prepare particle positions/material/density/IE colors.
3. Render each frame in memory.
4. Send RGB frames through FFmpeg stdin pipe (or an equivalent bounded-memory pipe).
5. Use bounded buffering/backpressure; do not accumulate all frames in RAM.
6. Write to a unique .partial.mp4 under D:.
7. On successful FFmpeg exit, run ffprobe and sample frames.
8. Verify codec, resolution, pixel format, FPS, duration, frame count, file size and SHA-256.
9. Visually inspect first/middle/last and key collision phases.
10. Promote the output to its final unique name only after verification; retain failure evidence otherwise.

## 5. Validation

- HDF5 source SHA before/after is identical.
- FFmpeg and ffprobe versions are recorded.
- No long-lived PNG sequence is produced.
- Renderer configuration and source artifact hashes are recorded.
- Output plays correctly and matches expected scientific phase ordering.
- Failed render job stores partial file, stderr, job manifest and incident record.
- Re-render from same HDF5 with a new job ID is possible without running SWIFT again.

## 6. Future quality experiments

Start with existing 25 snapshots as a renderer-only pilot to validate visual quality, FHD composition, color mapping, performance and pipe reliability. This pilot improves spatial presentation, not temporal physical resolution.

If smoother physical motion is later required, create a separate SWIFT run plan with denser snapshot cadence around scientifically important collision phases. Benchmark snapshot count, storage and runtime before selecting a target. FHD first; 4K only after the FHD path passes.
