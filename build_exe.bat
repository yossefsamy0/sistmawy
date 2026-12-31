@echo off
rem ============================================================
rem  SISTMAWY - build the Windows exe. Double-click this file.
rem  No internet needed: uses Python + PyInstaller already on
rem  this PC (medstore venv first, then system Python).
rem  Output: dist\SISTMAWY\SISTMAWY.exe
rem ============================================================
setlocal
cd /d "%~dp0"
title SISTMAWY - Build EXE

set "PY="
set "MEDSTORE_PY=D:\Projects\_YOUSSEF\01-الشغل\مشاريع\medstore_pos1\medstore_pos\venv\Scripts\python.exe"
if exist "%MEDSTORE_PY%" set "PY=%MEDSTORE_PY%"
if not defined PY (
    where py >nul 2>nul && set "PY=py"
)
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [ERROR] Python was not found on this PC.
    echo Install Python first, then run this file again.
    pause
    exit /b 1
)

echo Using Python: %PY%
"%PY%" -c "import PyInstaller, PySide6" 2>nul
if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller or PySide6 is missing in this Python.
    echo This build does NOT download anything.
    echo When internet is allowed, run once:
    echo     "%PY%" -m pip install -r requirements.txt -r requirements-build.txt
    echo Then double-click this file again.
    pause
    exit /b 1
)

echo Generating logo/icon if missing ^(not in the GitHub repo^)...
"%PY%" tools\make_assets.py
if errorlevel 1 (
    echo [ERROR] Could not generate logo.png / SISTMAWY.ico.
    pause
    exit /b 1
)

echo Building SISTMAWY.exe ... this can take a few minutes.
"%PY%" -m PyInstaller --noconfirm --clean SISTMAWY.spec
if errorlevel 1 (
    echo.
    echo [ERROR] Build failed. Read the messages above.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  DONE:  dist\SISTMAWY\SISTMAWY.exe
echo  Test it, then build the installer with build_installer.bat
echo ============================================================
pause
endlocal
