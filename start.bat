@echo off
setlocal
cd /d "%~dp0"

set "PYW_EXE=%~dp0runtime\python\pythonw.exe"
if not exist "%PYW_EXE%" (
    where pythonw >nul 2>&1
    if errorlevel 1 (
        mshta "javascript:alert('Lokales Python wurde noch nicht eingerichtet. Bitte fuehre zuerst install.bat aus.');close();"
        exit /b 1
    )
    set "PYW_EXE=pythonw"
)

REM Pruefen, ob LernApp bereits auf Port 8765 laeuft -> dann nur Browser oeffnen
powershell -NoProfile -WindowStyle Hidden -Command ^
    "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8765/api/config' -TimeoutSec 1 -UseBasicParsing; exit 0 } catch { exit 1 }"
if not errorlevel 1 (
    start "" "http://127.0.0.1:8765"
    exit /b 0
)

REM Server komplett fensterlos im Hintergrund starten und Browser oeffnen
start "" "%PYW_EXE%" "%~dp0webapp\server.py"
exit /b 0
