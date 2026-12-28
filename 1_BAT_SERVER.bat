@echo off
rem Bat server va trang phu huynh. Cac lenh nam trong server\start_server.ps1
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "server\start_server.ps1" %*
pause
