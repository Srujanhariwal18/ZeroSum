@echo off
setlocal
cd /d "%~dp0"
if not defined ZEROSUM_HOME set "ZEROSUM_HOME=%LOCALAPPDATA%\ZeroSum"
if "%~1"=="" if exist "%ZEROSUM_HOME%\connection.json" (
  call "%~dp0Open-ZeroSum.cmd"
  exit /b
)
set "VENV_PATH=%ZEROSUM_HOME%\venv"
set "PYTHON=%VENV_PATH%\Scripts\python.exe"
if exist "%PYTHON%" goto install
py -3 -m venv "%VENV_PATH%"
if errorlevel 1 goto problem
:install
"%PYTHON%" -c "import sys; sys.exit(sys.version_info < (3, 12))"
if errorlevel 1 goto problem
setlocal
set "GOOGLE_SERVICE_ACCOUNT_JSON="
set "APP_SECRET="
set "SETUP_KEY="
"%PYTHON%" -m pip install --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 goto problem
endlocal
"%PYTHON%" -B backend\local.py %*
if errorlevel 1 exit /b 1
exit /b 0
:problem
echo Check Python 3.12 or newer and your network connection.
exit /b 1
