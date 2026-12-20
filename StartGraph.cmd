@echo off
cd /d "%~dp0"
setlocal
for %%D in ("..\..\work\jdk-21.0.13.1+2") do set "JAVA_HOME=%%~fD"
for %%D in ("..\..\work\neo4j-community-2026.11.0") do set "NEO4J_HOME=%%~fD"
set "PATH=%JAVA_HOME%\bin;%PATH%"
call "%NEO4J_HOME%\bin\neo4j.bat" console
