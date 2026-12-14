@echo off
cd /d "%~dp0"
start "" "%~dp0Dashboard\FugroWindMonitorDashboard.exe"
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:5000"
