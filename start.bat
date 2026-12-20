@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   LernApp - Lokale Web-UI wird gestartet...
echo   LLM-Backend: http://localhost:8080 (llama.cpp)
echo   Web-UI:      http://127.0.0.1:8765
echo ============================================================
echo.

python webapp\server.py
if errorlevel 1 (
    echo.
    echo [FEHLER] LernApp konnte nicht gestartet werden. Bitte zuerst install.bat ausfuehren.
    pause
)
