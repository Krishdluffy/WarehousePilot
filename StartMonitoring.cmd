@echo off
cd /d "%~dp0"
set "PY=..\..\work\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=.venv\Scripts\python.exe"
echo Dashboard http://127.0.0.1:3000/d/warehousepilot/warehousepilot-7c-operations
echo Press Ctrl+C to stop monitoring. The API runs separately.
"%PY%" monitoring\windows.py %*
if errorlevel 1 pause
