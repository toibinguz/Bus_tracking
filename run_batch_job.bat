@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_batch_job.ps1" %*
exit /b %ERRORLEVEL%
