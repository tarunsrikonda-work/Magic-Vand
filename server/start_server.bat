@echo off
echo ============================================
echo   Magic Vand - AI - Starting Watermark Server
echo ============================================
echo.

:: Check if Python is on PATH
python --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_CMD=python"
    goto python_found
)

:: Try detecting in standard AppData local location
set "PYTHON_PATH=%LOCALAPPDATA%\Programs\Python"
if exist "%PYTHON_PATH%" (
    for /d %%d in ("%PYTHON_PATH%\Python3*") do (
        if exist "%%d\python.exe" (
            set "PYTHON_CMD=%%d\python.exe"
            goto python_found
        )
    )
)

:: Try looking in AppData/Local/Programs/Python/Python312 (specific version fallback)
if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe" (
    set "PYTHON_CMD=%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe"
    goto python_found
)

echo [ERROR] Python is not installed or not in PATH.
echo Please install Python 3.11+ from https://python.org
echo IMPORTANT: When installing, make sure to check "Add python.exe to PATH"
pause
exit /b 1

:python_found
echo [*] Using Python: %PYTHON_CMD%

:: Check if venv exists, create if not
if not exist "venv" (
    echo [*] Creating virtual environment...
    %PYTHON_CMD% -m venv venv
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
echo [*] Your browser should open. If it does not, open that address yourself.
echo [*] Leave this window open while cleaning files. Press Ctrl+C to stop.
echo.
start "" cmd /c "timeout /t 3 /nobreak >nul & start http://localhost:5000"
python app.py

pause
