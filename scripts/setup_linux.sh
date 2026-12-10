#!/usr/bin/env bash
# Video Creator Pro - Linux setup: creates (or reuses) .venv and installs requirements.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=========================================="
echo " Video Creator Pro - setup (Linux)"
echo "=========================================="

PYTHON=""
for candidate in python3.13 python3.12 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then
        if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
            PYTHON="$candidate"; break
        fi
    fi
done
if [ -z "$PYTHON" ]; then
    echo "[ERROR] Python 3.10 or newer was not found."
    echo "        Debian/Ubuntu: sudo apt install python3 python3-venv"
    exit 1
fi
echo "[INFO] Using $($PYTHON --version)"

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
    echo "[WARN] FFmpeg/FFprobe were not found on PATH."
    echo "       Debian/Ubuntu: sudo apt install ffmpeg"
    echo "       Fedora:        sudo dnf install ffmpeg"
    echo "       Arch:          sudo pacman -S ffmpeg"
fi

if [ -x ".venv/bin/python" ]; then
    echo "[INFO] Existing .venv found - reusing it."
else
    echo "[INFO] Creating .venv ..."
    "$PYTHON" -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

echo
echo "Setup complete. Run the program with:  .venv/bin/python main.py"
echo "Build a standalone program with:       scripts/build_linux.sh"
