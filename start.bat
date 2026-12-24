@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where py >nul 2>&1
if errorlevel 1 (
    python bootstrap.py
) else (
    py -3 bootstrap.py
)
if errorlevel 1 (
    echo Startup failed. Check the message above and ensure Python 3.11+ is installed.
    pause
    exit /b 1
)
