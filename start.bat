@echo off
cd /d "%~dp0"
if not exist logs mkdir logs

set LOGFILE=logs\gesturecam_%date:~-4,4%-%date:~-7,2%-%date:~-10,2%_%time:~0,2%-%time:~3,2%-%time:~6,2%.log
set LOGFILE=%LOGFILE: =0%

echo Log: %LOGFILE%
powershell -NoProfile -Command "Start-Transcript -Path '%LOGFILE%' | Out-Null; & '.venv\Scripts\python.exe' main.py; Stop-Transcript | Out-Null"

echo.
echo Log gespeichert unter: %LOGFILE%
