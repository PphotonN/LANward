@echo off
setlocal
if "%LOCALFTP_NO_PAUSE%"=="1" set "LANWARD_NO_PAUSE=1"
if "%LANDOCK_NO_PAUSE%"=="1" set "LANWARD_NO_PAUSE=1"
cd /d "%~dp0.."
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
set "PY_CMD="
for %%V in (3.12 3.13 3.11 3.10 3.14) do if not defined PY_CMD call :probe py -%%V
if not defined PY_CMD call :probe python
if not defined PY_CMD call :probe py -3
if not defined PY_CMD goto no_python
%PY_CMD% "%~dp0build_windows.py" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo FAILED. Send build.log or test.log from this folder for diagnosis.
if "%RC%"=="0" echo Finished successfully.
if not "%LANWARD_NO_PAUSE%"=="1" pause
exit /b %RC%
:probe
%* -c "import sys; assert sys.version_info >= (3,10); import venv, tkinter" >nul 2>&1
if not errorlevel 1 set "PY_CMD=%*"
exit /b 0
:no_python
>build.log echo No usable Python 3.10+ with tkinter found. Install Python 3.12 x64 from python.org with Tcl/Tk and the Python Launcher enabled.
type build.log
if not "%LANWARD_NO_PAUSE%"=="1" pause
exit /b 1
