#!/usr/bin/env bash
# Read-only inventory of Python virtual environments under the current WSL user.
# This script does not activate, modify, create, or delete any environment.

set -u

SEARCH_ROOT="${HOME:-/home/soulm}"
echo "Search root: $SEARCH_ROOT"
echo "Searching for pyvenv.cfg files..."

mapfile -t VENV_CONFIGS < <(
  find "$SEARCH_ROOT" -maxdepth 10 -type f -name pyvenv.cfg -print 2>/dev/null | sort -u
)

if [ "${#VENV_CONFIGS[@]}" -eq 0 ]; then
  echo "No pyvenv.cfg found under $SEARCH_ROOT."
  echo "This does not inspect environments outside this directory."
  exit 0
fi

for cfg in "${VENV_CONFIGS[@]}"; do
  venv_dir="$(dirname "$cfg")"
  py="$venv_dir/bin/python"
  if [ ! -x "$py" ]; then
    py="$venv_dir/bin/python3"
  fi

  echo
  echo "=================================================="
  echo "VENV: $venv_dir"
  echo "CONFIG: $cfg"

  if [ ! -x "$py" ]; then
    echo "Python executable not found at bin/python or bin/python3."
    continue
  fi

  echo "INTERPRETER: $py"
  "$py" - <<'PY'
import sys
import importlib.util
import importlib.metadata as metadata

print("sys.executable:", sys.executable)
print("Python:", sys.version.replace("\n", " "))

packages = [
    ("woma", "woma"),
    ("seagen", "seagen"),
    ("numpy", "numpy"),
    ("numba", "numba"),
    ("h5py", "h5py"),
    ("scipy", "scipy"),
    ("matplotlib", "matplotlib"),
    ("flask", "Flask"),
]

for module_name, distribution_name in packages:
    print(f"{distribution_name}:")
    try:
        spec = importlib.util.find_spec(module_name)
    except Exception as exc:
        print("  module lookup error:", repr(exc))
        continue

    if spec is None:
        print("  NOT FOUND")
        continue

    print("  import path:", spec.origin)
    try:
        print("  version:", metadata.version(distribution_name))
    except metadata.PackageNotFoundError:
        print("  distribution metadata not found")
PY
done

echo
echo "Inventory complete. No environment was modified."
