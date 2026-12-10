@echo off
REM ============================================================
REM  Video Creator Pro - Windows build script
REM  Produces a single-file, windowed executable:
REM      dist\VideoCreatorPro.exe
REM ============================================================
setlocal

cd /d "%~dp0\.."

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found.
    echo Run scripts\setup_windows.bat first.
    exit /b 1
)

set "VENV_PY=.venv\Scripts\python.exe"

echo [INFO] Installing PyInstaller ...
"%VENV_PY%" -m pip install --quiet pyinstaller>=6.0

echo [INFO] Building single-file executable ...
"%VENV_PY%" -m PyInstaller --noconfirm --clean VideoCreatorPro.spec
if errorlevel 1 goto :fail

echo.
echo  ==========================================
echo   Build complete!
echo   Executable: dist\VideoCreatorPro.exe
echo  ==========================================
echo.
exit /b 0

:fail
echo.
echo [ERROR] Build failed.
exit /b 1