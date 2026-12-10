#!/usr/bin/env bash
# ============================================================
#  Video Creator Pro - Linux build script
#  Produces a single-file, windowed executable:
#      dist/VideoCreatorPro
# ============================================================
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -x ".venv/bin/python" ]; then
    echo "[ERROR] Virtual environment not found."
    echo "Run scripts/setup_linux.sh first."
    exit 1
fi

VENV_PY=".venv/bin/python"

echo "[INFO] Installing PyInstaller ..."
"$VENV_PY" -m pip install --quiet "pyinstaller>=6.0"

echo "[INFO] Building single-file executable ..."
"$VENV_PY" -m PyInstaller --noconfirm --clean VideoCreatorPro.spec

echo
echo " =========================================="
echo "  Build complete!"
echo "  Executable: dist/VideoCreatorPro"
echo " =========================================="
echo