@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PY_VERSION=3.12.10"
set "PY_URL=https://www.python.org/ftp/python/%PY_VERSION%/python-%PY_VERSION%-embed-amd64.zip"
set "PY_DIR=%~dp0runtime\python"
set "PY_EXE=%PY_DIR%\python.exe"
set "PY_ZIP=%~dp0runtime\python-embed.zip"

echo ============================================================
echo   LernApp - Portabler Installer (inkl. lokales Python %PY_VERSION%)
echo ============================================================
echo.

REM 1. Lokales portables Python einrichten (falls noch nicht vorhanden)
if exist "%PY_EXE%" (
    echo [OK] Lokales portables Python bereits vorhanden: runtime\python\python.exe
) else (
    echo [INFO] Lade offizielles Python %PY_VERSION% Embeddable Package herunter...
    if not exist "%~dp0runtime" mkdir "%~dp0runtime"
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
        "$ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -Uri '%PY_URL%' -OutFile '%PY_ZIP%' -UseBasicParsing"
    if errorlevel 1 (
        echo [FEHLER] Download von %PY_URL% fehlgeschlagen.
        echo Bitte Internetverbindung pruefen oder Python %PY_VERSION% Embeddable manuell nach runtime\python\ entpacken.
        pause
        exit /b 1
    )

    echo [INFO] Entpacke nach runtime\python\ ...
    if not exist "%PY_DIR%" mkdir "%PY_DIR%"
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
        "$ProgressPreference = 'SilentlyContinue'; Expand-Archive -Path '%PY_ZIP%' -DestinationPath '%PY_DIR%' -Force"
    if errorlevel 1 (
        echo [FEHLER] Entpacken fehlgeschlagen.
        pause
        exit /b 1
    )
    del /q "%PY_ZIP%" >nul 2>&1

    REM Projektstamm (..\..) in python312._pth eintragen, damit core/, webapp/, renderer/, schemas/ gefunden werden
    if exist "%PY_DIR%\python312._pth" (
        findstr /x "..\.." "%PY_DIR%\python312._pth" >nul 2>&1
        if errorlevel 1 (
            echo ..\..>> "%PY_DIR%\python312._pth"
        )
    )
    echo [OK] Lokales portables Python erfolgreich eingerichtet.
)

for /f "tokens=*" %%v in ('"%PY_EXE%" --version') do set PYVER=%%v
echo [OK] Aktive Runtime: !PYVER! (portabel in runtime\python\)

REM 2. Microsoft Edge fuer DIN-A4 PDF-Export pruefen
if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" (
    echo [OK] Microsoft Edge gefunden (automatischer PDF-Export aktiv).
) else if exist "C:\Program Files\Microsoft\Edge\Application\msedge.exe" (
    echo [OK] Microsoft Edge gefunden (automatischer PDF-Export aktiv).
) else (
    echo [HINWEIS] Microsoft Edge nicht im Standardpfad gefunden. HTML-Druckvorschau funktioniert trotzdem.
)

REM 3. Standard-Konfiguration anlegen (falls nicht vorhanden)
if not exist "config.json" (
    "%PY_EXE%" -c "from core.config import save_config, DEFAULT_CONFIG; save_config(DEFAULT_CONFIG); print('[OK] config.json mit http://localhost:8080/v1 angelegt.')"
) else (
    echo [OK] Bestehende config.json bleibt erhalten.
)

REM 4. Output-Ordner sicherstellen
if not exist "output" mkdir output

REM 5. Selbsttest direkt mit dem portablen Python ausfuehren
echo.
echo Fuehre Selbsttest mit portabler Python-Runtime aus...
"%PY_EXE%" -m unittest discover -s tests -p "test_*.py"
if errorlevel 1 (
    echo [WARNUNG] Einige Selbsttests sind fehlgeschlagen. Bitte Ausgabe pruefen.
    pause
    exit /b 1
)

echo.
echo [OK] Portable Installation abgeschlossen!
echo Stelle sicher, dass dein llama.cpp Server auf http://localhost:8080 laeuft,
echo und starte danach einfach: start.bat
echo.
pause
