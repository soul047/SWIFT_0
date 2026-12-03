#!/usr/bin/env python3
"""T7 read-only preflight: FFmpeg/FFprobe, MediaRecorder, server, snapshots.

This script does NOT install packages, restart the server, convert video, or
write to HDF5/YAML/SWIFT. It only reads files, HTTP endpoints, and process
metadata. Outputs go to /tmp/t7_preflight_<timestamp>.{json,log}.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

SNAPSHOT_DIR = Path('/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots')
RUN_DIR = Path('/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4')
VIEWER_DIR = Path('/home/soulm/SWIFT/universe_simulator')
STATIC_JS = VIEWER_DIR / 'static' / 'app.js'
APP_PY = VIEWER_DIR / 'app.py'
BASE = 'http://127.0.0.1:8765'
EXPECTED_JS_SHA = '43fc99dc3d554723dc5054f11f3650cb493bc92be24959e9eb4046bd12dadef6'
EXPECTED_SHA = {
    str(RUN_DIR / 't4_combined_r99_box4.hdf5'):
        'a2b87984b175c2ed38d7c94a1da092f3af6f21e275580c44604256dd2f9cda02',
    str(RUN_DIR / 't4_impact_r99_box4.yml'):
        '115534657cae2218d33af79615449efd5e978ff52ffc01058cc6717b45146c70',
    str(SNAPSHOT_DIR / 't4_impact_r99_box4_0000.hdf5'):
        'e26ce6f847f1eb4241c570049b405709e17bc5aab4fd8307f9ce89b84767fbe3',
    str(SNAPSHOT_DIR / 't4_impact_r99_box4_0013.hdf5'):
        '8e4ac0e9b6eaff33c6a4cea1b073146ffb889fb8b564dc41306a3eb13c483f58',
    str(SNAPSHOT_DIR / 't4_impact_r99_box4_0024.hdf5'):
        '255feafcc1dc5dfa6d9793dedc1fd9d2bf467a395eed10e6ea26605d4b5ef017',
}

checks = 0
failures = 0
warnings = 0
lines = []
results = []


def emit(text: str = '') -> None:
    print(text, flush=True)
    lines.append(text)


def section(title: str) -> None:
    emit()
    emit('===== ' + title + ' =====')


def check(label: str, ok: bool, detail: str = '') -> bool:
    global checks, failures
    checks += 1
    if not ok:
        failures += 1
    tag = 'PASS' if ok else 'FAIL'
    emit(f'{tag} | {label}' + (f' | {detail}' if detail else ''))
    results.append({'kind': 'check', 'label': label, 'ok': bool(ok), 'detail': detail})
    return bool(ok)


def warn(label: str, ok: bool, detail: str = '') -> bool:
    global warnings
    if not ok:
        warnings += 1
        emit(f'WARN | {label}' + (f' | {detail}' if detail else ''))
    else:
        emit(f'PASS | {label}' + (f' | {detail}' if detail else ''))
    results.append({'kind': 'warn', 'label': label, 'ok': bool(ok), 'detail': detail})
    return bool(ok)


def run(cmd, timeout=30, cwd=None):
    try:
        proc = subprocess.run(
            cmd, cwd=str(cwd) if cwd else None, capture_output=True,
            text=True, timeout=timeout, check=False
        )
        return proc.returncode, proc.stdout, proc.stderr
    except Exception as exc:
        return 127, '', f'{type(exc).__name__}: {exc}'


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def get_json(url: str, timeout=120):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.load(response)


def first_line(text: str) -> str:
    return text.strip().splitlines()[0] if text.strip() else ''


def grep_lines(path: Path, pattern: str, limit=40):
    if not path.is_file():
        return []
    regex = re.compile(pattern, re.IGNORECASE)
    found = []
    try:
        with path.open('r', errors='replace') as handle:
            for number, line in enumerate(handle, 1):
                if regex.search(line):
                    found.append((number, line.rstrip('\n')))
                    if len(found) >= limit:
                        break
    except Exception:
        return []
    return found


def ffprobe_summary(path: Path):
    rc, out, err = run([
        'ffprobe', '-v', 'error', '-show_entries',
        'format=format_name,duration,size,bit_rate:'
        'stream=index,codec_name,codec_type,width,height,r_frame_rate,avg_frame_rate,bit_rate',
        '-of', 'json', str(path)
    ], timeout=30)
    if rc != 0:
        return {'path': str(path), 'error': first_line(err) or f'ffprobe exit {rc}'}
    try:
        data = json.loads(out)
    except Exception as exc:
        return {'path': str(path), 'error': f'json: {exc}'}
    fmt = data.get('format', {})
    streams = data.get('streams', [])
    video = next((s for s in streams if s.get('codec_type') == 'video'), {})
    return {
        'path': str(path),
        'format_name': fmt.get('format_name'),
        'duration_s': float(fmt['duration']) if fmt.get('duration') not in (None, 'N/A') else None,
        'size_bytes': int(fmt['size']) if fmt.get('size') not in (None, 'N/A') else path.stat().st_size,
        'bit_rate': int(fmt['bit_rate']) if fmt.get('bit_rate') not in (None, 'N/A') else None,
        'video_codec': video.get('codec_name'),
        'width': video.get('width'),
        'height': video.get('height'),
        'r_frame_rate': video.get('r_frame_rate'),
        'avg_frame_rate': video.get('avg_frame_rate'),
        'stream_count': len(streams),
    }


def find_recordings(limit=20):
    roots = [
        Path('/mnt/c/Users/soulm/Downloads'),
        Path('/mnt/c/Users/soulm/Videos'),
        Path('/mnt/c/Users/soulm/Desktop'),
        Path('/home/soulm/Downloads'),
        Path('/home/soulm'),
        VIEWER_DIR,
    ]
    found = []
    seen = set()
    for root in roots:
        if not root.is_dir():
            continue
        max_depth = 2 if str(root) == '/home/soulm' else 3
        base_depth = len(root.parts)
        for current, dirs, files in os.walk(root):
            depth = len(Path(current).parts) - base_depth
            if depth >= max_depth:
                dirs[:] = []
            for name in files:
                if not name.lower().endswith(('.webm', '.mp4')):
                    continue
                path = Path(current) / name
                key = str(path)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    stat = path.stat()
                except OSError:
                    continue
                if stat.st_size <= 0:
                    continue
                found.append({
                    'path': key, 'size_bytes': stat.st_size,
                    'mtime': datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(),
                })
    found.sort(key=lambda item: item['mtime'], reverse=True)
    return found[:limit]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default=BASE)
    parser.add_argument('--json-out', default='')
    args = parser.parse_args()
    base = args.base.rstrip('/')
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    json_out = Path(args.json_out) if args.json_out else Path(f'/tmp/t7_preflight_{stamp}.json')
    log_out = Path(f'/tmp/t7_preflight_{stamp}.log')

    emit('T7 read-only preflight')
    emit('time: ' + datetime.now().astimezone().isoformat())
    emit('base: ' + base)
    emit('snapshot_dir: ' + str(SNAPSHOT_DIR))

    # 1. FFmpeg / FFprobe
    section('1. FFmpeg / FFprobe')
    ffmpeg = shutil.which('ffmpeg')
    ffprobe = shutil.which('ffprobe')
    check('ffmpeg found', ffmpeg is not None, ffmpeg or 'not found')
    check('ffprobe found', ffprobe is not None, ffprobe or 'not found')
    if ffmpeg:
        rc, out, err = run([ffmpeg, '-version'], timeout=20)
        emit('ffmpeg_version: ' + first_line(out))
        emit('ffmpeg_config_has_libx264: ' + str('--enable-libx264' in out))
    if ffprobe:
        rc, out, err = run([ffprobe, '-version'], timeout=20)
        emit('ffprobe_version: ' + first_line(out))
    if ffmpeg:
        rc, out, err = run([ffmpeg, '-hide_banner', '-encoders'], timeout=30)
        encoders = out
        h264_encoders = sorted(set(re.findall(r'\b(h264\S*|libx264\S*)\b', encoders)))
        emit('h264_encoders: ' + (', '.join(h264_encoders) if h264_encoders else 'none'))
        check('libx264 encoder available', 'libx264' in encoders, 'libx264' if 'libx264' in encoders else 'not listed')
        rc, out, err = run([ffmpeg, '-hide_banner', '-muxers'], timeout=30)
        check('mp4 muxer available', bool(re.search(r'\bmp4\b', out)), 'mp4')
        rc, out, err = run([ffmpeg, '-hide_banner', '-demuxers'], timeout=30)
        check('webm/matroska demuxer available', bool(re.search(r'\b(webm|matroska)\b', out)), 'webm/matroska')

    # 2. MediaRecorder implementation
    section('2. MediaRecorder / recording code')
    check('static/app.js exists', STATIC_JS.is_file(), str(STATIC_JS))
    if STATIC_JS.is_file():
        actual_js_sha = sha256_file(STATIC_JS)
        check('static/app.js SHA-256 is T5 v1', actual_js_sha == EXPECTED_JS_SHA, actual_js_sha)
        for number, line in grep_lines(STATIC_JS, r'captureStream|MediaRecorder|mimeType|videoBitsPerSecond|setSize|setPixelRatio|clientWidth|clientHeight|recordButton', limit=60):
            emit(f'app.js:{number}: {line}')
        check('canvas.captureStream present', bool(grep_lines(STATIC_JS, r'captureStream')), 'captureStream')
        check('MediaRecorder present', bool(grep_lines(STATIC_JS, r'MediaRecorder')), 'MediaRecorder')
        check('videoBitsPerSecond present', bool(grep_lines(STATIC_JS, r'videoBitsPerSecond')), 'bitrate')
    check('app.py exists', APP_PY.is_file(), str(APP_PY))
    if APP_PY.is_file():
        routes = [line.strip() for _, line in grep_lines(APP_PY, r"@app\.(get|post)\(['\"]/", limit=40)]
        emit('app.py_routes: ' + ' ; '.join(routes))
        check('/api/snapshots route present', any('/api/snapshots' in r for r in routes), '')
        check('/api/snapshot/<index> route present', any('/api/snapshot/<int:index>' in r for r in routes), '')
        check('/api/snapshot/meta route present', any('/api/snapshot/meta' in r for r in routes), '')

    # 3. Server status
    section('3. Server status')
    rc, out, err = run(['ss', '-ltnp', 'sport = :8765'], timeout=10)
    emit('ss: ' + (out.strip() or err.strip() or 'no output'))
    pid_match = re.search(r'pid=(\d+)', out)
    check('port 8765 LISTEN', 'LISTEN' in out, out.strip()[:300])
    if pid_match:
        emit('server_pid: ' + pid_match.group(1))
    rc, out, err = run(['pgrep', '-af', 'app.py'], timeout=10)
    emit('pgrep_app.py: ' + (out.strip() or 'none'))
    health = None
    snapshots = None
    meta = None
    try:
        health = get_json(base + '/health', timeout=5)
        check('/health ok', health.get('status') == 'ok' and health.get('data_dir_exists') is True, json.dumps(health, ensure_ascii=False))
    except Exception as exc:
        check('/health reachable', False, f'{type(exc).__name__}: {exc}')
    try:
        snapshots = get_json(base + '/api/snapshots', timeout=15)
        names = snapshots.get('snapshots', [])
        check('/api/snapshots count is 25', len(names) == 25, str(len(names)))
        check('/api/snapshots data_dir is T4-2', str(SNAPSHOT_DIR) == snapshots.get('data_dir'), str(snapshots.get('data_dir')))
        emit('snapshots_first: ' + (names[0] if names else 'none'))
        emit('snapshots_last: ' + (names[-1] if names else 'none'))
    except Exception as exc:
        check('/api/snapshots reachable', False, f'{type(exc).__name__}: {exc}')
    try:
        emit('meta: scanning 25 snapshots (may take 10-30 s)...')
        meta = get_json(base + '/api/snapshot/meta', timeout=90)
        emit('meta_count: ' + str(meta.get('count')))
        emit('meta_density: ' + f"{meta.get('density_min')} .. {meta.get('density_max')} g/cm3")
        emit('meta_ie: ' + f"{meta.get('ie_min')} .. {meta.get('ie_max')} erg/g")
        emit('meta_origin: ' + json.dumps(meta.get('origin_counts'), ensure_ascii=False))
        emit('meta_temperature_available: ' + str(meta.get('temperature_available')))
        emit('meta_entropy_available: ' + str(meta.get('entropy_available')))
        check('/meta count is 25', meta.get('count') == 25, str(meta.get('count')))
        check('/meta origin counts are 101131/17196', meta.get('origin_counts') == {'target': 101131, 'impactor': 17196}, json.dumps(meta.get('origin_counts'), ensure_ascii=False))
        check('/meta temperature_available is false', meta.get('temperature_available') is False, str(meta.get('temperature_available')))
    except Exception as exc:
        check('/api/snapshot/meta reachable', False, f'{type(exc).__name__}: {exc}')

    # 4. Snapshot files and SHA
    section('4. Snapshot files and SHA-256')
    files = sorted(SNAPSHOT_DIR.glob('t4_impact_r99_box4_*.hdf5'))
    check('snapshot count is 25', len(files) == 25, str(len(files)))
    if files:
        emit('snapshot_first: ' + files[0].name)
        emit('snapshot_last: ' + files[-1].name)
        emit('snapshot_total_size: ' + str(sum(p.stat().st_size for p in files)) + ' bytes')
        emit('snapshot_0000_mtime: ' + datetime.fromtimestamp(files[0].stat().st_mtime).astimezone().isoformat())
        emit('snapshot_0024_mtime: ' + datetime.fromtimestamp(files[-1].stat().st_mtime).astimezone().isoformat())
    for path_str, expected in EXPECTED_SHA.items():
        path = Path(path_str)
        if not path.is_file():
            check('SHA file exists', False, path_str)
            continue
        actual = sha256_file(path)
        check('SHA-256 unchanged', actual == expected, path_str)

    # 5. Existing recordings
    section('5. Existing recordings')
    recordings = find_recordings()
    if not recordings:
        warn('no .webm/.mp4 recording found', False, 'record a short test after approval')
    else:
        emit('recording_candidates: ' + str(len(recordings)))
        for item in recordings[:10]:
            emit(f"candidate: {item['mtime']} | {item['size_bytes']} B | {item['path']}")
        if ffprobe:
            for item in recordings[:5]:
                summary = ffprobe_summary(Path(item['path']))
                emit('ffprobe: ' + json.dumps(summary, ensure_ascii=False))
                if summary.get('error'):
                    warn('ffprobe readable', False, summary['error'])
                else:
                    check('recording video stream', bool(summary.get('video_codec')), summary.get('video_codec') or 'none')
                    check('recording width/height', bool(summary.get('width') and summary.get('height')), f"{summary.get('width')}x{summary.get('height')}")
        else:
            warn('ffprobe available for recording inspection', False, 'ffprobe missing')

    # 6. Disk / CPU
    section('6. Disk / CPU')
    disk_path = RUN_DIR if RUN_DIR.exists() else Path('/home/soulm')
    if not disk_path.exists():
        disk_path = Path('/')
    usage = shutil.disk_usage(str(disk_path))
    emit(f'disk_free_gb: {usage.free / 1e9:.1f}')
    emit(f'disk_total_gb: {usage.total / 1e9:.1f}')
    emit('cpu_count: ' + str(os.cpu_count()))
    rc, out, err = run(['free', '-h'], timeout=10)
    if out:
        emit('free: ' + ' | '.join(out.strip().splitlines()[:2]))
    check('disk free >= 1 GB', usage.free >= 1_000_000_000, f'{usage.free / 1e9:.1f} GB')

    # 7. Server log errors
    section('7. Server log errors')
    log_candidates = [Path('/tmp/swift-viewer-8765-t5.log'), Path('/tmp/swift-viewer-8765-t6-patched.log')]
    for log_path in log_candidates:
        if not log_path.is_file():
            continue
        emit('log: ' + str(log_path))
        tail = log_path.read_text(errors='replace').splitlines()[-10:]
        for line in tail:
            emit('log_tail: ' + line)
        errors = [(n, l) for n, l in grep_lines(log_path, r' 500 |Traceback|ERROR|Exception', limit=10)]
        check('no server 500/Traceback in ' + log_path.name, not errors, str(errors[:3]))

    section('SUMMARY')
    emit(f'checks={checks} failures={failures} warnings={warnings}')
    status = 'FAIL' if failures else ('WARN' if warnings else 'PASS')
    emit('STATUS=' + status)
    emit('json=' + str(json_out))
    emit('log=' + str(log_out))

    payload = {
        'time': datetime.now().astimezone().isoformat(),
        'base': base,
        'snapshot_dir': str(SNAPSHOT_DIR),
        'checks': checks,
        'failures': failures,
        'warnings': warnings,
        'status': status,
        'results': results,
        'lines': lines,
        'recordings': recordings,
    }
    json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
    log_out.write_text('\n'.join(lines) + '\n')
    return 0 if failures == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
