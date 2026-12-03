#!/usr/bin/env python3
"""T7: convert the existing viewer WebM to an H.264 MP4 and verify it.

Writes only:
  - <output>.mp4 (default DemoImpactRun4/T7_collision.mp4)
  - /tmp/t7_mp4_<timestamp>/*.png thumbnails
It does not modify HDF5, YAML, SWIFT, the viewer, or the Flask server.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_SOURCE = Path('/mnt/c/Users/soulm/Downloads/universe_simulator_recording (3).webm')
DEFAULT_OUTPUT = Path('/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/T7_collision.mp4')


def run(cmd, timeout=600):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def ffprobe(path: Path):
    rc, out, err = run([
        'ffprobe', '-v', 'error', '-show_entries',
        'format=format_name,duration,size,bit_rate:'
        'stream=index,codec_name,codec_type,width,height,r_frame_rate,avg_frame_rate,bit_rate,pix_fmt',
        '-of', 'json', str(path)
    ], timeout=60)
    if rc != 0:
        return {'error': (err or out).strip()[:1000]}
    try:
        data = json.loads(out)
    except Exception as exc:
        return {'error': f'json: {exc}'}
    fmt = data.get('format', {})
    video = next((s for s in data.get('streams', []) if s.get('codec_type') == 'video'), {})
    return {
        'format_name': fmt.get('format_name'),
        'duration_s': float(fmt['duration']) if fmt.get('duration') not in (None, 'N/A') else None,
        'size_bytes': int(fmt['size']) if fmt.get('size') not in (None, 'N/A') else path.stat().st_size,
        'bit_rate': int(fmt['bit_rate']) if fmt.get('bit_rate') not in (None, 'N/A') else None,
        'video_codec': video.get('codec_name'),
        'width': video.get('width'),
        'height': video.get('height'),
        'r_frame_rate': video.get('r_frame_rate'),
        'avg_frame_rate': video.get('avg_frame_rate'),
        'pix_fmt': video.get('pix_fmt'),
    }


def extract_frame(source: Path, seconds: float, output: Path):
    # Accurate seek: -ss after -i. Slow but only 3 frames.
    rc, out, err = run([
        'ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', str(source),
        '-ss', f'{seconds:.3f}', '-frames:v', '1', '-vf', 'scale=640:-1',
        '-y', str(output)
    ], timeout=120)
    return rc == 0 and output.is_file() and output.stat().st_size > 0, (err or out).strip()[-1000:]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default=str(DEFAULT_SOURCE))
    parser.add_argument('--output', default=str(DEFAULT_OUTPUT))
    parser.add_argument('--crf', default='18')
    parser.add_argument('--preset', default='medium')
    parser.add_argument('--allow-static', action='store_true')
    parser.add_argument('--tv-range', action='store_true', help='force limited-range yuv420p output')
    args = parser.parse_args()
    source = Path(args.source)
    output = Path(args.output)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    frame_dir = Path(f'/tmp/t7_mp4_{stamp}')
    frame_dir.mkdir(parents=True, exist_ok=True)
    checks = 0
    failures = 0

    def check(label, ok, detail=''):
        nonlocal checks, failures
        checks += 1
        if not ok:
            failures += 1
        print(f"{'PASS' if ok else 'FAIL'} | {label}" + (f' | {detail}' if detail else ''), flush=True)
        return bool(ok)

    print('T7 WebM -> H.264 MP4 conversion')
    print('time:', datetime.now().astimezone().isoformat())
    print('source:', source)
    print('output:', output)
    print('frame_dir:', frame_dir)
    print('tv_range:', args.tv_range)

    check('source exists', source.is_file(), str(source))
    check('output does not exist (no overwrite)', not output.exists(), str(output))
    check('ffmpeg available', shutil.which('ffmpeg') is not None, shutil.which('ffmpeg') or 'missing')
    check('ffprobe available', shutil.which('ffprobe') is not None, shutil.which('ffprobe') or 'missing')
    if failures:
        print('STATUS=FAIL')
        return 1
    rc, out, err = run(['ffmpeg', '-hide_banner', '-encoders'], timeout=30)
    check('libx264 available', 'libx264' in out, 'libx264')
    if failures:
        print('STATUS=FAIL')
        return 1

    source_sha = sha256_file(source)
    print('source_sha256:', source_sha)
    src_info = ffprobe(source)
    print('source_ffprobe:', json.dumps(src_info, ensure_ascii=False))
    check('source is WebM/Matroska', 'webm' in str(src_info.get('format_name', '')).lower(), str(src_info.get('format_name')))
    check('source has video', bool(src_info.get('video_codec')), str(src_info.get('video_codec')))
    check('source has width/height', bool(src_info.get('width') and src_info.get('height')), f"{src_info.get('width')}x{src_info.get('height')}")
    duration = src_info.get('duration_s') or 0
    check('source duration >= 25 s', duration >= 25, f'{duration:.3f} s')
    if failures:
        print('STATUS=FAIL')
        return 1

    # Source thumbnails at start/middle/end.
    src_frames = []
    src_frame_hashes = []
    for label, seconds in [('first', 0.5), ('middle', duration / 2), ('last', max(0.0, duration - 1.0))]:
        path = frame_dir / f'source_{label}.png'
        ok, detail = extract_frame(source, seconds, path)
        check(f'source {label} frame extracted', ok, detail or str(path))
        if ok:
            src_frames.append(path)
    if len(src_frames) == 3:
        hashes = [sha256_file(p) for p in src_frames]
        src_frame_hashes = hashes
        print('source_frame_sha256:', hashes)
        static = len(set(hashes)) == 1
        if static and not args.allow_static:
            check('source is not a static video', False, 'first/middle/last frames are identical')
            print('STATUS=FAIL')
            return 1
        check('source is not a static video', not static, 'frames differ' if not static else 'allowed by --allow-static')
    if failures:
        print('STATUS=FAIL')
        return 1

    if args.tv_range:
        vf = (
            'scale=1280:720:force_original_aspect_ratio=decrease:in_range=full:out_range=tv,'
            'pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p'
        )
    else:
        vf = (
            'scale=1280:720:force_original_aspect_ratio=decrease,'
            'pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=black'
        )
    cmd = [
        'ffmpeg', '-hide_banner', '-loglevel', 'error', '-n',
        '-i', str(source),
        '-vf', vf, '-r', '30',
        '-c:v', 'libx264', '-preset', args.preset, '-crf', args.crf,
        '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an',
        '-metadata', 'title=SWIFT_0 T4-2 collision visualization',
        '-metadata', 'comment=T4-2 Engineering PASS / Scientific CONDITIONAL PASS; visualization only',
        str(output)
    ]
    if args.tv_range:
        cmd[cmd.index('-pix_fmt'):cmd.index('-pix_fmt')] = ['-color_range', 'tv']
    print('ffmpeg_cmd:', ' '.join(cmd))
    rc, out, err = run(cmd, timeout=900)
    if rc != 0:
        print('ffmpeg_stderr_tail:', (err or out).strip()[-3000:])
    check('ffmpeg conversion exit 0', rc == 0, f'exit {rc}')
    check('output exists', output.is_file(), str(output))
    if failures:
        print('STATUS=FAIL')
        return 1

    out_info = ffprobe(output)
    print('output_ffprobe:', json.dumps(out_info, ensure_ascii=False))
    check('output codec is h264', out_info.get('video_codec') == 'h264', str(out_info.get('video_codec')))
    check('output is 1280x720', out_info.get('width') == 1280 and out_info.get('height') == 720, f"{out_info.get('width')}x{out_info.get('height')}")
    check('output pix_fmt is yuv420p', out_info.get('pix_fmt') == 'yuv420p', str(out_info.get('pix_fmt')))
    check('output frame rate is 30 fps', str(out_info.get('r_frame_rate')) in ('30/1', '30000/1001'), str(out_info.get('r_frame_rate')))
    out_duration = out_info.get('duration_s') or 0
    check('output duration >= 25 s', out_duration >= 25, f'{out_duration:.3f} s')
    check('output duration within 2 s of source', abs(out_duration - duration) <= 2.0, f'source {duration:.3f} s / output {out_duration:.3f} s')

    # Output thumbnails at start/middle/end.
    out_frames = []
    out_frame_hashes = []
    for label, seconds in [('first', 0.5), ('middle', out_duration / 2), ('last', max(0.0, out_duration - 1.0))]:
        path = frame_dir / f'mp4_{label}.png'
        ok, detail = extract_frame(output, seconds, path)
        check(f'output {label} frame extracted', ok, detail or str(path))
        if ok:
            out_frames.append(path)
    if len(out_frames) == 3:
        hashes = [sha256_file(p) for p in out_frames]
        out_frame_hashes = hashes
        print('output_frame_sha256:', hashes)
        check('output frames are not all identical', len(set(hashes)) > 1, 'frames differ' if len(set(hashes)) > 1 else 'identical')

    output_sha = sha256_file(output)
    print('output_size_bytes:', output.stat().st_size)
    print('output_sha256:', output_sha)
    print('thumbnail_dir:', frame_dir)
    print('==== SUMMARY ====')
    print(f'checks={checks} failures={failures}')
    status = 'PASS' if failures == 0 else 'FAIL'
    print('STATUS=' + status)
    json_out = Path(f'/tmp/t7_convert_{stamp}.json')
    json_out.write_text(json.dumps({
        'time': datetime.now().astimezone().isoformat(),
        'source': str(source),
        'tv_range': bool(args.tv_range),
        'source_sha256': source_sha,
        'source_ffprobe': src_info,
        'source_frame_sha256': src_frame_hashes,
        'output': str(output),
        'output_sha256': output_sha,
        'output_ffprobe': out_info,
        'output_frame_sha256': out_frame_hashes,
        'output_size_bytes': output.stat().st_size,
        'thumbnail_dir': str(frame_dir),
        'checks': checks,
        'failures': failures,
        'status': status,
    }, indent=2, ensure_ascii=False))
    print('json:', json_out)
    return 0 if failures == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
