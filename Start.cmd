@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
if errorlevel 1 goto problem
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 goto problem
.venv\Scripts\python.exe backend\local.py
if errorlevel 1 goto problem
exit /b 0
:problem
echo Check Python 3.12 or newer, the network connection and port 8000.
pause
exit /b 1
