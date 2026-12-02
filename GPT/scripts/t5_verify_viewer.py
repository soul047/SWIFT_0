#!/usr/bin/env python3
"""Read-only verification of the T5 viewer against the real T4-2 snapshots.

Run this AFTER the Flask server has been restarted with the T5 app.py.
It does not modify HDF5, YAML, or viewer files.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import urllib.request
from pathlib import Path

import numpy as np

EXPECTED_SHA = {
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/t4_combined_r99_box4.hdf5':
        'a2b87984b175c2ed38d7c94a1da092f3af6f21e275580c44604256dd2f9cda02',
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/t4_impact_r99_box4.yml':
        '115534657cae2218d33af79615449efd5e978ff52ffc01058cc6717b45146c70',
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots/t4_impact_r99_box4_0000.hdf5':
        'e26ce6f847f1eb4241c570049b405709e17bc5aab4fd8307f9ce89b84767fbe3',
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots/t4_impact_r99_box4_0013.hdf5':
        '8e4ac0e9b6eaff33c6a4cea1b073146ffb889fb8b564dc41306a3eb13c483f58',
    '/home/soulm/SWIFT/examples/Planetary/DemoImpactRun4/snapshots/t4_impact_r99_box4_0024.hdf5':
        '255feafcc1dc5dfa6d9793dedc1fd9d2bf467a395eed10e6ea26605d4b5ef017',
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def get_json(url: str):
    with urllib.request.urlopen(url, timeout=120) as response:
        return json.load(response)


def decode_f32(text: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(text), dtype=np.float32)


def decode_i32(text: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(text), dtype=np.int32)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='http://127.0.0.1:8765')
    parser.add_argument('--skip-sha', action='store_true')
    args = parser.parse_args()

    checks = 0
    failures = 0
    warnings = 0

    def check(ok: bool, label: str, detail: str = '') -> None:
        nonlocal checks, failures
        checks += 1
        if not ok:
            failures += 1
        print(f"{'PASS' if ok else 'FAIL'} | {label}" + (f' | {detail}' if detail else ''))

    def warn(ok: bool, label: str, detail: str = '') -> None:
        nonlocal warnings
        if not ok:
            warnings += 1
            print(f'WARN | {label}' + (f' | {detail}' if detail else ''))
        else:
            print(f'PASS | {label}' + (f' | {detail}' if detail else ''))

    print('T5 viewer verification')
    print('base:', args.base)

    snapshots = get_json(args.base + '/api/snapshots')
    names = snapshots.get('snapshots', [])
    check(len(names) == 25, 'snapshot count is 25', str(len(names)))

    meta = get_json(args.base + '/api/snapshot/meta')
    check(meta.get('count') == len(names), 'meta count matches snapshots')
    check(meta.get('origin_split') == 101131, 'origin split is 101131', str(meta.get('origin_split')))
    check(meta.get('temperature_available') is False, 'no temperature field (expected)')
    check(meta.get('entropy_available') is False, 'entropy field is all zero (expected)')
    check(meta.get('density_unit') == 'g/cm3', 'density unit is g/cm3')
    check(meta.get('ie_unit') == 'erg/g', 'internal energy unit is erg/g')

    expected_counts = [118327, 118220, 117418]
    if len(meta.get('counts', [])) == 25:
        check(meta['counts'][0] == expected_counts[0], 'snapshot 0 count', str(meta['counts'][0]))
        check(meta['counts'][12] == expected_counts[1], 'snapshot 12 count', str(meta['counts'][12]))
        check(meta['counts'][24] == expected_counts[2], 'snapshot 24 count', str(meta['counts'][24]))
    else:
        warn(False, 'meta counts length is 25', str(len(meta.get('counts', []))))

    times = meta.get('times', [])
    check(len(times) == 25, 'time array length is 25', str(len(times)))
    check(all(times[i] <= times[i + 1] for i in range(len(times) - 1)), 'times are monotonic')

    # Verify every snapshot loads and every particle count matches meta.
    for index, name in enumerate(names):
        try:
            data = get_json(f'{args.base}/api/snapshot/{index}/full')
            positions = decode_f32(data['positions_b64'])
            density = decode_f32(data['density_b64'])
            ie = decode_f32(data['internal_energy_b64'])
            material = decode_i32(data['material_id_b64'])
            origin = decode_i32(data['origin_b64'])
            n = int(data['count'])
            check(positions.size == n * 3, f'[{index}] positions length')
            check(density.size == ie.size == material.size == origin.size == n, f'[{index}] field lengths')
            check(n == meta['counts'][index], f'[{index}] count matches meta', f'{n}')
            check(np.isfinite(positions).all(), f'[{index}] positions finite')
            check(np.isfinite(density).all() and np.isfinite(ie).all(), f'[{index}] fields finite')
            check(set(np.unique(material).tolist()) <= {400, 402}, f'[{index}] MaterialID values', str(np.unique(material).tolist()))
            check(set(np.unique(origin).tolist()) <= {0, 1}, f'[{index}] origin values', str(np.unique(origin).tolist()))
        except Exception as exc:
            check(False, f'[{index}] full endpoint', str(exc))

    # Compare the legacy positions endpoint with the full endpoint on 0/12/24.
    for index in (0, 12, 24):
        old = get_json(f'{args.base}/api/snapshot/{index}')
        full = get_json(f'{args.base}/api/snapshot/{index}/full')
        old_positions = np.asarray(old['positions'], dtype=np.float32)
        full_positions = decode_f32(full['positions_b64'])
        check(old_positions.size == full_positions.size, f'[{index}] legacy/full positions length')
        if old_positions.size == full_positions.size:
            check(np.allclose(old_positions, full_positions, rtol=0, atol=1e-6), f'[{index}] coordinates unchanged')
        check(old['count'] == full['count'], f'[{index}] legacy/full count')

    # MaterialID and origin totals on the first snapshot.
    first = get_json(args.base + '/api/snapshot/0/full')
    material = decode_i32(first['material_id_b64'])
    origin = decode_i32(first['origin_b64'])
    mat_counts = {int(k): int(v) for k, v in zip(*np.unique(material, return_counts=True))}
    origin_counts = {int(k): int(v) for k, v in zip(*np.unique(origin, return_counts=True))}
    check(mat_counts == {400: 82843, 402: 35484}, 'snapshot 0 MaterialID counts', str(mat_counts))
    check(origin_counts == {0: 101131, 1: 17196}, 'snapshot 0 origin counts', str(origin_counts))

    if not args.skip_sha:
        for path_str, expected in EXPECTED_SHA.items():
            path = Path(path_str)
            if not path.is_file():
                warn(False, 'SHA file missing', path_str)
                continue
            actual = sha256_file(path)
            check(actual == expected, 'SHA-256 unchanged', path_str)

    print('==== SUMMARY ====')
    print(f'checks={checks} failures={failures} warnings={warnings}')
    print('STATUS=' + ('PASS' if failures == 0 else 'FAIL'))
    return 0 if failures == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
