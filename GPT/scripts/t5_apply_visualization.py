#!/usr/bin/env python3
"""Apply the T5 3D Scientific Visualization v1 files to the local viewer.

This script is read-only with respect to SWIFT data. It backs up the viewer
files, replaces them with the reviewed T5 versions, and runs syntax/import
checks. It does NOT start, stop, or restart the Flask server.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

VIEWER_DIR = Path('/home/soulm/SWIFT/universe_simulator')
STATIC_DIR = VIEWER_DIR / 'static'
APP_PATH = VIEWER_DIR / 'app.py'
STAMP = datetime.now().strftime('%Y%m%d_%H%M%S')

RAW_BASE = 'https://raw.githubusercontent.com/soul047/SWIFT_0/{commit}/GPT/viewer/t5'
EXPECTED = {
    'backend_t5.py': 'aa8f185d0afd9cae14bb53fbef1a10e11b842393ecd0bf1cde40c6ada66fdbb8',
    'index.html': '0b693242d7a5f68767b12cb51d18f4ad93caecde4247c596af18d19b0bce8c60',
    'app.js': '43fc99dc3d554723dc5054f11f3650cb493bc92be24959e9eb4046bd12dadef6',
    'style_additions.css': 'b03d9343948d7d408177f443e2c49e14e83fdbf3af8ec6257c486f63df0bff9b',
}

KNOWN_DATA_FILES = [
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/t4_combined_r99_box4.hdf5',
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/t4_impact_r99_box4.yml',
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots/t4_impact_r99_box4_0000.hdf5',
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots/t4_impact_r99_box4_0013.hdf5',
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots/t4_impact_r99_box4_0024.hdf5',
]

T5_BLOCK_MARKER = '# === T5 3D SCIENTIFIC VISUALIZATION EXTENSION'
IC_MARKER = '# === IC VIEWER EXTENSION'
CSS_MARKER = '/* === T5 3D SCIENTIFIC VISUALIZATION ADDITIONS'


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def download(commit: str, name: str) -> bytes:
    url = RAW_BASE.format(commit=commit) + '/' + name
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read()
    actual = sha256_bytes(data)
    expected = EXPECTED[name]
    if actual != expected:
        raise SystemExit(f'FAIL | {name} SHA-256 mismatch: {actual} != {expected}')
    print(f'PASS | download {name} | {actual}')
    return data


def backup(path: Path) -> Path:
    target = path.with_name(path.name + f'.bak_T5VIS_{STAMP}')
    shutil.copy2(path, target)
    print(f'BACKUP | {target}')
    return target


def main() -> int:
    global VIEWER_DIR, STATIC_DIR, APP_PATH, RAW_BASE
    parser = argparse.ArgumentParser()
    parser.add_argument('--commit', required=True, help='SWIFT_0 commit containing GPT/viewer/t5 files')
    parser.add_argument('--viewer-dir', default=str(VIEWER_DIR), help='viewer directory (default: WSL path)')
    parser.add_argument('--raw-base', default=RAW_BASE, help='raw file base URL (default: GitHub commit URL)')
    args = parser.parse_args()

    VIEWER_DIR = Path(args.viewer_dir).expanduser()
    STATIC_DIR = VIEWER_DIR / 'static'
    APP_PATH = VIEWER_DIR / 'app.py'
    RAW_BASE = args.raw_base

    print('T5 3D Scientific Visualization v1 apply')
    print('start:', datetime.now().isoformat(timespec='seconds'))
    print('viewer:', VIEWER_DIR)
    print('commit:', args.commit)

    checks = 0
    failures = 0

    def check(ok: bool, label: str, detail: str = '') -> None:
        nonlocal checks, failures
        checks += 1
        if not ok:
            failures += 1
        print(f"{'PASS' if ok else 'FAIL'} | {label}" + (f' | {detail}' if detail else ''))

    check(VIEWER_DIR.is_dir(), 'viewer dir exists', str(VIEWER_DIR))
    check(APP_PATH.is_file(), 'app.py exists', str(APP_PATH))
    check((STATIC_DIR / 'index.html').is_file(), 'static/index.html exists')
    check((STATIC_DIR / 'app.js').is_file(), 'static/app.js exists')
    check((STATIC_DIR / 'style.css').is_file(), 'static/style.css exists')
    if failures:
        print('STATUS=FAIL')
        return 1

    before_data = {}
    for path_str in KNOWN_DATA_FILES:
        path = Path(path_str)
        if path.is_file():
            before_data[path_str] = sha256_file(path)
            print(f'DATA | before | {before_data[path_str]} | {path}')

    downloaded = {name: download(args.commit, name) for name in EXPECTED}

    # 1) app.py: insert the T5 block immediately before the IC extension.
    app_text = APP_PATH.read_text(encoding='utf-8')
    if T5_BLOCK_MARKER in app_text:
        print('SKIP | app.py already contains T5 block')
    else:
        check(IC_MARKER in app_text, 'app.py IC marker found')
        if failures:
            print('STATUS=FAIL')
            return 1
        block = downloaded['backend_t5.py'].decode('utf-8').rstrip() + '\n\n'
        new_app_text = app_text.replace(IC_MARKER, block + IC_MARKER, 1)
        backup(APP_PATH)
        APP_PATH.write_text(new_app_text, encoding='utf-8')
        print('PATCHED | app.py T5 block inserted')

    # 2) index.html and app.js: full replacement.
    for name, target in (('index.html', STATIC_DIR / 'index.html'), ('app.js', STATIC_DIR / 'app.js')):
        backup(target)
        target.write_bytes(downloaded[name])
        print(f'PATCHED | {target}')

    # 3) style.css: append T5 rules once.
    style_path = STATIC_DIR / 'style.css'
    style_text = style_path.read_text(encoding='utf-8')
    if CSS_MARKER in style_text:
        print('SKIP | style.css already contains T5 additions')
    else:
        backup(style_path)
        addition = downloaded['style_additions.css'].decode('utf-8').rstrip() + '\n'
        style_path.write_text(style_text.rstrip() + '\n' + addition, encoding='utf-8')
        print('PATCHED | style.css T5 additions appended')

    # 4) Syntax and import checks. This imports the Flask app but does not run it.
    try:
        subprocess.run([sys.executable, '-m', 'py_compile', str(APP_PATH)], check=True)
        check(True, 'py_compile app.py')
    except subprocess.CalledProcessError as exc:
        check(False, 'py_compile app.py', str(exc))
        print('STATUS=FAIL')
        return 1

    import_code = (
        'import app; '
        'print("IMPORT OK"); '
        'print(sorted(r.rule for r in app.app.url_map.iter_rules()))'
    )
    result = subprocess.run(
        [sys.executable, '-c', import_code],
        cwd=str(VIEWER_DIR),
        capture_output=True,
        text=True,
    )
    check(result.returncode == 0, 'import app', result.stderr.strip()[:500])
    if result.stdout:
        print(result.stdout.strip())

    # 5) Data files must be unchanged.
    for path_str, before in before_data.items():
        after = sha256_file(Path(path_str))
        check(after == before, 'data SHA-256 unchanged', path_str)

    print('==== SUMMARY ====')
    print(f'checks={checks} failures={failures}')
    print(f'backup_suffix=.bak_T5VIS_{STAMP}')
    print(f'python={sys.executable}')
    print('server_restarted=False')
    print('restart_required=True')
    print('next=report changes and wait for user approval before restarting the Flask server')
    print('STATUS=' + ('PASS' if failures == 0 else 'FAIL'))
    print('end:', datetime.now().isoformat(timespec='seconds'))
    return 0 if failures == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
