@echo off
setlocal
cd /d "%~dp0"

set "APP_PORT=8766"
for /f %%p in ('powershell -NoProfile -Command "$p=8766; if (Test-Path 'config.json') { try { $c = Get-Content 'config.json' -Raw | ConvertFrom-Json; if ($c.server_port) { $p = [int]$c.server_port } } catch {} }; $p"') do set "APP_PORT=%%p"

powershell -NoProfile -WindowStyle Hidden -Command ^
    "try { Invoke-WebRequest -Method Post -Uri 'http://127.0.0.1:%APP_PORT%/api/server/shutdown' -TimeoutSec 2 -UseBasicParsing | Out-Null } catch {}"
exit /b 0
