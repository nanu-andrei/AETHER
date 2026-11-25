@echo off
setlocal
set "AETHER_ROOT=%~dp0"
if "%AETHER_ROOT:~-1%"=="\" set "AETHER_ROOT=%AETHER_ROOT:~0,-1%"

powershell -NoProfile -File "%AETHER_ROOT%\scripts\start.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"
if %EXIT_CODE% neq 0 (
    echo.
    echo AETHER launcher failed ^(exit code %EXIT_CODE%^).
    echo If Windows PowerShell script execution policy blocked scripts\start.ps1, either:
    echo   1. Approve local scripts once in PowerShell:
    echo      Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
    echo   2. Or run directly via the verified Python virtual environment:
    echo      "%AETHER_ROOT%\.venv\Scripts\python.exe" -m aether.cli worker
    echo      "%AETHER_ROOT%\.venv\Scripts\python.exe" -m aether.cli serve --bootstrap-file "%AETHER_ROOT%\projects\.runtime\bootstrap.token"
)
exit /b %EXIT_CODE%
