@echo off
cd /d "%~dp0"
set "PY=..\..\work\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=.venv\Scripts\python.exe"
"%PY%" start_worker.py
pause
