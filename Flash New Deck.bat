@echo off
title NaMoha Stream Deck - firmware flasher
set "PY=%USERPROFILE%\.platformio\penv\Scripts\python.exe"
if not exist "%PY%" (
    echo PlatformIO is not installed.
    echo Install VS Code, then the "PlatformIO IDE" extension, and run this again.
    pause
    exit /b 1
)
"%PY%" "%~dp0tools\flash_new_deck.py" %*
echo.
pause
