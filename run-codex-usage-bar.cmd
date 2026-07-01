@echo off
setlocal
set "APP_DIR=%~dp0"
set "PYTHONW=%LocalAppData%\Programs\Python\Python311\pythonw.exe"

if exist "%PYTHONW%" (
    start "" "%PYTHONW%" "%APP_DIR%codex_usage_bar.pyw"
    exit /b 0
)

where pythonw.exe >nul 2>nul
if %errorlevel% equ 0 (
    start "" pythonw.exe "%APP_DIR%codex_usage_bar.pyw"
    exit /b 0
)

echo pythonw.exe was not found. Please install Python 3.10+ from https://www.python.org/downloads/windows/
pause
