@echo off
cd /d "%~dp0"
net session >nul 2>&1
if errorlevel 1 (
  echo 请右键本文件，选择「以管理员身份运行」。
  echo.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_task.ps1"
echo.
pause
