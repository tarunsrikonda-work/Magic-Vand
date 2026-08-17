@echo off
echo ============================================
echo   Magic Vand - AI Autostart Setup
echo ============================================
echo.

set "SCRIPT_PATH=%~dp0start_server_hidden.vbs"
set "STARTUP_FOLDER=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "SHORTCUT_PATH=%STARTUP_FOLDER%\MagicVandServer.lnk"

echo [*] Creating Startup shortcut for: %SCRIPT_PATH%
echo [*] Target folder: %STARTUP_FOLDER%
echo.

:: Use PowerShell to create the shortcut file (.lnk) in the user's Startup folder
powershell -Command "$WshShell = New-Object -ComObject WScript.Shell; $Shortcut = $WshShell.CreateShortcut('%SHORTCUT_PATH%'); $Shortcut.TargetPath = '%SCRIPT_PATH%'; $Shortcut.WorkingDirectory = '%~dp0'; $Shortcut.Save()"

if exist "%SHORTCUT_PATH%" (
    echo ============================================
    echo   [✓] SUCCESS!
    echo.
    echo   Magic Vand - AI server will now start
    echo   automatically in the background whenever
    echo   you boot your computer.
    echo ============================================
) else (
    echo ============================================
    echo   [✗] ERROR!
    echo.
    echo   Failed to create the startup shortcut.
    echo ============================================
)
echo.
pause
