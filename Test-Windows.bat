@echo off
call "%~dp0Build-Windows.bat" --test-only
exit /b %ERRORLEVEL%
