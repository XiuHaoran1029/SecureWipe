@echo off
setlocal
cd /d "%~dp0"

REM ============================================================
REM  SecureWipe one-click starter (ASCII only - do NOT add
REM  non-ASCII text here: cmd.exe parses .bat in the system
REM  OEM codepage and UTF-8 Chinese breaks line parsing).
REM  All Chinese messages are printed by start.py.
REM ============================================================

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.10+ and add it to PATH.
    pause
    exit /b 1
)

python "%~dp0start.py"
if errorlevel 1 (
    echo.
    echo [ERROR] Startup failed. See messages above.
    pause
    exit /b 1
)

pause
