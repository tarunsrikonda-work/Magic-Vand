@echo off
echo ============================================
echo   Magic Vand - AI — Starting Admin Server
echo ============================================
echo.

:: Check Python installation
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.11+ from https://python.org
    pause
    exit /b 1
)

:: Check if virtual environment exists
if not exist "venv" (
    echo [*] Creating virtual environment...
    python -m venv venv
    echo [*] Installing dependencies...
    call venv\Scripts\activate.bat
    pip install -r requirements.txt
    echo.
) else (
    call venv\Scripts\activate.bat
)

echo [*] Starting admin dashboard on http://localhost:5001/admin
echo [*] Default Login Password: admin123
echo [*] Press Ctrl+C to stop
echo.
python app.py

pause
