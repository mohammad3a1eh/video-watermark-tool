#!/usr/bin/env bash
# ============================================================
#  Video Creator Pro - Linux setup script
#  Creates (or reuses) the virtual environment and installs
#  all Python dependencies.
# ============================================================
set -euo pipefail

cd "$(dirname "$0")/.."

echo
echo " =========================================="
echo "  Video Creator Pro  -  Setup (Linux)"
echo " =========================================="
echo

# --- Locate a suitable Python interpreter -------------------------------
PYTHON=""
for candidate in python3.13 python3.12 python3.11 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PYTHON="$candidate"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "[ERROR] Python was not found."
    echo "Install Python 3.12+ via your package manager, e.g.:"
    echo "    sudo apt install python3 python3-venv"
    exit 1
fi

echo "[INFO] Using Python: $($PYTHON --version 2>&1)"

# --- Create the virtual environment --------------------------------------
if [ -x ".venv/bin/python" ]; then
    echo "[INFO] Virtual environment found - reusing it."
else
    echo "[INFO] Creating virtual environment '.venv' ..."
    "$PYTHON" -m venv .venv
fi

VENV_PY=".venv/bin/python"

echo "[INFO] Upgrading pip ..."
"$VENV_PY" -m pip install --upgrade pip

echo "[INFO] Installing requirements ..."
"$VENV_PY" -m pip install -r requirements.txt

echo
echo " =========================================="
echo "  Setup complete!"
echo
echo "  Run the application with:"
echo "      .venv/bin/python main.py"
echo "  Build a release with:"
echo "      scripts/build_linux.sh"
echo " =========================================="
echo