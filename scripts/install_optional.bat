@echo off
setlocal
cd /d "%~dp0.."
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -m pip install -r scripts\requirements-optional.txt
) else (
    python -m pip install -r scripts\requirements-optional.txt
)
pause
