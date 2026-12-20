@echo off
cd /d "%~dp0"
set "PY=..\..\work\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=.venv\Scripts\python.exe"
echo Open http://127.0.0.1:8020 after startup
"%PY%" main.py
pause
