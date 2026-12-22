@echo off
rem Double-click this file to open the SHFT Launcher.
rem If it asks to start MySQL and says "Access denied", right-click this file > Run as administrator.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 shft_launcher.py
) else (
    python shft_launcher.py
)
if errorlevel 1 (
    echo.
    echo The launcher did not start. Make sure Python 3.10+ is installed from python.org
    echo and that "Add python.exe to PATH" was ticked during install.
    pause
)
