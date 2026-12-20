@echo off
setlocal
cd /d "%~dp0.."
where py >nul 2>&1
if not errorlevel 1 (
    py -3 src\localftp.py
) else (
    python src\localftp.py
)
if errorlevel 1 pause
