@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || goto :error
)
if not exist ".venv\installed-v2" (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error
  echo installed>".venv\installed-v2"
)
".venv\Scripts\python.exe" launch.py %*
if errorlevel 1 goto :error
exit /b 0
:error
echo DriftWatch could not start. Check Python 3.12-3.14, PostgreSQL, and the message above.
pause
exit /b 1
