@echo off
setlocal
set ROOT=%~dp0
powershell.exe -NoProfile -File "%ROOT%scripts\start.ps1"
if errorlevel 1 (
  echo.
  echo AETHER launch failed. If PowerShell ExecutionPolicy blocked scripts, run:
  echo   powershell -NoProfile -Command "Set-ExecutionPolicy -Scope CurrentUser RemoteSigned"
  echo Or run directly:
  echo   "%ROOT%.venv\Scripts\python.exe" -m aether.cli serve
  pause
  exit /b 1
)
