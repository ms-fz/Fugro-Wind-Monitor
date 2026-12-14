@echo off
taskkill /F /IM FugroWindMonitorDashboard.exe >nul 2>&1
echo Fugro Wind Monitor dashboard stopped.
timeout /t 3 >nul
