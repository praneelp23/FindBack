@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv
  if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -m pip install -q -r requirements.txt
if errorlevel 1 goto fail
echo Open http://127.0.0.1:8000 in your browser once the server starts.
.venv\Scripts\python.exe launch.py
pause
exit /b
:fail
echo Install 64-bit Python 3.12 with the Python launcher enabled. Check your internet connection.
pause
