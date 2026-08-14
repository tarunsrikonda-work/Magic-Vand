@echo off
echo ============================================
echo   Clawd AI - Starting Watermark Server
echo ============================================
echo.

:: Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.11+ from https://python.org
    pause
    exit /b 1
)

:: Check if venv exists, create if not
if not exist "venv" (
    echo [*] Creating virtual environment...
    python -m venv venv
    echo [*] Installing dependencies...
    call venv\Scripts\activate.bat
    pip install -r requirements.txt
    echo.
    echo [*] Installing remove-ai-watermarks with visible support...
    pip install "remove-ai-watermarks[visible]"
    echo.
) else (
    call venv\Scripts\activate.bat
)

echo [*] Starting server on http://localhost:5000
echo [*] Press Ctrl+C to stop
echo.
python app.py

pause
