@echo off
cd /d "%~dp0"
echo Starting the local monitor. Open http://127.0.0.1:8010
"..\..\work\venv\Scripts\python.exe" "run6.py"
pause

