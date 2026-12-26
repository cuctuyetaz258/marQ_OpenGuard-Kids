@echo off
rem Cai OpenGuard Kids cho tai khoan cua tre. Cac lenh nam trong agent\scripts\install.ps1
rem Can quyen quan tri: neu chua co thi mo lai chinh tep nay va xin quyen
fltmc >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0'"
  exit /b
)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "agent\scripts\install.ps1"
pause
