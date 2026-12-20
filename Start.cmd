@echo off
cd /d "%~dp0"
set "PY=..\..\work\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=.venv\Scripts\python.exe"
if exist "..\..\work\wp-redis\redis.conf" powershell.exe -NoProfile -Command "if (-not (Get-NetTCPConnection -LocalPort 16381 -State Listen -ErrorAction SilentlyContinue)) { $exe = Get-ChildItem ../../work/redis6 -Filter redis-server.exe -Recurse | Select-Object -First 1; Start-Process -FilePath $exe.FullName -ArgumentList redis.conf -WorkingDirectory (Resolve-Path ../../work/wp-redis).Path -WindowStyle Hidden }"
echo Open http://127.0.0.1:8020 after startup
"%PY%" main.py
pause
