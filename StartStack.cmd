@echo off
setlocal
cd /d "%~dp0"
set "PY=..\..\work\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" init_stack.py || exit /b 1
docker compose --env-file .env.compose build api || exit /b 1
docker compose --env-file .env.compose up -d --wait --wait-timeout 180 || exit /b 1
echo Open http://127.0.0.1:8021
