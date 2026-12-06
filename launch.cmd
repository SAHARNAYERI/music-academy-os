@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Follow the README installation steps first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m academy_os
if errorlevel 1 pause
