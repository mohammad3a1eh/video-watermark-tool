@echo off
REM Video Creator Pro - Windows build. Output: dist\VideoCreatorPro\VideoCreatorPro.exe
setlocal
cd /d "%~dp0\.."

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Run scripts\setup_windows.bat first.
    exit /b 1
)
set "PY=.venv\Scripts\python.exe"

echo [1/4] Installing build tools ...
"%PY%" -m pip install -r requirements-build.txt
if errorlevel 1 goto :fail

echo [2/4] Cleaning old build output ...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [3/4] Building with PyInstaller ...
"%PY%" -m PyInstaller --noconfirm --clean VideoCreatorPro.spec
if errorlevel 1 goto :fail

if not exist "ffmpeg\ffmpeg.exe" (
    echo [NOTE] ffmpeg\ffmpeg.exe was not found. FFmpeg will NOT be bundled;
    echo        users must install FFmpeg on their system ^(winget install ffmpeg^).
)

echo [4/4] Running the built-in self-test ...
"dist\VideoCreatorPro\VideoCreatorPro.exe" --selftest
if errorlevel 1 (
    echo [ERROR] Self-test failed. Do not distribute this build.
    goto :fail
)

echo.
echo Build finished: dist\VideoCreatorPro\VideoCreatorPro.exe
echo Distribute by zipping the whole dist\VideoCreatorPro folder.
exit /b 0

:fail
echo.
echo [ERROR] Build failed. See the messages above.
exit /b 1
