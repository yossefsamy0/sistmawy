@echo off
rem ============================================================
rem  SISTMAWY - build the Windows installer (Inno Setup).
rem  Run build_exe.bat FIRST. Double-click this file after it.
rem  Output: installer\Output\SISTMAWY-Setup-1.0.0.exe
rem  No internet needed if Inno Setup 6 is already installed.
rem ============================================================
setlocal
cd /d "%~dp0"
title SISTMAWY - Build Installer

if not exist "dist\SISTMAWY\SISTMAWY.exe" (
    echo [ERROR] dist\SISTMAWY\SISTMAWY.exe not found.
    echo Run build_exe.bat first, then this file.
    pause
    exit /b 1
)

set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
    where ISCC >nul 2>nul && set "ISCC=ISCC"
)
if not defined ISCC (
    echo [ERROR] Inno Setup 6 was not found on this PC.
    echo It is a free one-time install from jrsoftware.org
    echo ^(needs internet once^). Install it, then run this file again.
    echo The exe in dist\SISTMAWY already works without an installer:
    echo you can zip that folder and send it as a portable copy.
    pause
    exit /b 1
)

echo Building installer with: %ISCC%
"%ISCC%" "installer\SISTMAWY.iss"
if errorlevel 1 (
    echo.
    echo [ERROR] Installer build failed. Read the messages above.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  DONE:  installer\Output\SISTMAWY-Setup-1.0.0.exe
echo  This is the file you send to a shop.
echo ============================================================
pause
endlocal
