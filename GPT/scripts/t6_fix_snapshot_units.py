#!/usr/bin/env python3
"""T6 viewer unit-length patch.

Problem:
  universe_simulator/app.py read_snapshot() looks for
  'Unit length in cgs (U_L)' only in /Header.  The T4 combined HDF5
  stores units in /Units, so the lookup falls back to 1.0 and the
  coordinates are scaled down by ~1e-8.

Fix:
  Read the unit from /Header first, then /Units, then fall back to 1.0.
  This changes viewer code only.  It does not touch HDF5, SWIFT, or
  any T4/T10 original data.

The script backs up app.py, replaces exactly one block, runs py_compile
and an import check.  It does not restart the running Flask server.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import py_compile
import shutil
import sys
from pathlib import Path

OLD = """        header=h5.get('Header'); attrs=header.attrs if header is not None else {}
        unit_length=float(np.asarray(attrs.get('Unit length in cgs (U_L)',[1.0])).reshape(-1)[0])
"""

NEW = """        header=h5.get('Header'); attrs=header.attrs if header is not None else {}
        unit_length=None
        if 'Unit length in cgs (U_L)' in attrs:
            unit_length=float(np.asarray(attrs['Unit length in cgs (U_L)']).reshape(-1)[0])
        if unit_length is None:
            units=h5.get('Units')
            if units is not None and 'Unit length in cgs (U_L)' in units.attrs:
                unit_length=float(np.asarray(units.attrs['Unit length in cgs (U_L)']).reshape(-1)[0])
        if unit_length is None:
            unit_length=1.0
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default="/home/soulm/SWIFT/universe_simulator/app.py")
    ap.add_argument("--check", action="store_true", help="only report whether the old block exists")
    args = ap.parse_args()

    path = Path(args.app).expanduser()
    if not path.is_file():
        print(f"FAIL | app.py not found: {path}")
        return 2
    text = path.read_text(encoding="utf-8")
    count = text.count(OLD)
    print(f"app: {path}")
    print(f"old_block_count: {count}")
    if count != 1:
        print("FAIL | expected exactly one old block; refusing to patch")
        return 3
    if args.check:
        print("CHECK OK | old block found exactly once")
        return 0

    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = path.with_name(path.name + f".bak_T6UNIT_{stamp}")
    shutil.copy2(path, backup)
    print(f"BACKUP | {backup}")

    patched = text.replace(OLD, NEW, 1)
    path.write_text(patched, encoding="utf-8")
    print(f"PATCHED | {path}")

    try:
        py_compile.compile(str(path), doraise=True)
        print("PY_COMPILE OK")
    except Exception as e:
        print(f"FAIL | py_compile: {e}")
        print(f"restore with: cp -p {backup} {path}")
        return 4

    try:
        spec = importlib.util.spec_from_file_location("app_t6_check", path)
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        rules = sorted(r.rule for r in mod.app.url_map.iter_rules())
        print(f"IMPORT OK | routes={rules}")
    except Exception as e:
        print(f"FAIL | import: {e}")
        print(f"restore with: cp -p {backup} {path}")
        return 5

    print("DONE | restart the Flask server with SWIFT_SNAPSHOT_DIR/PATTERN to apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
