@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   LernApp - Portabler Installer (Zero-Dependency)
echo ============================================================
echo.

REM 1. Python 3.10+ pruefen
where python >nul 2>&1
if errorlevel 1 (
    echo [FEHLER] Python wurde nicht im PATH gefunden.
    echo Bitte installiere Python 3.10 oder neuer von https://www.python.org/downloads/
    echo (Haken bei "Add python.exe to PATH" setzen).
    pause
    exit /b 1
)

for /f "tokens=*" %%v in ('python --version') do set PYVER=%%v
echo [OK] Gefunden: !PYVER!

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
    python -c "from core.config import save_config, DEFAULT_CONFIG; save_config(DEFAULT_CONFIG); print('[OK] config.json mit http://localhost:8080/v1 angelegt.')"
) else (
    echo [OK] Bestehende config.json bleibt erhalten.
)

REM 4. Output-Ordner sicherstellen
if not exist "output" mkdir output

REM 5. Selbsttest ausfuehren
echo.
echo Fuehre Selbsttest aus...
python -m unittest discover -s tests -p "test_*.py"
if errorlevel 1 (
    echo [WARNUNG] Einige Selbsttests sind fehlgeschlagen. Bitte Ausgabe pruefen.
    pause
    exit /b 1
)

echo.
echo [OK] Installation abgeschlossen!
echo Stelle sicher, dass dein llama.cpp Server auf http://localhost:8080 laeuft,
echo und starte danach einfach: start.bat
echo.
pause
