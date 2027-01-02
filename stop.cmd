@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0delivery.ps1" -Action stop %*
set RC=%ERRORLEVEL%
if "%~1"=="" pause
exit /b %RC%
