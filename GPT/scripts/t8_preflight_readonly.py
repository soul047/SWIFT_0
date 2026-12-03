#!/usr/bin/env python3
"""T8 read-only preflight for the SWIFT_0 WSL environment.

This script only reads files, directory metadata, and Git state. It does not
modify the SWIFT trees, HDF5/YAML files, viewer, or Flask server. It writes
only /tmp/t8_preflight_<timestamp>.json and .log unless --json-out/--log-out
are given.

Usage (WSL):
  /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
    /tmp/t8_preflight_readonly.py

Optional:
  --impact-root /home/soulm/SWIFT
  --settling-root /home/soulm/SWIFT-settling-build
  --viewer-root /home/soulm/SWIFT/universe_simulator
  --backup-root /home/soulm/SWIFT-build-backups
  --hash-snapshots       # also hash snapshot HDF5 files (slow)
  --no-hash-key-files    # skip SHA-256 of key files
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path

STAMP = datetime.now().strftime('%Y%m%d_%H%M%S')
DEFAULT_JSON = Path(f'/tmp/t8_preflight_{STAMP}.json')
DEFAULT_LOG = Path(f'/tmp/t8_preflight_{STAMP}.log')
RUN_DIR_RE = re.compile(r'^(?:DemoImpactRun|IC_run_|settling_run_)([A-Za-z0-9_-]+)$')


class Report:
    def __init__(self):
        self.checks = []
        self.pass_n = 0
        self.fail_n = 0
        self.warn_n = 0

    def add(self, level: str, name: str, detail: str = '') -> None:
        level = level.upper()
        if level == 'PASS':
            self.pass_n += 1
        elif level == 'FAIL':
            self.fail_n += 1
        elif level == 'WARN':
            self.warn_n += 1
        self.checks.append({'level': level, 'name': name, 'detail': detail})
        print(f'{level} | {name}' + (f' | {detail}' if detail else ''), flush=True)

    def info(self, name: str, detail: str = '') -> None:
        self.add('INFO', name, detail)

    def summary(self) -> dict:
        status = 'FAIL' if self.fail_n else ('WARN' if self.warn_n else 'PASS')
        return {
            'status': status,
            'pass': self.pass_n,
            'fail': self.fail_n,
            'warn': self.warn_n,
            'checks': self.checks,
        }


def run(cmd: list[str], cwd: Path | None = None, timeout: int = 30):
    try:
        proc = subprocess.run(
            cmd, cwd=str(cwd) if cwd else None, capture_output=True,
            text=True, timeout=timeout, check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except Exception as exc:  # noqa: BLE001
        return 127, '', f'{type(exc).__name__}: {exc}'


def sha256_file(path: Path, max_bytes: int | None = None) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def file_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return -1


def du_bytes(path: Path) -> int:
    total = 0
    for root, dirs, files in os.walk(path, followlinks=False):
        dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__')]
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                pass
    return total


def count_files(path: Path, pattern: str = '*') -> int:
    if not path.is_dir():
        return 0
    try:
        return sum(1 for p in path.rglob(pattern) if p.is_file())
    except OSError:
        return -1


def git_state(repo: Path, rep: Report) -> dict:
    state = {'path': str(repo), 'exists': repo.is_dir()}
    if not repo.is_dir():
        rep.add('WARN', 'git tree missing', str(repo))
        return state
    rc, out, err = run(['git', 'rev-parse', 'HEAD'], repo)
    state['head'] = out if rc == 0 else None
    state['head_error'] = err if rc != 0 else None
    rc, out, err = run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], repo)
    state['branch'] = out if rc == 0 else None
    rc, out, err = run(['git', '--no-optional-locks', 'status', '--porcelain'], repo)
    lines = [ln for ln in out.splitlines() if ln.strip()] if rc == 0 else []
    state['status_lines'] = lines[:200]
    state['status_count'] = len(lines)
    state['modified'] = sum(1 for ln in lines if not ln.startswith('??'))
    state['untracked'] = sum(1 for ln in lines if ln.startswith('??'))
    rc, out, err = run(['git', 'remote', '-v'], repo)
    remotes = []
    if rc == 0:
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2:
                url = re.sub(r'//[^/@]+@', '//***@', parts[1])
                remotes.append({'name': parts[0], 'url': url})
    state['remotes'] = remotes
    rep.info('git state', f'{repo} | HEAD={state.get("head")} | branch={state.get("branch")} | modified={state["modified"]} | untracked={state["untracked"]}')
    if state['modified'] or state['untracked']:
        rep.add('WARN', 'git working tree not clean', f'{repo} | modified={state["modified"]} | untracked={state["untracked"]}')
    else:
        rep.add('PASS', 'git working tree clean', str(repo))
    return state


def scan_run_dirs(base: Path, rep: Report, hash_key_files: bool, hash_snapshots: bool) -> list[dict]:
    runs = []
    if not base.is_dir():
        rep.add('WARN', 'planetary base missing', str(base))
        return runs
    try:
        entries = sorted([p for p in base.iterdir() if p.is_dir()], key=lambda p: p.name)
    except OSError as exc:
        rep.add('FAIL', 'cannot list planetary base', f'{base}: {exc}')
        return runs
    for p in entries:
        m = RUN_DIR_RE.match(p.name)
        if not m:
            continue
        run_id = m.group(1)
        snapshots = p / 'snapshots'
        restart = p / 'restart'
        yamls = sorted(p.glob('*.yml')) + sorted(p.glob('*.yaml'))
        hdf5s = sorted(p.glob('*.hdf5')) + sorted(p.glob('*.h5'))
        logs = sorted(p.glob('*.log'))
        manifests = sorted(p.glob('*manifest*.json'))
        info = {
            'dir': str(p),
            'name': p.name,
            'run_id_from_dir': run_id,
            'size_bytes': du_bytes(p),
            'snapshots': count_files(snapshots, '*.hdf5') if snapshots.is_dir() else 0,
            'restart_files': count_files(restart, '*') if restart.is_dir() else 0,
            'statistics': (p / 'statistics.txt').is_file(),
            'yaml': [str(x) for x in yamls],
            'hdf5': [str(x) for x in hdf5s],
            'logs': [str(x) for x in logs],
            'manifests': [str(x) for x in manifests],
            'key_sha256': {},
        }
        for key in [p / 'swift_run.log', p / 'run.log']:
            if key.is_file():
                info['key_sha256'][str(key)] = sha256_file(key)
        if hash_key_files:
            for f in yamls + hdf5s:
                try:
                    if f.stat().st_size <= 200 * 1024 * 1024:
                        info['key_sha256'][str(f)] = sha256_file(f)
                except OSError:
                    pass
        if hash_snapshots and snapshots.is_dir():
            for f in sorted(snapshots.glob('*.hdf5')):
                info['key_sha256'][str(f)] = sha256_file(f)
        runs.append(info)
        rep.info('run dir', f'{p.name} | size={info["size_bytes"]} B | snapshots={info["snapshots"]} | restart={info["restart_files"]} | yaml={len(yamls)} | hdf5={len(hdf5s)} | logs={len(logs)} | manifests={len(manifests)}')
    rep.add('PASS' if runs else 'WARN', 'run dir scan', f'{base} | {len(runs)} run directories')
    return runs


def parse_yaml_restart(path: Path) -> dict:
    result = {'path': str(path), 'restarts_block': False, 'enable': None, 'delta_hours': None, 'onexit': None}
    try:
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return result
    in_block = False
    for line in lines:
        if re.match(r'^Restarts:\s*$', line):
            in_block = True
            result['restarts_block'] = True
            continue
        if in_block:
            if line and not line[0].isspace():
                break
            m = re.match(r'\s+(enable|delta_hours|onexit):\s*(\S+)', line)
            if m:
                result[m.group(1)] = m.group(2)
    return result


def scan_logs(runs: list[dict], rep: Report) -> list[dict]:
    rows = []
    for run in runs:
        for log in run['logs']:
            p = Path(log)
            try:
                text = p.read_text(encoding='utf-8', errors='replace')[-200000:]
            except OSError:
                continue
            exits = re.findall(r'SWIFT_EXIT\s*=\s*(-?\d+)', text)
            bye = 'done. Bye.' in text
            errors = [ln.strip() for ln in text.splitlines() if re.search(r'\bError\b|\bERROR\b|FAIL', ln)][-5:]
            rows.append({
                'path': log,
                'swift_exit': exits[-1] if exits else None,
                'done_bye': bye,
                'recent_error_lines': errors,
            })
            rep.info('log', f'{p.name} | SWIFT_EXIT={exits[-1] if exits else "?"} | done.Bye={bye} | errors={len(errors)}')
    return rows


def scan_manifests(runs: list[dict], rep: Report) -> list[dict]:
    rows = []
    for run in runs:
        for mpath in run['manifests']:
            p = Path(mpath)
            try:
                data = json.loads(p.read_text(encoding='utf-8'))
            except Exception as exc:  # noqa: BLE001
                rep.add('WARN', 'manifest parse failed', f'{p}: {exc}')
                continue
            execution = data.get('execution') if isinstance(data, dict) else None
            outputs = data.get('outputs') if isinstance(data, dict) else None
            verification = data.get('verification') if isinstance(data, dict) else None
            row = {
                'path': str(p),
                'run_id': data.get('run_id') if isinstance(data, dict) else None,
                'has_execution': isinstance(execution, dict),
                'execution': execution,
                'has_outputs': isinstance(outputs, dict),
                'outputs': outputs,
                'has_verification': isinstance(verification, dict),
                'verification': verification,
            }
            rows.append(row)
            missing = []
            if not row['has_execution'] or not execution:
                missing.append('execution')
            elif execution.get('start') is None or execution.get('end') is None or execution.get('exit_code') is None:
                missing.append('start/end/exit_code')
            if not row['has_outputs'] or not outputs:
                missing.append('outputs')
            if not row['has_verification'] or not verification:
                missing.append('verification')
            if missing:
                rep.add('WARN', 'manifest incomplete', f'{p.name} | run_id={row["run_id"]} | missing={",".join(missing)}')
            else:
                rep.add('PASS', 'manifest complete', f'{p.name} | run_id={row["run_id"]}')
    return rows


def scan_backups(backup_root: Path, viewer_root: Path, rep: Report) -> dict:
    result = {'backup_root': str(backup_root), 'root_exists': backup_root.is_dir(), 'entries': [], 'viewer_backups': []}
    if backup_root.is_dir():
        try:
            for p in sorted(backup_root.iterdir(), key=lambda x: x.name):
                result['entries'].append({
                    'name': p.name,
                    'type': 'dir' if p.is_dir() else 'file',
                    'size_bytes': du_bytes(p) if p.is_dir() else file_size(p),
                    'mtime': datetime.fromtimestamp(p.stat().st_mtime).astimezone().isoformat(),
                })
        except OSError as exc:
            rep.add('WARN', 'cannot list backup root', f'{backup_root}: {exc}')
    else:
        rep.add('WARN', 'backup root missing', str(backup_root))
    if viewer_root.is_dir():
        seen = set()
        for pattern in ('app.py.bak_*', 'static/*.bak_*', '*.bak_*'):
            for p in sorted(viewer_root.glob(pattern)):
                if p.is_file() and str(p) not in seen:
                    seen.add(str(p))
                    result['viewer_backups'].append({
                        'path': str(p),
                        'size_bytes': file_size(p),
                        'mtime': datetime.fromtimestamp(p.stat().st_mtime).astimezone().isoformat(),
                    })
    rep.info('backup inventory', f'root={backup_root} exists={result["root_exists"]} entries={len(result["entries"])} viewer_backups={len(result["viewer_backups"])}')
    if not result['root_exists']:
        rep.add('WARN', 'no central backup root', str(backup_root))
    return result


def scan_gitignore(tree: Path, rep: Report) -> dict:
    result = {'path': str(tree / '.gitignore'), 'exists': False, 'rules': []}
    p = tree / '.gitignore'
    if not p.is_file():
        rep.add('WARN', 'gitignore missing', str(p))
        return result
    result['exists'] = True
    try:
        result['rules'] = [ln.strip() for ln in p.read_text(encoding='utf-8', errors='replace').splitlines() if ln.strip() and not ln.strip().startswith('#')]
    except OSError:
        pass
    wanted = ['*.hdf5', '*.h5', 'snapshots', 'restart', '*.mp4', '*.webm']
    present = {w: any(w in r for r in result['rules']) for w in wanted}
    result['present'] = present
    for w, ok in present.items():
        rep.add('PASS' if ok else 'WARN', f'gitignore {w}', 'present' if ok else 'missing')
    rc, out, _ = run(['git', 'ls-files'], tree)
    tracked = out.splitlines() if rc == 0 else []
    large = []
    for name in tracked:
        p = tree / name
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if size > 1024 * 1024:
            large.append({'path': name, 'size_bytes': size})
    result['tracked_large_files'] = sorted(large, key=lambda x: -x['size_bytes'])[:20]
    rep.info('tracked large files', f'{len(large)} files > 1 MiB')
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description='T8 read-only preflight (WSL)')
    ap.add_argument('--impact-root', default='/home/soulm/SWIFT')
    ap.add_argument('--settling-root', default='/home/soulm/SWIFT-settling-build')
    ap.add_argument('--viewer-root', default='/home/soulm/SWIFT/universe_simulator')
    ap.add_argument('--backup-root', default='/home/soulm/SWIFT-build-backups')
    ap.add_argument('--json-out', default=str(DEFAULT_JSON))
    ap.add_argument('--log-out', default=str(DEFAULT_LOG))
    ap.add_argument('--hash-snapshots', action='store_true')
    ap.add_argument('--no-hash-key-files', action='store_true')
    args = ap.parse_args()

    impact = Path(args.impact_root).expanduser().resolve()
    settling = Path(args.settling_root).expanduser().resolve()
    viewer = Path(args.viewer_root).expanduser().resolve()
    backup_root = Path(args.backup_root).expanduser().resolve()
    rep = Report()

    print('T8 read-only preflight (no project writes)')
    print('time:', datetime.now().astimezone().isoformat())
    print('impact:', impact)
    print('settling:', settling)
    print('viewer:', viewer)
    print('backup_root:', backup_root)
    print()

    rep.info('environment', f'host={socket.gethostname()} user={os.environ.get("USER", "?")} platform={platform.platform()}')
    rep.info('cwd', os.getcwd())
    rep.info('python', sys.version.replace('\n', ' '))
    try:
        du = shutil.disk_usage('/home/soulm')
        rep.info('disk', f'total={du.total} free={du.free} used={du.used}')
    except OSError as exc:
        rep.add('WARN', 'disk usage unavailable', str(exc))

    git_impact = git_state(impact, rep)
    git_settling = git_state(settling, rep)
    git_viewer = git_state(viewer, rep)

    planetary_impact = impact / 'examples' / 'Planetary'
    planetary_settling = settling / 'examples' / 'Planetary'
    runs_impact = scan_run_dirs(planetary_impact, rep, not args.no_hash_key_files, args.hash_snapshots)
    runs_settling = scan_run_dirs(planetary_settling, rep, not args.no_hash_key_files, args.hash_snapshots)
    runs = runs_impact + runs_settling

    yaml_rows = []
    for run in runs:
        for y in run['yaml']:
            row = parse_yaml_restart(Path(y))
            yaml_rows.append(row)
            rep.info('yaml restart', f'{Path(y).name} | block={row["restarts_block"]} enable={row["enable"]} delta_hours={row["delta_hours"]} onexit={row["onexit"]}')
    if not yaml_rows:
        rep.add('WARN', 'no YAML found in run dirs', 'restart configuration not inspected')

    logs = scan_logs(runs, rep)
    manifests = scan_manifests(runs, rep)
    backups = scan_backups(backup_root, viewer, rep)
    gitignore = scan_gitignore(impact, rep)
    gitignore_settling = scan_gitignore(settling, rep) if settling != impact else None

    # RUN_ID consistency.
    ids = [r['run_id_from_dir'] for r in runs]
    rep.info('run_id inventory', f'count={len(ids)} values={ids}')
    dup = sorted({x for x in ids if ids.count(x) > 1})
    rep.add('PASS' if not dup else 'WARN', 'run_id duplicates', 'none' if not dup else ','.join(dup))
    mismatches = []
    for row in manifests:
        if not row['run_id']:
            mismatches.append(f'{Path(row["path"]).name}: no run_id')
            continue
        parent = Path(row['path']).parent.name
        if row['run_id'] not in parent and parent not in row['run_id']:
            mismatches.append(f'{Path(row["path"]).name}: run_id={row["run_id"]} dir={parent}')
    rep.add('PASS' if not mismatches else 'WARN', 'manifest run_id vs dir', 'consistent' if not mismatches else '; '.join(mismatches[:10]))

    # Backup checks.
    if backups['entries']:
        rep.add('PASS', 'backup entries found', f'{len(backups["entries"])} entries')
    else:
        rep.add('WARN', 'no backup entries', str(backup_root))
    if backups['viewer_backups']:
        rep.add('PASS', 'viewer backups found', f'{len(backups["viewer_backups"])} files')
    else:
        rep.add('WARN', 'no viewer backups', str(viewer))

    summary = rep.summary()
    result = {
        'script': 't8_preflight_readonly.py',
        'created': datetime.now().astimezone().isoformat(),
        'environment': {
            'host': socket.gethostname(),
            'user': os.environ.get('USER'),
            'platform': platform.platform(),
            'python': sys.version,
            'cwd': os.getcwd(),
        },
        'paths': {
            'impact_root': str(impact),
            'settling_root': str(settling),
            'viewer_root': str(viewer),
            'backup_root': str(backup_root),
        },
        'git': {'impact': git_impact, 'settling': git_settling, 'viewer': git_viewer},
        'run_dirs': runs,
        'yaml_restart': yaml_rows,
        'logs': logs,
        'manifests': manifests,
        'backups': backups,
        'gitignore': gitignore,
        'gitignore_settling': gitignore_settling,
        'summary': summary,
    }
    json_out = Path(args.json_out).expanduser()
    log_out = Path(args.log_out).expanduser()
    json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    log_lines = [
        'T8 read-only preflight (no project writes)',
        f'created: {result["created"]}',
        f'impact: {impact}',
        f'settling: {settling}',
        f'viewer: {viewer}',
        f'backup_root: {backup_root}',
        f'json: {json_out}',
        '',
    ]
    for check in summary['checks']:
        detail = f' | {check["detail"]}' if check['detail'] else ''
        log_lines.append(f'{check["level"]} | {check["name"]}{detail}')
    log_lines += [
        '',
        '==== SUMMARY ====',
        f'PASS={summary["pass"]} FAIL={summary["fail"]} WARN={summary["warn"]}',
        f'STATUS={summary["status"]}',
        f'end: {datetime.now().astimezone().isoformat()}',
    ]
    log_out.write_text('\n'.join(log_lines) + '\n', encoding='utf-8')
    print()
    print('==== SUMMARY ====')
    print(f'PASS={summary["pass"]} FAIL={summary["fail"]} WARN={summary["warn"]}')
    print(f'STATUS={summary["status"]}')
    print('json=', json_out)
    print('log=', log_out)
    print('end:', datetime.now().astimezone().isoformat())
    return 1 if summary['fail'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
