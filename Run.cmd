@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto launch
echo Setting up Lostline for Python 3.11. First launch requires internet.
py -3.11 -m venv .venv
if errorlevel 1 python -m venv .venv
if errorlevel 1 goto failed
:launch
if exist ".venv\lostline-ready" goto start
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-compile -r requirements.txt
if errorlevel 1 goto failed
echo ready>".venv\lostline-ready"
:start
".venv\Scripts\python.exe" -B launch.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Lostline could not start. Please check the message above. Use 64-bit Python 3.11.
pause
exit /b 1
