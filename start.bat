@echo off
setlocal
cd /d "%~dp0"

set "PY_EXE=%~dp0runtime\python\python.exe"
if not exist "%PY_EXE%" (
    where python >nul 2>&1
    if errorlevel 1 (
        echo [FEHLER] Lokales Python wurde noch nicht installiert.
        echo Bitte fuehre zuerst install.bat aus.
        pause
        exit /b 1
    )
    set "PY_EXE=python"
)

echo ============================================================
echo   LernApp - Lokale Web-UI wird gestartet...
echo   Runtime:     %PY_EXE%
echo   LLM-Backend: http://localhost:8080 (llama.cpp)
echo   Web-UI:      http://127.0.0.1:8765
echo ============================================================
echo.

"%PY_EXE%" webapp\server.py %*
if errorlevel 1 (
    echo.
    echo [FEHLER] LernApp konnte nicht gestartet werden. Bitte zuerst install.bat ausfuehren.
    pause
)
