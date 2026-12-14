@echo off
rem Double-click to run. Starts run-exporter.ps1 without changing your PowerShell execution policy.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-exporter.ps1" %*
echo.
pause
