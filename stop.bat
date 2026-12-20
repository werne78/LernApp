@echo off
powershell -NoProfile -WindowStyle Hidden -Command ^
    "try { Invoke-WebRequest -Method Post -Uri 'http://127.0.0.1:8765/api/server/shutdown' -TimeoutSec 2 -UseBasicParsing | Out-Null } catch {}"
exit /b 0
