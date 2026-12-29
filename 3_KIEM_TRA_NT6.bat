@echo off
setlocal
chcp 65001 >nul
title OpenGuard Kids - NT6 v3 - Kiem tra nhan dien cuoc goi
"%ProgramFiles%\OpenGuardKids\.venv\Scripts\python.exe" -I -B -X utf8 "%~dp0tests\network\check_phone_link.py" --stages %*
if errorlevel 1 pause
