@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo Không tìm thấy Python trong thư mục venv.
    pause
    exit /b 1
)
"venv\Scripts\python.exe" -B run_public.py
if errorlevel 1 (
    pause
    exit /b 1
)
