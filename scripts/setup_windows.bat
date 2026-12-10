@echo off
REM Video Creator Pro - Windows setup: creates (or reuses) .venv and installs requirements.
setlocal
cd /d "%~dp0\.."

echo ==========================================
echo  Video Creator Pro - setup (Windows)
echo ==========================================

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY=py -3"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Python was not found. Install Python 3.12 from https://www.python.org/downloads/
        echo         and tick "Add python.exe to PATH" during installation.
        goto :fail
    )
    set "PY=python"
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.10 or newer is required.
    goto :fail
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo [WARN] FFmpeg was not found on PATH.
    echo        Install it with:  winget install ffmpeg   ^(then open a new terminal^)
    echo        or set the FFMPEG_PATH and FFPROBE_PATH environment variables.
)

if exist ".venv\Scripts\python.exe" (
    echo [INFO] Existing .venv found - reusing it.
) else (
    echo [INFO] Creating .venv ...
    %PY% -m venv .venv
    if errorlevel 1 goto :fail
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :fail

echo.
echo Setup complete. Run the program with:  .venv\Scripts\python.exe main.py
echo Build a standalone program with:       scripts\build_windows.bat
exit /b 0

:fail
echo.
echo [ERROR] Setup failed. See the messages above.
exit /b 1
