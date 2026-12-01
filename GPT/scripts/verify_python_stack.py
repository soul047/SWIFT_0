#!/usr/bin/env python3
"""Import-level verification of the project's planetary Python stack.

Run with the project's venv interpreter directly:
  /home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv/bin/python \
    /home/soulm/SWIFT/GPT/GPT/scripts/verify_python_stack.py

This script does not install, update, or remove packages.
"""
from __future__ import annotations

import importlib
import importlib.metadata as metadata
import sys

PACKAGES = [
    ("woma", "woma"),
    ("seagen", "seagen"),
    ("numpy", "numpy"),
    ("numba", "numba"),
    ("h5py", "h5py"),
    ("scipy", "scipy"),
    ("matplotlib", "matplotlib"),
    ("flask", "Flask"),
]


def main() -> int:
    print("Python executable:", sys.executable)
    print("Python version:", sys.version.replace("\n", " "))
    print()

    failed: list[str] = []
    for module_name, distribution_name in PACKAGES:
        print(f"[{distribution_name}]")
        try:
            module = importlib.import_module(module_name)
        except Exception as exc:  # report native-extension/import problems
            print("IMPORT FAILED:", repr(exc))
            failed.append(distribution_name)
            print()
            continue

        try:
            version = metadata.version(distribution_name)
        except metadata.PackageNotFoundError:
            version = getattr(module, "__version__", "unknown")

        print("IMPORT OK")
        print("Version:", version)
        print("Module:", getattr(module, "__file__", "unknown"))
        print()

    if failed:
        print("FAILED:", ", ".join(failed))
        return 1

    print("All requested imports succeeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
