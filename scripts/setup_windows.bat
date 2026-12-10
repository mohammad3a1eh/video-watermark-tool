@echo off
REM ============================================================
REM  Video Creator Pro - Windows setup script
REM  Creates (or reuses) the virtual environment and installs
REM  all Python dependencies.
REM ============================================================
setlocal

cd /d "%~dp0\.."

echo.
echo  ==========================================
echo   Video Creator Pro  -  Setup (Windows)
echo  ==========================================
echo.

REM --- Locate a suitable Python interpreter -----------------------------
set "PYTHON=python"
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found on your PATH.
    echo Install Python 3.12+ from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" during installation.
    goto :fail
)

python -c "import sys; assert sys.version_info >= (3, 12), 'Python 3.12+ required'" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.12 or newer is required.
    goto :fail
)

REM --- Create the virtual environment ------------------------------------
if exist ".venv\Scripts\python.exe" (
    echo [INFO] Virtual environment found - reusing it.
) else (
    echo [INFO] Creating virtual environment ".venv" ...
    python -m venv .venv
    if errorlevel 1 goto :fail
)

set "VENV_PY=.venv\Scripts\python.exe"

echo [INFO] Upgrading pip ...
"%VENV_PY%" -m pip install --upgrade pip

echo [INFO] Installing requirements ...
"%VENV_PY%" -m pip install -r requirements.txt
if errorlevel 1 goto :fail

echo.
echo  ==========================================
echo   Setup complete!
echo.
echo   Run the application with:
echo       .venv\Scripts\python main.py
echo   Build a release with:
echo       scripts\build_windows.bat
echo  ==========================================
echo.
exit /b 0

:fail
echo.
echo [ERROR] Setup failed. See messages above.
exit /b 1