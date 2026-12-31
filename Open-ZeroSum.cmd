@echo off
setlocal
title ZeroSum
cd /d "%~dp0"
if not defined ZEROSUM_HOME set "ZEROSUM_HOME=%LOCALAPPDATA%\ZeroSum"
if not exist "%ZEROSUM_HOME%\connection.json" goto setup
if not exist "%ZEROSUM_HOME%\venv\Scripts\python.exe" goto setup
"%ZEROSUM_HOME%\venv\Scripts\python.exe" -B backend\quick.py
if errorlevel 1 pause
exit /b
:setup
echo The saved connection is missing. See README.md to set it up.
pause
